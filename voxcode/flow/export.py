"""Export the skills for other coding agents (Claude Code, Cursor, anything that reads AGENTS.md).

Every format keeps the skills separate so an agent loads only the one for its current step.
Code-enforced gates are available to any harness through `voxcode flow check`.
"""

from __future__ import annotations

import json
from pathlib import Path

from voxcode.flow import skills

OVERVIEW = """Work in phases and load only the skill for the phase you are in.

1. brainstorm: 2-3 approaches with trade-offs and a recommendation, ask only questions that change the
   build, then a spec (goal, non-goals, testable acceptance criteria). Get it approved.
2. plan: small tasks, each with exact files, a test file, and no placeholders.
3. per task: red (write only the test, run it, it MUST fail) -> green (smallest change, do not edit
   the test, touch only the task's files, tests MUST pass) -> review against the spec.
   Review issues are claims to check, not orders: fix what is right, push back on what is wrong.
4. final review of the whole change, run the full suite, then summarise. Work on a branch or git
   worktree, and finish by choosing: merge, open a pull request, keep it, or discard (confirm first).

Gates are facts, not opinions: a test that passes before the implementation is not a test, and
"done" means the suite ran and passed. When a task fails twice, diagnose the root cause before
trying again.

Check a plan before building (exit code 1 lists what to fix):  voxcode flow check plan plan.json
Check a spec:                                                    voxcode flow check spec spec.json
"""

FORMATS = ("claude", "agents", "cursor")
HOOK_COMMAND = "voxcode flow bootstrap"
HOOK_MATCHER = "startup|resume|clear|compact"


def bootstrap_text() -> str:
    """The short overview a session-start hook prints: the phases and where the skills are, not the skills."""
    names = ", ".join(s.name for s in skills.load_all().values())
    return f"{OVERVIEW}\nSkills (load only the one you need): {names}.\n"


def install_claude_hook(out: Path) -> Path:
    """Add a SessionStart hook to `<out>/.claude/settings.json`, keeping everything else in the file.

    Idempotent. Refuses to touch a settings file that is not valid JSON rather than overwrite it.
    """
    path = out / ".claude" / "settings.json"
    data: dict = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8") or "{}")
        except ValueError as exc:
            raise ValueError(f"{path} is not valid JSON; fix it first so nothing is overwritten") from exc
        if not isinstance(data, dict):
            raise ValueError(f"{path} must hold a JSON object")
    groups = data.setdefault("hooks", {}).setdefault("SessionStart", [])
    already = any(hook.get("command") == HOOK_COMMAND for group in groups for hook in group.get("hooks", []))
    if not already:
        groups.append({"matcher": HOOK_MATCHER, "hooks": [{"type": "command", "command": HOOK_COMMAND}]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def export(fmt: str, out: Path, hook: bool = False) -> list[Path]:
    """Write the skills in `fmt` under `out`; returns the files written."""
    if fmt not in FORMATS:
        raise ValueError(f"Unknown format {fmt!r}; choose one of {', '.join(FORMATS)}")
    written: list[Path] = []

    def write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(path)

    if hook and fmt != "claude":
        raise ValueError("--hook only applies to the claude format")
    items = list(skills.load_all().values())
    if fmt == "claude":
        write(
            out / ".claude/skills/voxcode-flow/SKILL.md",
            f"---\nname: voxcode-flow\ndescription: Use when building or changing code: spec first, test first, "
            f"gated phases. Load the phase skill you need.\n---\n{OVERVIEW}\n"
            + "Phase skills: "
            + ", ".join(f"voxcode-{s.name}" for s in items)
            + ".\n",
        )
        for s in items:
            write(
                out / f".claude/skills/voxcode-{s.name}/SKILL.md",
                f"---\nname: voxcode-{s.name}\ndescription: {s.description}\n---\n{s.body}\n",
            )
    elif fmt == "agents":
        index = "\n".join(f"- `.voxcode-flow/skills/{s.name}.md`: {s.description}" for s in items)
        write(
            out / "AGENTS.md",
            f"# Workflow (VoxCode Flow)\n\n{OVERVIEW}\nRead only the skill you need:\n\n{index}\n",
        )
        for s in items:
            write(out / f".voxcode-flow/skills/{s.name}.md", f"# {s.name}\n\n{s.body}\n")
    else:  # cursor: agent-requested rules, so each is pulled in only when its description matches
        write(
            out / ".cursor/rules/voxcode-flow.mdc",
            f"---\ndescription: Spec-first, test-first workflow with gated phases for building or changing code\n"
            f"alwaysApply: false\n---\n{OVERVIEW}\n",
        )
        for s in items:
            write(
                out / f".cursor/rules/voxcode-{s.name}.mdc",
                f"---\ndescription: {s.description}\nalwaysApply: false\n---\n{s.body}\n",
            )
    if hook:
        written.append(install_claude_hook(out))
    return written
