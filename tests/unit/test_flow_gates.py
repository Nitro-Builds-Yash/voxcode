"""Flow gates and skills: pure checks, no model and no repository."""

from types import SimpleNamespace

from voxcode.flow import gates, skills


def task(**over):
    base = {
        "id": "t1",
        "title": "Add mul",
        "files": ["mathlib/ops.py"],
        "test": {"file": "tests/test_mul.py", "asserts": "mul(3, 4) is 12"},
        "description": "Add mul(a, b) returning the product in mathlib/ops.py",
        "depends_on": [],
    }
    return {**base, **over}


def report(passed, output="", timed_out=False):
    return SimpleNamespace(passed=passed, output=output, timed_out=timed_out)


def test_spec_needs_goal_and_testable_criteria():
    ok = gates.normalize_spec({"goal": "Add a mul function", "acceptance": ["mul(3, 4) returns 12"]}, "t")
    assert gates.check_spec(ok).passed
    empty = gates.normalize_spec({"goal": "x"}, "t")
    result = gates.check_spec(empty)
    assert not result.passed and len(result.reasons) == 2
    vague = gates.normalize_spec({"goal": "Add a mul function", "acceptance": ["works as needed"]}, "t")
    assert not gates.check_spec(vague).passed


def test_plan_gate_accepts_a_concrete_plan():
    assert gates.check_plan({"tasks": [task()]}).passed


def test_plan_gate_rejects_placeholders_big_tasks_and_bad_tests():
    plan = {
        "tasks": [
            task(description="TODO: figure out the details later"),
            task(id="t2", files=[f"a{i}.py" for i in range(6)]),
            task(id="t3", test={"file": "mathlib/ops.py", "asserts": "x works"}),
            task(id="t4", files=["../escape.py"]),
        ]
    }
    reasons = " ".join(gates.check_plan(plan).reasons)
    assert "placeholder" in reasons and "max 5" in reasons
    assert "does not look like a test file" in reasons and "unsafe path" in reasons


def test_plan_gate_rejects_cycles_unknown_deps_duplicates_and_too_many_tasks():
    cyc = {"tasks": [task(id="a", depends_on=["b"]), task(id="b", depends_on=["a"])]}
    assert any("cycle" in r for r in gates.check_plan(cyc).reasons)
    unknown = {"tasks": [task(depends_on=["zzz"])]}
    assert any("unknown task" in r for r in gates.check_plan(unknown).reasons)
    dup = {"tasks": [task(), task()]}
    assert any("used twice" in r for r in gates.check_plan(dup).reasons)
    many = {"tasks": [task(id=f"t{i}") for i in range(13)]}
    assert any("13 tasks" in r for r in gates.check_plan(many).reasons)


def test_tasks_are_ordered_by_dependency():
    tasks = [task(id="b", depends_on=["a"]), task(id="a")]
    assert [t["id"] for t in gates.order_tasks(tasks)] == ["a", "b"]


def diff_for(path):
    return f"--- /dev/null\n+++ b/{path}\n@@ -0,0 +1 @@\n+x = 1\n"


def test_scope_gate_limits_files_and_test_edits():
    assert gates.check_scope(diff_for("tests/test_mul.py"), {"tests/test_mul.py"}, tests_only=True).passed
    assert not gates.check_scope(diff_for("mathlib/ops.py"), {"mathlib/ops.py"}, tests_only=True).passed
    assert not gates.check_scope(diff_for("other.py"), {"mathlib/ops.py"}).passed
    assert not gates.check_scope(diff_for("tests/test_mul.py"), {"tests/test_mul.py"}, no_tests=True).passed
    assert not gates.check_scope("", {"a.py"}).passed
    assert not gates.check_scope(diff_for("../x.py"), {"../x.py"}).passed  # unsafe paths never pass


def test_red_gate_requires_a_failing_new_test():
    files = ["tests/test_mul.py"]
    assert gates.check_red(report(False, "FAILED tests/test_mul.py::test_mul - ImportError"), files).passed
    assert not gates.check_red(report(True, "1 passed"), files).passed  # passes before implementing
    assert not gates.check_red(report(False, "tests/test_mul.py SyntaxError: bad"), files).passed
    assert not gates.check_red(report(False, "FAILED tests/test_other.py::t"), files).passed
    assert not gates.check_red(report(False, "x", timed_out=True), files).passed
    assert not gates.check_red(None, files).passed


def test_green_gate():
    assert gates.check_green(report(True)).passed
    assert not gates.check_green(report(False)).passed and not gates.check_green(None).passed


def test_review_gate_blocks_only_on_critical_or_spec_failure():
    ok = gates.normalize_review(
        {"spec_ok": True, "issues": [{"severity": "minor", "text": "naming"}, "plain string"]}
    )
    assert gates.check_review(ok).passed and ok["issues"][1]["severity"] == "important"
    bad = gates.normalize_review({"issues": [{"severity": "critical", "text": "divides by zero"}]})
    assert gates.check_review(bad).reasons == ["divides by zero"]
    assert not gates.check_review(gates.normalize_review({"spec_ok": False})).passed


def test_skills_load_one_phase_at_a_time():
    assert {"brainstorm", "plan", "red", "green", "review", "debug", "finish"} <= {
        s["phase"] for s in skills.catalog()
    }
    assert "ONLY the test" in skills.for_phase("red").body
    assert "ONLY the implementation" in skills.for_phase("green").body
    assert skills.for_phase("nope") is None
    biggest = max(s["tokens"] for s in skills.catalog())
    assert biggest < skills.always_on_tokens() / 3  # one phase costs a fraction of loading all of them
