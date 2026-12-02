"""Exporting skills for other agents, and the `voxcode flow` command line."""

import json

import pytest

from voxcode import cli
from voxcode.flow import export, skills


def test_claude_format_has_one_skill_per_phase_plus_an_overview(tmp_path):
    files = export.export("claude", tmp_path)
    names = {p.parent.name for p in files}
    assert "voxcode-flow" in names and {f"voxcode-{s}" for s in skills.load_all()} <= names
    text = (tmp_path / ".claude/skills/voxcode-tdd/SKILL.md").read_text()
    assert text.startswith("---\nname: voxcode-tdd\ndescription: ") and "ONLY the test" in text
    assert "voxcode flow check plan" in (tmp_path / ".claude/skills/voxcode-flow/SKILL.md").read_text()


def test_agents_format_indexes_skills_without_inlining_them(tmp_path):
    export.export("agents", tmp_path)
    agents = (tmp_path / "AGENTS.md").read_text()
    assert ".voxcode-flow/skills/implement.md" in agents and "ONLY the implementation" not in agents
    assert "ONLY the implementation" in (tmp_path / ".voxcode-flow/skills/implement.md").read_text()


def test_cursor_rules_are_requested_not_always_on(tmp_path):
    export.export("cursor", tmp_path)
    rule = (tmp_path / ".cursor/rules/voxcode-plan.mdc").read_text()
    assert "alwaysApply: false" in rule and "description:" in rule


def test_unknown_format(tmp_path):
    with pytest.raises(ValueError):
        export.export("vim", tmp_path)


GOOD_PLAN = {
    "tasks": [
        {
            "id": "t1",
            "title": "Add mul",
            "files": ["mathlib/ops.py"],
            "test": {"file": "tests/test_mul.py", "asserts": "mul(3, 4) is 12"},
            "description": "Add mul(a, b) returning the product in mathlib/ops.py",
        }
    ]
}


def test_check_command_exit_codes(tmp_path, capsys):
    good, bad = tmp_path / "good.json", tmp_path / "bad.json"
    good.write_text(json.dumps(GOOD_PLAN))
    bad.write_text(
        json.dumps({"tasks": [{**GOOD_PLAN["tasks"][0], "description": "TODO later", "files": []}]})
    )
    cli.main(["flow", "check", "plan", str(good)])  # returns normally on success
    assert "plan: passed" in capsys.readouterr().out
    with pytest.raises(SystemExit) as raised:
        cli.main(["flow", "check", "plan", str(bad)])
    assert raised.value.code == 1
    assert "placeholder" in capsys.readouterr().out
    with pytest.raises(SystemExit) as missing:
        cli.main(["flow", "check", "spec", str(tmp_path / "nope.json")])
    assert missing.value.code == 2


def test_skills_and_export_commands(tmp_path, capsys):
    cli.main(["flow", "skills"])
    out = capsys.readouterr().out
    assert "red" in out and "tokens" in out
    cli.main(["flow", "export", "--format", "agents", "--out", str(tmp_path)])
    assert (tmp_path / "AGENTS.md").exists()


def test_hook_is_merged_without_clobbering_settings_and_is_idempotent(tmp_path):
    settings_file = tmp_path / ".claude" / "settings.json"
    settings_file.parent.mkdir()
    settings_file.write_text(
        json.dumps(
            {
                "permissions": {"allow": ["Bash(ls)"]},
                "hooks": {
                    "SessionStart": [
                        {"matcher": "startup", "hooks": [{"type": "command", "command": "echo hi"}]}
                    ]
                },
            }
        )
    )
    export.export("claude", tmp_path, hook=True)
    export.export("claude", tmp_path, hook=True)
    data = json.loads(settings_file.read_text())
    assert data["permissions"] == {"allow": ["Bash(ls)"]}
    groups = data["hooks"]["SessionStart"]
    assert groups[0]["hooks"][0]["command"] == "echo hi"
    ours = [g for g in groups if g["hooks"][0]["command"] == "voxcode flow bootstrap"]
    assert len(ours) == 1 and ours[0]["matcher"] == "startup|resume|clear|compact"


