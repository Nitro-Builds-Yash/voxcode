"""The Flow engine end to end on a real temporary repo, with a scripted model and editor."""

import difflib
import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.conftest import ScriptedProvider
from voxcode.config.settings import settings
from voxcode.crew.trace import Trace
from voxcode.execution.patch import patch_service
from voxcode.flow.engine import Flow

pytestmark = pytest.mark.integration

SPEC = {
    "goal": "Add a mul function to mathlib",
    "non_goals": ["division"],
    "acceptance": ["mul(3, 4) returns 12"],
    "open_questions": [],
}
PLAN = {
    "tasks": [
        {
            "id": "t1",
            "title": "Add mul",
            "files": ["mathlib/ops.py"],
            "test": {"file": "tests/test_mul.py", "asserts": "mul(3, 4) is 12"},
            "description": "Add mul(a, b) returning the product in mathlib/ops.py",
            "depends_on": [],
        }
    ]
}
GOOD_TEST = "from mathlib.ops import mul\n\n\ndef test_mul():\n    assert mul(3, 4) == 12\n"
VACUOUS_TEST = "from mathlib.ops import add\n\n\ndef test_add_again():\n    assert add(1, 2) == 3\n"
GOOD_IMPL = "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n"
WRONG_IMPL = "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a + b\n"


def make_repo(root: Path, with_tests=True, failing=False) -> Path:
    (root / "mathlib").mkdir(parents=True)
    (root / "mathlib" / "__init__.py").write_text("")
    (root / "mathlib" / "ops.py").write_text("def add(a, b):\n    return a + b\n")
    if with_tests:
        (root / "tests").mkdir()
        (root / "tests" / "__init__.py").write_text("")
        (root / "tests" / "test_ops.py").write_text(
            f"from mathlib.ops import add\n\n\ndef test_add():\n    assert add(1, 2) == {4 if failing else 3}\n"
        )
    return root


def write(path: str, content: str):
    """An editor step: produce a diff that makes `path` hold `content`."""

    def step(repo: Path) -> str:
        target = repo / path
        old = target.read_text() if target.exists() else None
        lines = difflib.unified_diff(
            (old or "").splitlines(keepends=True),
            content.splitlines(keepends=True),
            "a/" + path if old is not None else "/dev/null",
            "b/" + path,
        )
        return "".join(lines)

    return step


class Editor:
    """Scripted editing agents: each name pops its next step; every call is recorded."""

    def __init__(self, **steps):
        self.steps, self.calls = {k: list(v) for k, v in steps.items()}, []

    def __call__(self, agent, query, guidance, repo):
        self.calls.append(SimpleNamespace(agent=agent, query=query, guidance=guidance))
        queue = self.steps[agent]
        step = queue.pop(0) if len(queue) > 1 else queue[0]
        return step(repo), f"{agent} step"


def llm(plan=PLAN, review=None, spec=SPEC):
    def replies(prompt):
        system = prompt.system_prompt
        if "You are the BRAINSTORMER" in system:
            return json.dumps(spec)
        if "You are the PLANNER" in system:
            return json.dumps(plan(prompt) if callable(plan) else plan)
        if "You are the REVIEWER" in system:
            return json.dumps(
                review(prompt) if callable(review) else review or {"spec_ok": True, "issues": []}
            )
        if "You are the DEBUGGER" in system:
            return "The multiply function adds instead of multiplying."
        return "Added mul with a test."

    return ScriptedProvider([replies])


def make_flow(repo, provider, editor, approve=False, monkeypatch=None):
    trace = Trace("add a mul function", str(repo), "flow", approve_plan=approve)
    registry = SimpleNamespace(get_provider=lambda: provider)
    flow = Flow(registry, None, None, trace, repo, "key", editor)
    flow._research = lambda: "notes: ops.py defines add"  # type: ignore[method-assign]
    return flow, trace


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(settings, "TEST_TIMEOUT_SECONDS", 60)


def gate_log(trace):
    return [(e.data["gate"], e.data["passed"]) for e in trace.events if e.agent == "gate"]


def test_happy_path_enforces_red_then_green(tmp_path):
    repo = make_repo(tmp_path / "repo")
    editor = Editor(
        tester=[write("tests/test_mul.py", VACUOUS_TEST), write("tests/test_mul.py", GOOD_TEST)],
        coder=[write("mathlib/ops.py", WRONG_IMPL), write("mathlib/ops.py", GOOD_IMPL)],
    )
    flow, trace = make_flow(repo, llm(), editor)
    flow.run()
    assert trace.status == "done", trace.result
    result = trace.result
    # the vacuous first test and the wrong first implementation were each rejected by a gate
    assert ("red", False) in gate_log(trace) and ("red", True) in gate_log(trace)
    assert ("green", False) in gate_log(trace) and ("green", True) in gate_log(trace)
    assert [t["status"] for t in result["tasks"]] == ["done"]
    assert result["tests"]["passed"] and result["review"]["approved"]
    # the patch carries the test and the code, and applies to the untouched original repo
    assert "tests/test_mul.py" in result["diff"] and "def mul" in result["diff"]
    assert patch_service.check(repo, result["diff"])[0]
    assert not (repo / "tests" / "test_mul.py").exists()  # the real repo is never touched
    # a failing attempt's retry carries the gate's reasons back to the model
    retries = [c for c in editor.calls if c.agent == "tester"]
    assert "passes before any implementation" in retries[1].query


