"""Skills: short markdown playbooks, loaded one phase at a time.

Loading only the current phase's skill keeps the context small; `always_on_tokens`
is what it would cost to put every skill in every call instead.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent / "skills"


def estimate_tokens(text: str) -> int:
    """A cheap estimate (about four characters per token); good enough to compare designs."""
    return max(1, len(text) // 4) if text else 0


@dataclass(frozen=True)
class Skill:
    name: str
    phase: str
    description: str
    body: str

    @property
    def tokens(self) -> int:
        return estimate_tokens(self.body)


def _parse(path: Path) -> Skill:
    text = path.read_text(encoding="utf-8")
    meta: dict[str, str] = {}
    body = text
    if text.startswith("---\n"):
        head, _, body = text[4:].partition("\n---\n")
        for line in head.splitlines():
            key, _, value = line.partition(":")
            meta[key.strip()] = value.strip()
    return Skill(
        name=meta.get("name", path.stem),
        phase=meta.get("phase", path.stem),
        description=meta.get("description", ""),
        body=body.strip(),
    )


KNOWN_PHASES = {"brainstorm", "plan", "red", "green", "review", "debug", "fix", "finish"}


@lru_cache(maxsize=1)
def _builtin() -> dict[str, Skill]:
    return {s.name: s for s in (_parse(p) for p in sorted(SKILL_DIR.glob("*.md")))}


def load_all(extra: Path | None = None) -> dict[str, Skill]:
    """The built-in skills, with any `*.md` skills in `extra` added (same name replaces)."""
    found = dict(_builtin())
    if extra is not None and extra.is_dir():
        for path in sorted(extra.glob("*.md")):
            skill = _parse(path)
            found[skill.name] = skill
    return found


def for_phase(phase: str, extra: Path | None = None) -> Skill | None:
    """The skill for a phase; a project skill in `extra` beats a built-in one."""
    if extra is not None and extra.is_dir():
        for path in sorted(extra.glob("*.md")):
            skill = _parse(path)
            if skill.phase == phase:
                return skill
    return next((s for s in _builtin().values() if s.phase == phase), None)


_PLACEHOLDER = re.compile(r"(?m)^\W*(TODO|TBD|FIXME)\b")


def lint(skill: Skill, max_tokens: int = 250) -> list[str]:
    """Problems that make a skill expensive or ineffective; an empty list means it is fine."""
    problems = []
    if not skill.name or " " in skill.name:
        problems.append("name must be one word (letters, digits, hyphens).")
    if skill.phase not in KNOWN_PHASES:
        problems.append(f"phase {skill.phase!r} is not one of: {', '.join(sorted(KNOWN_PHASES))}.")
    if not 20 <= len(skill.description) <= 200:
        problems.append("description should be 20 to 200 characters: say when to use the skill.")
    if not skill.body:
        problems.append("the skill has no body.")
    if skill.tokens > max_tokens:
        problems.append(
            f"{skill.tokens} tokens (est.) is over the {max_tokens} budget; it is loaded into every call of its phase."
        )
    if skill.description.startswith("Say when this skill applies") or skill.body.startswith(
        "Write short, concrete rules for this phase"
    ):
        problems.append("the scaffold text is still there: write the description and the rules.")
    if _PLACEHOLDER.search(skill.body):
        problems.append("the body contains a placeholder (TODO/TBD/FIXME).")
    return problems


def scaffold(name: str, phase: str) -> str:
    """The text of a new skill, ready to fill in."""
    return (
        f"---\nname: {name}\nphase: {phase}\n"
        "description: Say when this skill applies, in one sentence.\n---\n"
        "Write short, concrete rules for this phase. Every line costs tokens in every call.\n"
    )


def always_on_tokens() -> int:
    return sum(s.tokens for s in load_all().values())


def catalog() -> list[dict]:
    """Name, phase, description and token cost per skill (what an index needs, not the bodies)."""
    return [
        {"name": s.name, "phase": s.phase, "description": s.description, "tokens": s.tokens}
        for s in load_all().values()
    ]
