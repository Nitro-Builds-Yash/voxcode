"""Explore a repository: compare search strategies and browse the code graph.

Pages: /search (search playground) and /map (codebase map).
API under /explore.
"""

from __future__ import annotations

import time
from collections import Counter
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from voxcode.api.pages import page
from voxcode.core.repository import RepositoryPathError, resolve_repository_path
from voxcode.models.retrieval_result import RetrievalResult
from voxcode.retrieval.bm25.tokenizer import tokenize

pages = APIRouter(include_in_schema=False)
router = APIRouter(prefix="/explore", tags=["explore"])

_RRF_K = 60
_DEFINITIONS = {"function", "method", "class"}


@pages.get("/search")
def search_page():
    return page("search.html")


@pages.get("/map")
def map_page():
    return page("map.html")


def _retriever(repository_path: str):
    from voxcode.agent.runtime import runtime_cache
    from voxcode.api import services

    try:
        repo = resolve_repository_path(repository_path)
    except RepositoryPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    key = services.ensure_indexed(repo)
    return repo, runtime_cache.retriever(key)


class SearchRequest(BaseModel):
    repository_path: str
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=10, ge=1, le=30)


def _hit(r: RetrievalResult, rank: int) -> dict:
    return {
        "rank": rank,
        "chunk_id": r.chunk_id,
        "file_path": r.file_path,
        "symbol_name": r.symbol_name,
        "chunk_type": r.chunk_type,
        "start_line": r.start_line,
        "end_line": r.end_line,
        "score": round(float(r.score), 4),
        "preview": "\n".join(r.content.splitlines()[:8]),
    }


def compare(retriever, query: str, top_k: int = 10) -> dict:
    """Every stage of retrieval for one query, with the reasons each final hit ranked where it did."""
    timings: dict[str, float] = {}
    start = time.perf_counter()
    bm25 = retriever.bm25.search(query, 50)
    timings["bm25"] = time.perf_counter() - start
    start = time.perf_counter()
    semantic = retriever.semantic.search(query, 50) if retriever.semantic is not None else []
    timings["semantic"] = time.perf_counter() - start
    start = time.perf_counter()
    final = retriever.search(query, 50)
    timings["hybrid"] = time.perf_counter() - start

    bm25_rank = {r.chunk_id: i for i, r in enumerate(bm25, 1)}
    sem_rank = {r.chunk_id: i for i, r in enumerate(semantic, 1)}
    fused_order = sorted(
        set(bm25_rank) | set(sem_rank),
        key=lambda c: (
            -(
                (1 / (_RRF_K + bm25_rank[c]) if c in bm25_rank else 0)
                + (1 / (_RRF_K + sem_rank[c]) if c in sem_rank else 0)
            )
        ),
    )
    rrf_rank = {c: i for i, c in enumerate(fused_order, 1)}
    query_tokens = sorted(set(tokenize(query)))
    chunks = retriever.chunks_by_id

    explained = []
    for i, r in enumerate(final[:top_k], 1):
        chunk = chunks.get(r.chunk_id)
        text_tokens = set(tokenize(f"{r.symbol_name} {r.file_path} {r.content}"))
        matched = [t for t in query_tokens if t in text_tokens]
        hit = _hit(r, i)
        b, s = bm25_rank.get(r.chunk_id), sem_rank.get(r.chunk_id)
        reasons = []
        if b and s:
            reasons.append(f"found by both keyword (#{b}) and semantic (#{s}) search")
        elif b:
            reasons.append(f"keyword match (#{b}); semantic search missed it")
        elif s:
            reasons.append(f"semantic match (#{s}) with no shared keywords")
        if matched:
            reasons.append("shares " + ", ".join(f"“{t}”" for t in matched[:6]))
        if retriever.ranker is not None and rrf_rank.get(r.chunk_id) and rrf_rank[r.chunk_id] != i:
            moved = rrf_rank[r.chunk_id] - i
            reasons.append(f"learned ranker moved it {'up' if moved > 0 else 'down'} {abs(moved)}")
        callers = len(retriever.graph.callers_of(r.chunk_id)) if chunk else 0
        if callers:
            reasons.append(f"called from {callers} place{'s' if callers != 1 else ''}")
        hit.update(
            bm25_rank=b,
            semantic_rank=s,
            rrf_rank=rrf_rank.get(r.chunk_id),
            rrf_bm25=round(1 / (_RRF_K + b), 5) if b else 0.0,
            rrf_semantic=round(1 / (_RRF_K + s), 5) if s else 0.0,
            matched_terms=matched,
            reasons=reasons,
        )
        explained.append(hit)

    top_b = {r.chunk_id for r in bm25[:top_k]}
    top_s = {r.chunk_id for r in semantic[:top_k]}
    return {
        "query": query,
        "query_terms": query_tokens,
        "semantic_kind": (
            None
            if retriever.semantic is None
            else (
                "local tf-idf/svd" if type(retriever.semantic).__name__.startswith("Local") else "embeddings"
            )
        ),
        "learned_ranker": retriever.ranker is not None,
        "bm25": [_hit(r, i) for i, r in enumerate(bm25[:top_k], 1)],
        "semantic": [_hit(r, i) for i, r in enumerate(semantic[:top_k], 1)],
        "hybrid": explained,
        "overlap": {
            "both": len(top_b & top_s),
            "bm25_only": len(top_b - top_s),
            "semantic_only": len(top_s - top_b),
        },
        "timings_ms": {k: round(v * 1000, 2) for k, v in timings.items()},
    }


