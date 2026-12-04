"""Diagnosing a flow run, and the scrubbed bundle that is safe to share."""

import json

from voxcode.flow import diagnose


def phase(tokens, retries=0):
    return {
        "input_tokens": tokens,
        "output_tokens": 0,
        "calls": 1,
        "retries": retries,
        "gates_passed": 0,
        "gates_failed": 0,
        "skill_tokens": 0,
        "seconds": 1,
    }


def gate(passed, reason="the test passes before any implementation"):
    return {
        "t": 1.0,
        "agent": "gate",
        "kind": "result",
        "text": "red (t1): blocked",
        "data": {"gate": "red", "passed": passed, "reasons": [] if passed else [reason], "task": "t1"},
    }


def run(**result):
    return {
        "id": "r1",
        "status": "blocked",
        "repository_path": "/home/someone/secret-project",
        "total_tokens": 1000,
        "phases": {"green": phase(800, retries=2), "plan": phase(200)},
        "events": [
            gate(False),
            gate(False),
            {
                "t": 2.0,
                "agent": "coder",
                "kind": "result",
                "text": "def secret(): ...",
                "data": {"diff": "+x"},
            },
            {"t": 3.0, "agent": "flow", "kind": "phase", "text": "green", "data": {}},
        ],
        "result": {
            "diff": "+secret code",
            "blocked": {"phase": "green", "task": "t1", "reasons": ["tests fail"]},
            "context": {"skill_tokens_loaded": 100, "skill_tokens_if_always_on": 900},
            **result,
        },
    }


def test_findings_name_the_block_the_repeats_and_the_cost():
    text = " ".join(diagnose.diagnose(run())["findings"])
    assert "Stopped at green (t1)" in text and "plan or the design may be wrong" in text
    assert "rejected the same thing 2 times" in text
    assert "Most tokens went to green: 800 of 1,000 (80%)" in text
    assert "80% of tokens were spent in phases that needed retries" in text
    assert "800 fewer" in text


def test_a_clean_run_says_so():
    clean = {"id": "r2", "status": "done", "phases": {}, "events": [], "result": {}}
    assert diagnose.diagnose(clean)["findings"] == [
        "Nothing unusual: no gate fired and no retries were needed."
    ]


def test_bundle_keeps_shape_and_numbers_but_no_code_or_paths():
    shared = diagnose.bundle(run())
    dumped = json.dumps(shared)
    assert shared["repository"] == "secret-project" and "/home/someone" not in dumped
    assert "secret" not in dumped.replace("secret-project", "") and "diff" not in dumped
    assert shared["total_tokens"] == 1000 and shared["blocked"]["phase"] == "green"
    kinds = {(e["agent"], e["kind"]): e["text"] for e in shared["events"]}
    assert kinds[("coder", "result")] == "" and kinds[("flow", "phase")] == "green"
