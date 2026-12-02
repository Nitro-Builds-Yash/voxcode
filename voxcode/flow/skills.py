"""Skills: short markdown playbooks, loaded one phase at a time.

Loading only the current phase's skill keeps the context small; `always_on_tokens`
is what it would cost to put every skill in every call instead.
"""

from __future__ import annotations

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


@lru_cache(maxsize=1)
def load_all() -> dict[str, Skill]:
    skills = [_parse(p) for p in sorted(SKILL_DIR.glob("*.md"))]
    return {s.name: s for s in skills}


def for_phase(phase: str) -> Skill | None:
    return next((s for s in load_all().values() if s.phase == phase), None)


def always_on_tokens() -> int:
    return sum(s.tokens for s in load_all().values())


def catalog() -> list[dict]:
    """Name, phase, description and token cost per skill (what an index needs, not the bodies)."""
    return [
        {"name": s.name, "phase": s.phase, "description": s.description, "tokens": s.tokens}
        for s in load_all().values()
    ]