@router.post("/search")
async def search(payload: SearchRequest) -> dict:
    def run() -> dict:
        _, retriever = _retriever(payload.repository_path)
        return compare(retriever, payload.query, payload.top_k)

    return await run_in_threadpool(run)


def _module(path: str) -> str:
    parts = Path(path).parts
    return "/".join(parts[:2]) if len(parts) > 2 else (parts[0] if len(parts) > 1 else ".")


def build_graph(retriever, max_nodes: int = 250, include_tests: bool = False) -> dict:
    """Functions, methods and classes with their call edges, keeping the best-connected ones."""
    graph = retriever.graph
    chunks = [
        c
        for c in retriever.index.chunks
        if c.chunk_type in _DEFINITIONS
        and (include_tests or not any(p.startswith("test") for p in Path(c.file_path).parts))
    ]
    ids = {c.chunk_id for c in chunks}
    out_edges = {
        c.chunk_id: [t for t in graph.callees(c.chunk_id) if t in ids and t != c.chunk_id] for c in chunks
    }
    degree: Counter[str] = Counter()
    for source, targets in out_edges.items():
        degree[source] += len(targets)
        for target in targets:
            degree[target] += 1
    keep = sorted(chunks, key=lambda c: (-degree[c.chunk_id], c.file_path, c.start_line))[:max_nodes]
    kept = {c.chunk_id for c in keep}
    in_degree: Counter[str] = Counter()
    edges = []
    for source in kept:
        for target in out_edges[source]:
            if target in kept:
                edges.append({"source": source, "target": target})
                in_degree[target] += 1
    modules = sorted({_module(c.file_path) for c in keep})
    nodes = [
        {
            "id": c.chunk_id,
            "name": c.symbol_name.split(" (part")[0],
            "type": c.chunk_type,
            "file_path": c.file_path,
            "module": _module(c.file_path),
            "start_line": c.start_line,
            "end_line": c.end_line,
            "lines": c.end_line - c.start_line + 1,
            "callers": in_degree[c.chunk_id],
            "callees": len([t for t in out_edges[c.chunk_id] if t in kept]),
        }
        for c in keep
    ]
    return {
        "nodes": nodes,
        "edges": edges,
        "modules": modules,
        "total_definitions": len(chunks),
        "precise": bool(retriever.index.call_edges),
        "pending": bool(retriever.index.graph_pending),
    }


@router.get("/graph")
async def code_graph(
    repository_path: str,
    max_nodes: int = Query(default=250, ge=10, le=1500),
    include_tests: bool = False,
) -> dict:
    def run() -> dict:
        _, retriever = _retriever(repository_path)
        return build_graph(retriever, max_nodes, include_tests)

    return await run_in_threadpool(run)


@router.get("/symbol")
async def symbol(repository_path: str, chunk_id: str) -> dict:
    """One symbol's code with its callers and callees."""

    def run() -> dict:
        _, retriever = _retriever(repository_path)
        chunk = retriever.chunks_by_id.get(chunk_id)
        if chunk is None:
            raise HTTPException(status_code=404, detail="Symbol not found")

        def ref(cid: str) -> dict:
            c = retriever.chunks_by_id[cid]
            return {
                "id": cid,
                "name": c.symbol_name.split(" (part")[0],
                "file_path": c.file_path,
                "line": c.start_line,
            }

        return {
            "id": chunk.chunk_id,
            "name": chunk.symbol_name,
            "type": chunk.chunk_type,
            "file_path": chunk.file_path,
            "start_line": chunk.start_line,
            "end_line": chunk.end_line,
            "language": chunk.language,
            "context": chunk.context,
            "content": chunk.content,
            "callers": [ref(c) for c in retriever.graph.callers_of(chunk_id)[:30]],
            "callees": [ref(c) for c in retriever.graph.callees(chunk_id)[:30]],
        }

    return await run_in_threadpool(run)