def test_each_phase_loads_only_its_own_skill(tmp_path):
    repo = make_repo(tmp_path / "repo")
    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[write("mathlib/ops.py", GOOD_IMPL)]
    )
    provider = llm()
    flow, trace = make_flow(repo, provider, editor)
    flow.run()
    assert trace.status == "done"
    tester = next(c for c in editor.calls if c.agent == "tester")
    coder = next(c for c in editor.calls if c.agent == "coder")
    assert "ONLY the test" in tester.guidance and "ONLY the implementation" not in tester.guidance
    assert "ONLY the implementation" in coder.guidance and "ONLY the test" not in coder.guidance
    plan_prompt = next(p for p in provider.prompts if "You are the PLANNER" in p.system_prompt)
    assert (
        "plan for an engineer" in plan_prompt.system_prompt.lower()
        or "implementation plan" in plan_prompt.system_prompt
    )
    assert "ONLY the test" not in plan_prompt.system_prompt
    ctx = trace.result["context"]
    assert 0 < ctx["skill_tokens_loaded"] < ctx["skill_tokens_if_always_on"] and ctx["estimated"]
    phases = trace.to_dict()["phases"]
    assert {"brainstorm", "plan", "red", "green", "review", "finish"} <= set(phases)
    assert phases["plan"]["skill_tokens"] > 0 and phases["red"]["gates_passed"] == 1


def test_blocks_when_the_implementation_never_passes_and_leaves_nothing_behind(tmp_path):
    repo = make_repo(tmp_path / "repo")
    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[write("mathlib/ops.py", WRONG_IMPL)]
    )
    flow, trace = make_flow(repo, llm(), editor)
    flow.run()
    assert trace.status == "blocked"
    blocked = trace.result["blocked"]
    assert blocked["phase"] == "green" and blocked["task"] == "t1"
    assert trace.result["tasks"][0]["status"] == "blocked"
    assert "diff" not in trace.result  # a blocked flow never offers a patch to apply
    assert "def mul" not in trace.result["partial_diff"]  # the failed attempt was rolled back
    assert any(e.agent == "debugger" for e in trace.events)  # diagnosed after two failures
    assert len([c for c in editor.calls if c.agent == "coder"]) == settings.FLOW_TASK_RETRIES + 1
    assert "diagnosis" in editor.calls[-1].query.lower() or "Diagnosis" in editor.calls[-1].query


def test_scope_gate_stops_edits_outside_the_task(tmp_path):
    repo = make_repo(tmp_path / "repo")
    sneaky = write("mathlib/other.py", "x = 1\n")
    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[sneaky, write("mathlib/ops.py", GOOD_IMPL)]
    )
    flow, trace = make_flow(repo, llm(), editor)
    flow.run()
    assert trace.status == "done"
    scope = [e for e in trace.events if e.agent == "gate" and e.data["gate"] == "scope"]
    assert (
        scope
        and not scope[0].data["passed"]
        and "not one of this task's files" in scope[0].data["reasons"][0]
    )
    assert "other.py" not in trace.result["diff"]


def test_tests_cannot_be_edited_while_implementing(tmp_path):
    repo = make_repo(tmp_path / "repo")
    cheat = write("tests/test_mul.py", "def test_mul():\n    assert True\n")
    editor = Editor(tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[cheat])
    flow, trace = make_flow(repo, llm(), editor)
    flow.run()
    assert trace.status == "blocked"  # cheating by weakening the test is refused every time
    assert "do not edit tests" in " ".join(trace.result["blocked"]["reasons"])


def test_plan_gate_sends_a_bad_plan_back_then_accepts_the_fix(tmp_path):
    repo = make_repo(tmp_path / "repo")
    bad = {"tasks": [{**PLAN["tasks"][0], "description": "TODO decide later"}]}
    seen = []

    def plan(prompt):
        seen.append(prompt.user_prompt)
        return bad if len(seen) == 1 else PLAN

    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[write("mathlib/ops.py", GOOD_IMPL)]
    )
    flow, trace = make_flow(repo, llm(plan=plan), editor)
    flow.run()
    assert trace.status == "done" and len(seen) == 2
    assert "placeholder" in seen[1] and "Your plan was rejected" in seen[1]


