"""The flow API: start, inspect, decide, apply, stats."""

import time

import pytest

from tests.conftest import ScriptedProvider
from tests.flow.test_engine import GOOD_IMPL, GOOD_TEST, Editor, llm, make_repo, write
from voxcode.api import services
from voxcode.config.settings import settings
from voxcode.flow.engine import Flow

pytestmark = pytest.mark.integration


@pytest.fixture
def client(isolated_storage, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from voxcode.crew.trace import trace_store

    monkeypatch.setattr(trace_store, "_root", tmp_path / "crew")
    monkeypatch.setattr(trace_store, "_traces", {})
    monkeypatch.setattr(settings, "PRELOAD_MODELS", False)
    monkeypatch.setattr(settings, "RERANK_ENABLED", False)
    monkeypatch.setattr(settings, "DEFAULT_PROVIDER", "scripted")
    monkeypatch.setattr(settings, "API_TOKEN", "")
    monkeypatch.setattr(settings, "TEST_TIMEOUT_SECONDS", 60)
    monkeypatch.setattr(services.registry, "get_embedder", lambda: None)
    scripted: ScriptedProvider = llm()
    services.registry.set_provider("scripted", scripted)
    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[write("mathlib/ops.py", GOOD_IMPL)]
    )
    monkeypatch.setattr(
        Flow, "_agent_editor", lambda self, agent, query, guidance, repo: editor(agent, query, guidance, repo)
    )
    monkeypatch.setattr(Flow, "_research", lambda self: "notes")
    from voxcode.main import app

    with TestClient(app) as test_client:
        yield test_client


def run_flow(repo, **extra):
    from voxcode.api.routes.flow import start_flow
    from voxcode.core.repository import resolve_repository_path

    return start_flow("add a mul function", resolve_repository_path(str(repo)), background=False, **extra)


def test_flow_run_is_inspectable_and_appliable(client, tmp_path):
    repo = make_repo(tmp_path / "repo")
    trace = run_flow(repo)
    run = client.get(f"/flows/{trace.id}").json()
    assert run["status"] == "done" and run["mode"] == "flow" and run["result"]["kind"] == "flow"
    assert {"brainstorm", "plan", "red", "green", "review", "finish"} <= set(run["phases"])
    assert run["phases"]["red"]["gates_passed"] == 1 and run["total_tokens"] > 0
    assert [f["id"] for f in client.get("/flows").json()] == [trace.id]
    applied = client.post(f"/crews/{trace.id}/apply")  # a flow patch applies like any crew patch
    assert applied.status_code == 200 and "tests/test_mul.py" in applied.json()["files_modified"]
    assert "def mul" in (repo / "mathlib" / "ops.py").read_text()


def test_flow_page_and_404s(client):
    assert client.get("/flow").status_code == 200 and "Flow" in client.get("/flow").text
    assert client.get("/flows/abcdef123456").status_code == 404
    assert client.post("/flows/abcdef123456/decision", json={"approved": True}).status_code == 409


def test_crew_runs_are_not_listed_as_flows(client, tmp_path, sample_repo):
    from voxcode.api.routes.crew import start_run
    from voxcode.core.repository import resolve_repository_path

    crew = start_run(
        "how does logout work", resolve_repository_path(str(sample_repo)), "answer", background=False
    )
    assert client.get(f"/flows/{crew.id}").status_code == 404 and client.get("/flows").json() == []


def test_skills_and_stats_endpoints(client, tmp_path):
    info = client.get("/flows/skills").json()
    assert {s["phase"] for s in info["skills"]} >= {"red", "green", "plan"}
    assert info["largest_phase_tokens"] < info["always_on_tokens"] and info["estimated"]
    run_flow(make_repo(tmp_path / "repo"))
    stats = client.get("/flows/stats").json()
    assert stats["runs"] == 1 and stats["outcomes"] == {"done": 1}
    assert stats["phases"]["red"]["gates_passed"] == 1 and stats["phases"]["plan"]["skill_tokens"] > 0
    assert 0 < stats["skill_tokens_loaded"] < stats["skill_tokens_if_always_on"]


def test_approval_over_http(client, tmp_path):
    repo = make_repo(tmp_path / "repo")
    created = client.post(
        "/flows", json={"task": "add a mul function", "repository_path": str(repo), "approve": True}
    )
    run_id = created.json()["id"]

    def wait_for(predicate):
        for _ in range(300):
            data = client.get(f"/flows/{run_id}").json()
            if predicate(data):
                return data
            time.sleep(0.1)
        raise AssertionError(client.get(f"/flows/{run_id}").json()["events"][-3:])

    assert wait_for(lambda d: d["awaiting_approval"])["awaiting_approval"]["stage"] == "spec"
    assert client.post(f"/flows/{run_id}/decision", json={"approved": True}).json() == {"status": "approved"}
    assert wait_for(lambda d: (d["awaiting_approval"] or {}).get("stage") == "plan")
    assert client.post(f"/flows/{run_id}/decision", json={"approved": True}).status_code == 200
    assert wait_for(lambda d: d["status"] != "running")["status"] == "done"
