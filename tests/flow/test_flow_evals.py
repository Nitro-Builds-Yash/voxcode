"""The flow eval harness and its scenarios."""

import difflib
import shutil
from pathlib import Path

import pytest

from voxcode.crew.trace import Trace
from voxcode.execution.testing.test_runner import run_tests
from voxcode.flow import evals

ROOT = Path(__file__).resolve().parents[2] / "examples" / "flow-evals"
SCENARIOS = evals.load_scenarios(ROOT)


def solution_diff(scenario) -> str:
    """A unified diff from the scenario's repo to its reference solution."""
    out = []
    for path in sorted(p for p in scenario.solution.rglob("*.py")):
        rel = path.relative_to(scenario.solution).as_posix()
        old_path = scenario.repo / rel
        old = old_path.read_text().splitlines(keepends=True) if old_path.exists() else []
        out += difflib.unified_diff(
            old,
            path.read_text().splitlines(keepends=True),
            f"a/{rel}" if old_path.exists() else "/dev/null",
            f"b/{rel}",
        )
    return "".join(out)


def finished(diff: str, status="done") -> Trace:
    trace = Trace("t", "/r", "flow")
    trace.set_phase("green")
    trace.add_usage("coder", "scripted-model", 100, 50)
    trace.record_gate(False)
    trace.record_retry()
    trace.finish(status, diff=diff)
    return trace


def test_there_are_scenarios():
    assert {s.name for s in SCENARIOS} >= {"slugify", "min-stack", "pagination-bug"}


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
def test_scenarios_are_fair(scenario, tmp_path):
    """The starting repo passes, the hidden tests fail on it, and the reference solution passes them."""
    work = tmp_path / "repo"
    evals.copy_tree(scenario.repo, work)
    assert run_tests(work, 60).passed, "the starting repository's own tests must pass"
    evals.copy_tree(scenario.hidden, work)
    assert not run_tests(work, 60).passed, "the hidden tests must fail before the change"
    shutil.rmtree(work)
    evals.copy_tree(scenario.repo, work)
    evals.copy_tree(scenario.solution, work)
    evals.copy_tree(scenario.hidden, work)
    assert run_tests(work, 60).passed, "the reference solution must satisfy the hidden tests"


def test_evaluate_scores_a_good_patch_and_a_missing_one():
    scenario = next(s for s in SCENARIOS if s.name == "slugify")
    good = evals.evaluate(scenario, "flow", lambda task, repo: finished(solution_diff(scenario)))
    assert good["resolved"] and good["applied"] and good["tokens"] == 150
    assert good["gates_failed"] == 1 and good["retries"] == 1
    none = evals.evaluate(scenario, "crew", lambda task, repo: finished("", status="blocked"))
    assert not none["resolved"] and not none["patch"] and none["status"] == "blocked"


def test_evaluate_rejects_patches_that_do_not_fix_the_hidden_tests():
    scenario = next(s for s in SCENARIOS if s.name == "slugify")
    wrong = (
        "--- a/textkit/strings.py\n+++ b/textkit/strings.py\n@@ -1,2 +1,5 @@\n"
        ' def title_case(text):\n     return " ".join(word.capitalize() for word in text.split())\n'
        "+\n+\n+def slugify(text):\n+    return text.lower()\n"
    )
    row = evals.evaluate(scenario, "flow", lambda task, repo: finished(wrong))
    assert row["applied"] and not row["resolved"]


def test_a_crashing_runner_is_an_unresolved_error_not_a_crash():
    scenario = SCENARIOS[0]

    def boom(task, repo):
        raise RuntimeError("model unreachable")

    row = evals.evaluate(scenario, "flow", boom)
    assert row["status"] == "error" and "unreachable" in row["error"] and not row["resolved"]


def test_aggregate_and_render():
    rows = [
        {
            "scenario": "a",
            "mode": "flow",
            "status": "done",
            "resolved": True,
            "patch": True,
            "tokens": 1000,
            "cost_usd": 0.01,
            "seconds": 10,
        },
        {
            "scenario": "b",
            "mode": "flow",
            "status": "blocked",
            "resolved": False,
            "patch": False,
            "tokens": 3000,
            "cost_usd": 0.03,
            "seconds": 20,
        },
        {
            "scenario": "a",
            "mode": "crew",
            "status": "done",
            "resolved": False,
            "patch": True,
            "tokens": 500,
            "cost_usd": 0.0,
            "seconds": 5,
        },
    ]
    agg = evals.aggregate(rows)
    assert agg["flow"] == {
        "runs": 2,
        "resolved": 1,
        "patched": 1,
        "avg_tokens": 2000,
        "avg_cost_usd": 0.02,
        "avg_seconds": 15.0,
    }
    text = evals.render(rows)
    assert "| flow | 2 | 1/2 | 1/2 | 2,000 | $0.0200 | 15.0 |" in text and "n/a" in text


def test_run_all_runs_every_mode_per_repeat():
    scenarios = [s for s in SCENARIOS if s.name == "slugify"]
    calls = []

    def runner(task, repo):
        calls.append(task)
        return finished("")

    rows = evals.run_all(scenarios, {"flow": runner, "crew": runner}, ["flow", "crew"], repeat=2)
    assert len(rows) == 4 == len(calls)
