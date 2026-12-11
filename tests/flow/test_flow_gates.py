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
    ok = gates.normalize_spec(
        {
            "goal": "Add a mul function",
            "approaches": [{"name": "Plain", "summary": "A plain function in calc.py"}],
            "why_one": "A class would be overkill for one operation",
            "acceptance": ["mul(3, 4) returns 12"],
        },
        "t",
    )
    assert gates.check_spec(ok).passed
    empty = gates.normalize_spec({"goal": "x"}, "t")
    result = gates.check_spec(empty)
    assert not result.passed and len(result.reasons) == 3
    vague = gates.normalize_spec(
        {
            "goal": "Add a mul function",
            "approaches": [{"name": "Plain", "summary": "A plain function in calc.py"}],
            "why_one": "A class would be overkill for one operation",
            "acceptance": ["works as needed"],
        },
        "t",
    )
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
    assert {"brainstorm", "plan", "red", "green", "review", "debug", "fix", "finish"} <= {
        s["phase"] for s in skills.catalog()
    }
    assert "ONLY the test" in skills.for_phase("red").body
    assert "ONLY the implementation" in skills.for_phase("green").body
    assert skills.for_phase("nope") is None
    biggest = max(s["tokens"] for s in skills.catalog())
    assert biggest < skills.always_on_tokens() / 3  # one phase costs a fraction of loading all of them


def _spec(**over):
    base = {
        "goal": "Add a mul function",
        "approaches": [
            {"name": "Plain", "summary": "A plain function in calc.py", "recommended": True},
            {"name": "Class", "summary": "Wrap numbers in a class"},
        ],
        "acceptance": ["mul(3, 4) returns 12"],
    }
    return gates.normalize_spec({**base, **over}, "t")


def test_spec_gate_wants_approaches_and_picks_the_recommended_one():
    spec = _spec()
    assert gates.check_spec(spec).passed and spec["chosen"] == "Plain"
    assert _spec(approaches=[])["chosen"] == ""
    assert not gates.check_spec(_spec(approaches=[])).passed
    single = [{"name": "Plain", "summary": "A plain function in calc.py"}]
    assert not gates.check_spec(_spec(approaches=single)).passed  # one approach needs a reason
    assert gates.check_spec(_spec(approaches=single, why_one="Anything else is overkill here")).passed
    too_many = [{"name": f"A{i}", "summary": "some approach summary"} for i in range(5)]
    assert not gates.check_spec(_spec(approaches=too_many)).passed


def test_review_gate_quality_verdict_only_blocks_when_required():
    review = gates.normalize_review({"spec_ok": True, "quality_ok": False, "issues": []})
    assert gates.check_review(review).passed
    assert not gates.check_review(review, require_quality=True).passed


def test_every_built_in_skill_passes_its_own_lint():
    for skill in skills.load_all().values():
        assert skills.lint(skill) == [], skill.name


def test_lint_catches_the_things_that_make_a_skill_costly_or_useless():
    def make(**over):
        base = {
            "name": "tidy",
            "phase": "review",
            "description": "Use when tidying code after the tests pass",
            "body": "Keep it short.",
        }
        return skills.Skill(**{**base, **over})

    assert skills.lint(make()) == []
    assert any("phase" in p for p in skills.lint(make(phase="deploy")))
    assert any("description" in p for p in skills.lint(make(description="short")))
    assert any("no body" in p for p in skills.lint(make(body="")))
    assert any("budget" in p for p in skills.lint(make(body="word " * 400)))
    assert any("placeholder" in p for p in skills.lint(make(body="TODO write this")))
    assert any("one word" in p for p in skills.lint(make(name="two words")))


def test_project_skills_replace_built_in_ones_for_their_phase(tmp_path):
    mine = tmp_path / "flow-skills"
    mine.mkdir()
    (mine / "strict-red.md").write_text(
        "---\nname: strict-red\nphase: red\ndescription: Use when writing a failing test in this project\n---\nAlways use pytest fixtures.\n"
    )
    assert skills.for_phase("red", mine).body == "Always use pytest fixtures."
    assert "ONLY the test" in skills.for_phase("red").body  # the built-in is untouched elsewhere
    assert "ONLY the implementation" in skills.for_phase("green", mine).body
    assert "strict-red" in skills.load_all(mine) and "strict-red" not in skills.load_all()
    assert "ONLY the test" in skills.for_phase("red", tmp_path / "missing").body  # a missing dir is fine


def _parse_spec(**over):
    base = {"goal": "Add a mul function", "acceptance": ["mul(3, 4) returns 12"]}
    return gates.normalize_spec({**base, **over}, "t")


def test_spec_accepts_the_shapes_models_actually_send():
    strings = _parse_spec(approaches=["Plain function: add mul to calc.py", "Class based: wrap numbers"])
    assert gates.check_spec(strings).passed and strings["approaches"][0]["name"] == "Plain function"
    named = _parse_spec(approaches={"Plain": "Add mul to calc.py", "Class": "Wrap numbers in a class"})
    assert gates.check_spec(named).passed and [a["name"] for a in named["approaches"]] == ["Plain", "Class"]
    lone = _parse_spec(
        approaches=[{"name": "A", "summary": "A plain function"}],
        why_one="Nothing else is worth it",
        acceptance="- mul(3, 4) returns 12\n- mul(0, 5) returns 0",
    )
    assert lone["acceptance"] == ["mul(3, 4) returns 12", "mul(0, 5) returns 0"]
    picked = _parse_spec(
        approaches=[
            {"name": "A", "summary": "A plain function", "recommended": "false"},
            {"name": "B", "summary": "A class based one", "recommended": "true"},
        ]
    )
    assert picked["chosen"] == "B"  # the string "false" is not a yes
    questions = _parse_spec(open_questions=[{"question": "floats?"}, None, "", "  negatives?  "])
    assert questions["open_questions"] == ["floats?", "negatives?"]


def test_plan_accepts_paths_as_a_string_and_numeric_dependencies():
    plan = gates.normalize_plan(
        {
            "tasks": [
                {
                    "id": 1,
                    "title": "Add mul",
                    "files": "mathlib/ops.py, mathlib/__init__.py",
                    "test": "tests/test_mul.py",
                    "description": "Add mul(a, b) returning the product",
                },
                {
                    "id": 2,
                    "title": "Add div",
                    "files": ["mathlib/ops.py"],
                    "test": {"file": "tests/test_div.py", "asserts": "div(6, 3) is 2"},
                    "description": "Add div(a, b) returning the quotient",
                    "depends_on": [1],
                },
            ]
        }
    )
    assert plan["tasks"][0]["files"] == ["mathlib/ops.py", "mathlib/__init__.py"]
    assert plan["tasks"][1]["depends_on"] == ["1"] and plan["tasks"][0]["id"] == "1"


def test_review_gate_fails_closed_on_the_shapes_models_send():
    block = lambda raw: not gates.check_review(gates.normalize_review(raw)).passed  # noqa: E731
    assert block({"spec_ok": "false"})  # a string "false" must not read as approval
    assert block({"spec_ok": "no"}) and block({"spec_ok": 0})
    assert block({"issues": [{"severity": "blocker", "description": "crashes on empty input"}]})
    assert block({"issues": [{"severity": "Critical", "message": "wrong result"}]})
    assert gates.normalize_review({"issues": "none"})["issues"][0]["text"] == "none"  # not split per letter
    assert not block({"spec_ok": "true", "issues": []}) and not block(None)
    assert not gates.check_review(
        gates.normalize_review({"quality_ok": "false"}), require_quality=True
    ).passed
