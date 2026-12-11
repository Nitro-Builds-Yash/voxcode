"""Flow: a gated, test-first workflow. Pages /flow and /flow/{id}; API under /flows.

Live events, listing and applying a finished patch reuse the crew endpoints
(/crews/{id}/events, /crews/{id}/apply): a flow run is a trace like any other.
"""

from __future__ import annotations

import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from voxcode.api.pages import page
from voxcode.core.repository import RepositoryPathError, resolve_repository_path
from voxcode.crew.trace import Trace, trace_store
from voxcode.flow import diagnose as diagnosis
from voxcode.flow import finish as finishing
from voxcode.flow import skills

pages = APIRouter(include_in_schema=False)
router = APIRouter(prefix="/flows", tags=["flow"])


@pages.get("/flow")
@pages.get("/flow/{run_id}")
def flow_page(run_id: str = ""):
    return page("flow.html")


class FlowRequest(BaseModel):
    task: str = Field(min_length=1, max_length=4000)
    repository_path: str
    approve: bool = False  # pause for approval of the spec, then of the plan
    isolation: str = Field(default="copy", pattern="^(copy|worktree)$")
    review: str | None = Field(default=None, pattern="^(lean|thorough)$")


class FlowDecision(BaseModel):
    approved: bool
    note: str = Field(default="", max_length=2000)
    acceptance: list[str] | None = None  # edited acceptance criteria (spec stage)
    drop: list[str] | None = None  # task ids to remove (plan stage)
    approach: str = Field(default="", max_length=200)  # chosen approach (spec stage)


class FinishRequest(BaseModel):
    action: str = Field(pattern="^(merge|pr|keep|discard)$")
    confirm: str = Field(default="", max_length=20)  # discard needs the word "discard"


def start_flow(
    task: str,
    repo: Path,
    approve: bool = False,
    background: bool = True,
    isolation: str = "copy",
    review: str | None = None,
) -> Trace:
    from voxcode.agent.runtime import runtime_cache
    from voxcode.api import services
    from voxcode.flow.engine import Flow

    key = services.ensure_indexed(repo)
    trace = Trace(task, str(repo), "flow", approve_plan=approve)
    trace_store.add(trace)
    flow = Flow(
        services.registry,
        services.memory(),
        runtime_cache,
        trace,
        repo,
        key,
        isolation=isolation,
        review=review,
    )

    def run() -> None:
        flow.run()
        trace_store.save(trace)

    if background:
        threading.Thread(target=run, daemon=True, name=f"flow-{trace.id}").start()
    else:
        run()
    return trace


@router.post("")
async def create_flow(payload: FlowRequest) -> dict:
    try:
        repo = resolve_repository_path(payload.repository_path)
    except RepositoryPathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    trace = await run_in_threadpool(
        start_flow, payload.task, repo, payload.approve, True, payload.isolation, payload.review
    )
    return {"id": trace.id, "url": f"/flow/{trace.id}"}


@router.get("")
def list_flows(limit: int = 50) -> list[dict]:
    return [r for r in trace_store.list(500) if r.get("mode") == "flow"][:limit]


@router.get("/skills")
def list_skills() -> dict:
    """The skills, what each costs when loaded, and what loading all of them every time would cost."""
    items = skills.catalog()
    return {
        "skills": items,
        "always_on_tokens": skills.always_on_tokens(),
        "largest_phase_tokens": max((s["tokens"] for s in items), default=0),
        "estimated": True,
    }


@router.get("/stats")
def flow_stats(limit: int = 200) -> dict:
    """Totals over saved flow runs: outcomes, per-phase cost and gate results, and context saved."""
    phases: dict[str, dict[str, float]] = {}
    outcomes: dict[str, int] = {}
    blocked_at: dict[str, int] = {}
    loaded = always_on = runs = 0
    for summary in [r for r in trace_store.list(500) if r.get("mode") == "flow"][:limit]:
        data = trace_store.get(summary["id"])
        if not data:
            continue
        runs += 1
        outcomes[data["status"]] = outcomes.get(data["status"], 0) + 1
        for name, stats in (data.get("phases") or {}).items():
            agg = phases.setdefault(
                name,
                {
                    "tokens": 0,
                    "calls": 0,
                    "seconds": 0.0,
                    "skill_tokens": 0,
                    "gates_passed": 0,
                    "gates_failed": 0,
                    "retries": 0,
                },
            )
            agg["tokens"] += stats["input_tokens"] + stats["output_tokens"]
            for key in ("calls", "seconds", "skill_tokens", "gates_passed", "gates_failed", "retries"):
                agg[key] += stats[key]
        result = data.get("result") or {}
        if (result.get("blocked") or {}).get("phase"):
            phase = result["blocked"]["phase"]
            blocked_at[phase] = blocked_at.get(phase, 0) + 1
        context = result.get("context") or {}
        loaded += context.get("skill_tokens_loaded", 0)
        always_on += context.get("skill_tokens_if_always_on", 0)
    return {
        "runs": runs,
        "outcomes": outcomes,
        "blocked_at": blocked_at,
        "phases": {k: {**v, "seconds": round(v["seconds"], 2)} for k, v in phases.items()},
        "skill_tokens_loaded": loaded,
        "skill_tokens_if_always_on": always_on,
        "estimated": True,
    }


@router.get("/{run_id}")
def get_flow(run_id: str) -> dict:
    data = trace_store.get(run_id)
    if data is None or data.get("mode") != "flow":
        raise HTTPException(status_code=404, detail="Flow run not found")
    return data


@router.post("/{run_id}/decision")
def decide(run_id: str, payload: FlowDecision) -> dict:
    """Approve or reject the spec or plan a flow is waiting on (optionally with edits)."""
    trace = trace_store.live(run_id)
    if trace is None or trace.mode != "flow" or not trace.decide(payload.model_dump()):
        raise HTTPException(status_code=409, detail="This flow is not waiting for a decision")
    return {"status": "approved" if payload.approved else "rejected"}


def _finished_flow(run_id: str) -> dict:
    data = trace_store.get(run_id)
    if data is None or data.get("mode") != "flow":
        raise HTTPException(status_code=404, detail="Flow run not found")
    return data


@router.post("/{run_id}/finish")
def finish_flow(run_id: str, payload: FinishRequest) -> dict:
    """Merge, open a pull request, keep, or (with the typed word) discard a worktree flow's branch."""
    data = _finished_flow(run_id)
    result = data.get("result") or {}
    if data["status"] != "done" or not finishing.can_finish(result):
        raise HTTPException(status_code=409, detail="This flow has no unfinished worktree branch")
    try:
        outcome = finishing.finish(data["repository_path"], result, payload.action, payload.confirm)
    except finishing.FinishError as exc:
        raise HTTPException(status_code=exc.status, detail=str(exc)) from exc
    trace_store.update_result(run_id, finished={"action": payload.action, **outcome})
    return {"action": payload.action, **outcome}


@router.get("/{run_id}/diagnosis")
def flow_diagnosis(run_id: str, bundle: bool = False) -> dict:
    """What went wrong or cost most in a run; `bundle` returns a scrubbed copy safe to share."""
    data = _finished_flow(run_id)
    return diagnosis.bundle(data) if bundle else diagnosis.diagnose(data)
