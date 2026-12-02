"""The design and plan documents a flow writes into the patch (docs/flow/specs, docs/flow/plans)."""

from __future__ import annotations

import datetime
import re
from pathlib import Path


def slug(text: str, limit: int = 40) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:limit].strip("-") or "change"


def render_design(spec: dict) -> str:
    lines = [f"# Design: {spec['goal']}", "", "## Not in scope", ""]
    lines += [f"- {n}" for n in spec["non_goals"]] or ["- (nothing listed)"]
    lines += ["", "## Approaches", ""]
    for a in spec["approaches"]:
        mark = " (chosen)" if a["name"] == spec["chosen"] else ""
        lines += [f"### {a['name']}{mark}", "", a["summary"], ""]
        if a["tradeoffs"]:
            lines += [f"Trade-offs: {a['tradeoffs']}", ""]
    if spec.get("why_one"):
        lines += [f"Why only one: {spec['why_one']}", ""]
    lines += ["## Acceptance criteria", ""] + [f"- {c}" for c in spec["acceptance"]]
    answers = spec.get("answers") or []
    if answers:
        lines += ["", "## Decisions from you", ""] + [f"- {a['question']} {a['answer']}" for a in answers]
    assumed = spec.get("assumptions") or []
    if assumed:
        lines += ["", "## Assumptions (not confirmed)", ""] + [f"- {a}" for a in assumed]
    return "\n".join(lines) + "\n"


def render_plan(spec: dict, plan: dict) -> str:
    lines = [f"# Plan: {spec['goal']}", ""]
    for t in plan["tasks"]:
        lines += [
            f"## {t['id']}: {t['title']}",
            "",
            t["description"],
            "",
            f"- Test first: `{t['test']['file']}`, asserts {t['test']['asserts']}",
            f"- Files: {', '.join(f'`{f}`' for f in t['files'])}",
        ]
        if t["depends_on"]:
            lines.append(f"- After: {', '.join(t['depends_on'])}")
        lines.append("")
    return "\n".join(lines)


def write_docs(root: Path, spec: dict, plan: dict, today: datetime.date | None = None) -> list[str]:
    """Write both documents under `root`; returns their repo-relative paths."""
    day = (today or datetime.date.today()).isoformat()
    name = slug(spec["goal"])
    files = {
        f"docs/flow/specs/{day}-{name}-design.md": render_design(spec),
        f"docs/flow/plans/{day}-{name}-plan.md": render_plan(spec, plan),
    }
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return list(files)
