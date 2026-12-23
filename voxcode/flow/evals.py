"""Compare workflows on small scenarios, with your model, using hidden tests as the judge.

A scenario is a directory:
    scenario.json   {"task": "..."}
    repo/           the starting repository (its own tests pass)
    hidden/         test files added after the run; the change is resolved only if everything passes
    solution/       a reference solution (used by the test suite to prove the hidden tests are fair)

Nothing here ships results: run it yourself (`voxcode flow eval`) and read your own numbers.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from voxcode.config.settings import settings
from voxcode.crew.trace import Trace
from voxcode.execution.diff.diff_utils import normalize_diff
from voxcode.execution.testing.test_runner import run_tests

Runner = Callable[[str, Path], Trace]  # (task, repository copy) -> finished trace


@dataclass
class Scenario:
    name: str
    task: str
    root: Path

    @property
    def repo(self) -> Path:
        return self.root / "repo"

    @property
    def hidden(self) -> Path:
        return self.root / "hidden"

    @property
    def solution(self) -> Path:
        return self.root / "solution"


def load_scenarios(root: Path, only: set[str] | None = None) -> list[Scenario]:
    scenarios = []
    for meta in sorted(root.glob("*/scenario.json")):
        name = meta.parent.name
        if only and name not in only:
            continue
        scenarios.append(Scenario(name, json.loads(meta.read_text(encoding="utf-8"))["task"], meta.parent))
    return scenarios


def copy_tree(source: Path, target: Path) -> None:
    shutil.copytree(
        source, target, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache")
    )


def default_runners() -> dict[str, Runner]:
    from voxcode.api.routes.crew import start_run
    from voxcode.api.routes.flow import start_flow

    return {
        "flow": lambda task, repo: start_flow(task, repo, background=False),
        "crew": lambda task, repo: start_run(task, repo, "change", True, background=False),
    }


def evaluate(scenario: Scenario, mode: str, runner: Runner) -> dict:
    """Run one scenario in a fresh copy, apply the patch, add the hidden tests, run everything."""
    with tempfile.TemporaryDirectory(prefix="voxcode-eval-") as tmp:
        work = Path(tmp) / "repo"
        copy_tree(scenario.repo, work)
        started = time.time()
        error = ""
        try:
            trace = runner(scenario.task, work)
        except Exception as exc:  # a model that is unreachable counts as an unresolved run, loudly
            return {
                "scenario": scenario.name,
                "mode": mode,
                "status": "error",
                "error": str(exc),
                "resolved": False,
            }
        seconds = time.time() - started
        data = trace.to_dict()
        diff = (data.get("result") or {}).get("diff") or ""
        applied = False
        if diff:
            patch = normalize_diff(diff)
            done = subprocess.run(
                ["git", "apply", "--recount", "-"],
                cwd=work,
                input=patch if patch.endswith("\n") else patch + "\n",
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            applied, error = done.returncode == 0, done.stderr.strip()[:300]
        resolved = False
        if applied:
            copy_tree(scenario.hidden, work)
            report = run_tests(work, settings.TEST_TIMEOUT_SECONDS)
            resolved = bool(report and report.passed)
        phases = data.get("phases") or {}
        return {
            "scenario": scenario.name,
            "mode": mode,
            "status": data["status"],
            "resolved": resolved,
            "patch": bool(diff),
            "applied": applied,
            "error": error or (data.get("result") or {}).get("error", ""),
            "tokens": data["total_tokens"],
            "cost_usd": data.get("total_cost_usd", 0.0),
            "seconds": round(seconds, 1),
            "gates_failed": sum(p["gates_failed"] for p in phases.values()),
            "retries": sum(p["retries"] for p in phases.values()),
        }


def aggregate(rows: list[dict]) -> dict[str, dict]:
    modes: dict[str, dict] = {}
    for mode in dict.fromkeys(r["mode"] for r in rows):
        mine = [r for r in rows if r["mode"] == mode]
        n = len(mine)
        modes[mode] = {
            "runs": n,
            "resolved": sum(r["resolved"] for r in mine),
            "patched": sum(bool(r.get("patch")) for r in mine),
            "avg_tokens": round(sum(r.get("tokens", 0) for r in mine) / n),
            "avg_cost_usd": round(sum(r.get("cost_usd", 0.0) for r in mine) / n, 5),
            "avg_seconds": round(sum(r.get("seconds", 0.0) for r in mine) / n, 1),
        }
    return modes


def render(rows: list[dict]) -> str:
    out = [
        "| mode | runs | resolved | patched | avg tokens | avg cost | avg seconds |",
        "|---|---|---|---|---|---|---|",
    ]
    for mode, a in aggregate(rows).items():
        cost = f"${a['avg_cost_usd']:.4f}" if a["avg_cost_usd"] else "n/a"
        out.append(
            f"| {mode} | {a['runs']} | {a['resolved']}/{a['runs']} | {a['patched']}/{a['runs']} "
            f"| {a['avg_tokens']:,} | {cost} | {a['avg_seconds']} |"
        )
    out += ["", "| scenario | mode | result | tokens | gates failed | retries |", "|---|---|---|---|---|---|"]
    for r in rows:
        result = "resolved" if r["resolved"] else r["status"]
        out.append(
            f"| {r['scenario']} | {r['mode']} | {result} | {r.get('tokens', 0):,} "
            f"| {r.get('gates_failed', 0)} | {r.get('retries', 0)} |"
        )
    return "\n".join(out)


def run_all(
    scenarios: list[Scenario], runners: dict[str, Runner], modes: list[str], repeat: int = 1, on_row=None
) -> list[dict]:
    rows = []
    for scenario in scenarios:
        for _ in range(repeat):
            for mode in modes:
                row = evaluate(scenario, mode, runners[mode])
                rows.append(row)
                if on_row:
                    on_row(row)
    return rows


def cli(args) -> int:
    import sys

    root = Path(args.scenarios)
    scenarios = load_scenarios(root, {s for s in args.only.split(",") if s})
    if not scenarios:
        print(f"voxcode: no scenarios found in {root}", file=sys.stderr)
        return 2
    runners = default_runners()
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    unknown = [m for m in modes if m not in runners]
    if unknown:
        print(
            f"voxcode: unknown mode {', '.join(unknown)} (choose from {', '.join(runners)})", file=sys.stderr
        )
        return 2

    def show(row: dict) -> None:
        verdict = "resolved" if row["resolved"] else row["status"]
        print(
            f"{row['scenario']:<18} {row['mode']:<5} {verdict:<10} {row.get('tokens', 0):>8,} tokens",
            flush=True,
        )

    rows = run_all(scenarios, runners, modes, args.repeat, show)
    print("\n" + render(rows))
    print("\nSmall scenarios, one model, hidden tests as the judge: a sanity check, not a benchmark.")
    if args.out:
        Path(args.out).write_text(
            json.dumps({"rows": rows, "summary": aggregate(rows)}, indent=1), encoding="utf-8"
        )
    return 0