def test_unfixable_plan_blocks_before_any_code_is_written(tmp_path):
    repo = make_repo(tmp_path / "repo")
    bad = {"tasks": [{**PLAN["tasks"][0], "files": []}]}
    editor = Editor(tester=[write("x", "")], coder=[write("x", "")])
    flow, trace = make_flow(repo, llm(plan=bad), editor)
    flow.run()
    assert trace.status == "blocked" and trace.result["blocked"]["phase"] == "plan"
    assert editor.calls == []


def test_flow_refuses_to_start_on_a_failing_or_missing_test_suite(tmp_path):
    for name, kwargs, expect in (
        ("failing", {"failing": True}, "already fail"),
        ("none", {"with_tests": False}, "runnable test suite"),
    ):
        repo = make_repo(tmp_path / name, **kwargs)
        editor = Editor(tester=[write("x", "")], coder=[write("x", "")])
        flow, trace = make_flow(repo, llm(), editor)
        flow.run()
        assert trace.status == "blocked" and trace.result["blocked"]["phase"] == "setup"
        assert expect in trace.result["blocked"]["reasons"][0] and editor.calls == []


def test_a_critical_review_issue_blocks_the_task(tmp_path):
    repo = make_repo(tmp_path / "repo")
    review = {"spec_ok": True, "issues": [{"severity": "critical", "text": "mul ignores negative numbers"}]}
    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[write("mathlib/ops.py", GOOD_IMPL)]
    )
    flow, trace = make_flow(repo, llm(review=review), editor)
    flow.run()
    assert trace.status == "blocked" and trace.result["blocked"]["phase"] == "review"
    assert trace.result["blocked"]["reasons"] == ["mul ignores negative numbers"]


def test_minor_issues_are_reported_but_do_not_block(tmp_path):
    repo = make_repo(tmp_path / "repo")
    review = {"spec_ok": True, "issues": [{"severity": "minor", "text": "rename a and b"}]}
    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[write("mathlib/ops.py", GOOD_IMPL)]
    )
    flow, trace = make_flow(repo, llm(review=review), editor)
    flow.run()
    assert trace.status == "done" and trace.result["review"]["issues"] == ["rename a and b"]


def test_token_budget_stops_the_flow(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "FLOW_MAX_TOKENS", 1)
    repo = make_repo(tmp_path / "repo")
    editor = Editor(tester=[write("x", "")], coder=[write("x", "")])
    flow, trace = make_flow(repo, llm(), editor)
    flow.run()
    assert trace.status == "blocked" and trace.result["blocked"]["phase"] == "budget"


def decide_when_waiting(trace, decisions):
    for decision in decisions:
        for _ in range(400):
            if trace.awaiting is not None:
                break
            time.sleep(0.05)
        assert trace.decide(decision)
        for _ in range(400):  # wait for the flow to consume it
            if trace.awaiting is None:
                break
            time.sleep(0.05)


def test_human_can_edit_the_spec_and_drop_plan_tasks(tmp_path):
    repo = make_repo(tmp_path / "repo")
    plan = {
        "tasks": [
            PLAN["tasks"][0],
            {**PLAN["tasks"][0], "id": "t2", "title": "Extra", "depends_on": ["t1"]},
        ]
    }
    editor = Editor(
        tester=[write("tests/test_mul.py", GOOD_TEST)], coder=[write("mathlib/ops.py", GOOD_IMPL)]
    )
    provider = llm(plan=plan)
    flow, trace = make_flow(repo, provider, editor, approve=True)
    worker = threading.Thread(target=flow.run)
    worker.start()
    decide_when_waiting(
        trace,
        [
            {
                "approved": True,
                "acceptance": ["mul(3, 4) returns 12", "mul(0, 5) returns 0"],
                "note": "ints only",
            },
            {"approved": True, "drop": ["t2"]},
        ],
    )
    worker.join(30)
    assert trace.status == "done", trace.result
    assert trace.result["spec"]["acceptance"][-1] == "mul(0, 5) returns 0"
    assert [t["id"] for t in trace.result["plan"]["tasks"]] == ["t1"]
    plan_prompt = next(p for p in provider.prompts if "You are the PLANNER" in p.system_prompt)
    assert "ints only" in plan_prompt.user_prompt  # the user's note reaches the planner


def test_rejecting_the_plan_cancels_without_touching_code(tmp_path):
    repo = make_repo(tmp_path / "repo")
    editor = Editor(tester=[write("x", "")], coder=[write("x", "")])
    flow, trace = make_flow(repo, llm(), editor, approve=True)
    worker = threading.Thread(target=flow.run)
    worker.start()
    decide_when_waiting(trace, [{"approved": True}, {"approved": False, "note": "too big"}])
    worker.join(30)
    assert trace.status == "cancelled" and "too big" in " ".join(e.text for e in trace.events)
    assert editor.calls == []
