"""Search playground and codebase map APIs."""

import pytest

from voxcode.api import services
from voxcode.config.settings import settings

pytestmark = pytest.mark.integration


@pytest.fixture
def client(isolated_storage, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(settings, "PRELOAD_MODELS", False)
    monkeypatch.setattr(settings, "RERANK_ENABLED", False)
    monkeypatch.setattr(settings, "API_TOKEN", "")
    monkeypatch.setattr(services.registry, "get_embedder", lambda: None)
    from voxcode.main import app

    with TestClient(app) as test_client:
        yield test_client


def test_search_compare_explains_hits(client, sample_repo):
    res = client.post(
        "/explore/search",
        json={"repository_path": str(sample_repo), "query": "verify password hash", "top_k": 5},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["bm25"] and data["hybrid"] and data["query_terms"]
    top = data["hybrid"][0]
    assert top["symbol_name"].endswith("verify_password") and top["bm25_rank"] == 1
    assert "password" in top["matched_terms"] and top["reasons"]
    assert set(data["timings_ms"]) == {"bm25", "semantic", "hybrid"}
    assert data["semantic_kind"] is None  # LOCAL_SEMANTIC is off in tests and no embedder


def test_search_with_local_semantic(client, sample_repo, monkeypatch):
    monkeypatch.setattr(settings, "LOCAL_SEMANTIC", True)
    data = client.post(
        "/explore/search", json={"repository_path": str(sample_repo), "query": "log in a user"}
    ).json()
    # The sample repo is too small to train the model, so semantic stays off rather than failing.
    assert data["semantic_kind"] in (None, "local tf-idf/svd")


def test_graph_and_symbol(client, sample_repo):
    graph = client.get("/explore/graph", params={"repository_path": str(sample_repo)}).json()
    names = {n["name"] for n in graph["nodes"]}
    assert {"AuthService.login", "verify_password", "find_user"} <= names
    by_name = {n["name"]: n["id"] for n in graph["nodes"]}
    edges = {(e["source"], e["target"]) for e in graph["edges"]}
    assert (by_name["AuthService.login"], by_name["verify_password"]) in edges
    assert graph["modules"] and graph["total_definitions"] >= len(graph["nodes"])

    symbol = client.get(
        "/explore/symbol",
        params={"repository_path": str(sample_repo), "chunk_id": by_name["verify_password"]},
    ).json()
    assert symbol["callers"][0]["name"] == "AuthService.login" and "sha256" in symbol["content"]
    missing = client.get("/explore/symbol", params={"repository_path": str(sample_repo), "chunk_id": "nope"})
    assert missing.status_code == 404


def test_pages_and_shell_assets(client):
    for path in ("/search", "/map", "/crew", "/review", "/"):
        page = client.get(path)
        assert page.status_code == 200 and "/static/shell.js" in page.text, path
    assert "palette" in client.get("/static/shell.js").text
    assert "data-theme" in client.get("/static/shell.css").text


def test_bad_repository(client, tmp_path):
    res = client.post("/explore/search", json={"repository_path": str(tmp_path / "missing"), "query": "x"})
    assert res.status_code == 400
