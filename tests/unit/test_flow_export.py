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