def test_hook_refuses_to_overwrite_a_broken_settings_file(tmp_path):
    settings_file = tmp_path / ".claude" / "settings.json"
    settings_file.parent.mkdir()
    settings_file.write_text("{not json")
    with pytest.raises(ValueError, match="not valid JSON"):
        export.install_claude_hook(tmp_path)
    assert settings_file.read_text() == "{not json"
    with pytest.raises(ValueError, match="claude format"):
        export.export("agents", tmp_path, hook=True)


def test_bootstrap_is_a_short_overview_not_the_skills(capsys):
    cli.main(["flow", "bootstrap"])
    out = capsys.readouterr().out
    assert "brainstorm" in out and "receive-review" in out and "ONLY the test" not in out
    assert len(out) < 3000


def test_skill_new_and_lint_commands(tmp_path, capsys):
    cli.main(["flow", "skill", "new", "my-red", "--phase", "red", "--repo", str(tmp_path)])
    target = tmp_path / ".voxcode" / "flow-skills" / "my-red.md"
    assert target.exists()
    with pytest.raises(SystemExit) as again:  # never overwrite
        cli.main(["flow", "skill", "new", "my-red", "--phase", "red", "--repo", str(tmp_path)])
    assert again.value.code == 2
    capsys.readouterr()
    with pytest.raises(SystemExit) as untouched:  # the scaffold text must be replaced
        cli.main(["flow", "skill", "lint", str(target.parent)])
    assert untouched.value.code == 1 and "scaffold" in capsys.readouterr().out
    target.write_text(
        "---\nname: my-red\nphase: red\ndescription: Use when writing a failing test in this project\n---\nUse pytest fixtures.\n"
    )
    cli.main(["flow", "skill", "lint", str(target.parent)])
    assert "ok  my-red.md" in capsys.readouterr().out
    cli.main(["flow", "skill", "lint"])  # the built-in skills
    assert "FIX" not in capsys.readouterr().out


def test_diagnose_command_and_bundle(tmp_path, capsys, monkeypatch):
    from voxcode.crew.trace import Trace, trace_store

    monkeypatch.setattr(trace_store, "_root", tmp_path / "crew")
    monkeypatch.setattr(trace_store, "_traces", {})
    trace = Trace("do x", "/home/me/proj", "flow")
    trace.finish("blocked", blocked={"phase": "green", "task": "t1", "reasons": ["tests fail"]})
    trace_store.add(trace)
    trace_store.save(trace)
    bundle = tmp_path / "share.json"
    cli.main(["flow", "diagnose", trace.id, "--bundle", str(bundle)])
    out = capsys.readouterr().out
    assert "Stopped at green (t1)" in out and "scrubbed" in out
    assert json.loads(bundle.read_text())["repository"] == "proj"
    with pytest.raises(SystemExit) as missing:
        cli.main(["flow", "diagnose", "nope"])
    assert missing.value.code == 2


def test_tests_run_with_the_repos_own_python_when_it_has_a_venv(tmp_path):
    from voxcode.execution.testing import test_runner

    (tmp_path / "test_thing.py").write_text("def test_x():\n    assert True\n")
    assert test_runner.detect_test_command(tmp_path)[0] != str(tmp_path / ".venv" / "bin" / "python")
    python = tmp_path / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\n")
    command = test_runner.detect_test_command(tmp_path)
    assert command[0] == str(python) and command[1:3] == ["-m", "pytest"]


def test_root_level_test_files_count_as_a_test_suite(tmp_path):
    from voxcode.execution.testing import test_runner

    assert test_runner.detect_test_command(tmp_path) is None
    (tmp_path / "widget_test.py").write_text("def test_x():\n    assert True\n")
    assert test_runner.detect_test_command(tmp_path) is not None
