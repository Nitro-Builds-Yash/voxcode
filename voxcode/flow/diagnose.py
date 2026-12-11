"""Explain a flow run: where it was blocked, which gates fired, where tokens went.

`bundle` is a scrubbed copy that is safe to share when reporting a problem: no code,
no diffs, no test output, no file contents, only the shape of the run.
"""

from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath


def _gate_failures(events: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for e in events:
        if e["agent"] == "gate" and not e["data"].get("passed"):
            entry = out.setdefault(e["data"]["gate"], {"count": 0, "reasons": Counter()})
            entry["count"] += 1
            entry["reasons"].update(e["data"].get("reasons") or [])
    return {k: {"count": v["count"], "reasons": dict(v["reasons"].most_common(3))} for k, v in out.items()}


def diagnose(data: dict) -> dict:
    """Plain-language findings about a flow trace dict."""
    findings: list[str] = []
    result = data.get("result") or {}
    phases = data.get("phases") or {}
    failures = _gate_failures(data.get("events") or [])
    blocked = result.get("blocked") or {}
    if blocked:
        where = blocked["phase"] + (f" ({blocked['task']})" if blocked.get("task") else "")
        findings.append(f"Stopped at {where}: {'; '.join(blocked.get('reasons') or [])[:200]}")
        if blocked["phase"] == "green":
            findings.append(
                "Three implementation attempts failed. Per the debugging rule, stop patching: the plan or the design may be wrong. Revise the task, or approve a different approach."
            )
        if blocked["phase"] == "setup":
            findings.append(
                "Flow needs a passing test suite before it starts; fix the existing tests or add a test command."
            )
    for gate, info in failures.items():
        top, count = next(iter(info["reasons"].items()), ("", 0))
        if count >= 2:
            findings.append(
                f"The {gate} gate rejected the same thing {count} times ({top[:100]}): the model is not using the feedback; try a stronger model or a smaller task."
            )
        elif info["count"]:
            findings.append(
                f"The {gate} gate blocked {info['count']} time(s); that is the workflow doing its job."
            )
    spent = {k: p["input_tokens"] + p["output_tokens"] for k, p in phases.items()}
    total = sum(spent.values())
    if total:
        name, tokens = max(spent.items(), key=lambda kv: kv[1])
        findings.append(
            f"Most tokens went to {name}: {tokens:,} of {total:,} ({round(100 * tokens / total)}%)."
        )
    retried = sum(p["input_tokens"] + p["output_tokens"] for p in phases.values() if p["retries"])
    if retried and total:
        findings.append(
            f"{round(100 * retried / total)}% of tokens were spent in phases that needed retries."
        )
    ctx = result.get("context") or {}
    if ctx.get("skill_tokens_if_always_on"):
        saved = ctx["skill_tokens_if_always_on"] - ctx["skill_tokens_loaded"]
        findings.append(
            f"Per-phase skills loaded about {ctx['skill_tokens_loaded']:,} skill tokens instead of {ctx['skill_tokens_if_always_on']:,} (about {saved:,} fewer, estimated)."
        )
    if not findings:
        findings.append("Nothing unusual: no gate fired and no retries were needed.")
    return {
        "run": data["id"],
        "status": data["status"],
        "findings": findings,
        "gate_failures": failures,
        "phases": {k: {**p, "tokens": p["input_tokens"] + p["output_tokens"]} for k, p in phases.items()},
    }


def bundle(data: dict) -> dict:
    """A scrubbed, shareable copy of the run: shape and numbers only (gate reasons can name file paths)."""
    keep = ("gate", "passed", "reasons", "task")
    events = []
    for e in data.get("events") or []:
        # Only workflow bookkeeping keeps its text; model output (specs, summaries, errors) is dropped.
        keep_text = e["agent"] == "gate" or e["kind"] in ("start", "phase")
        entry = {
            "t": e["t"],
            "agent": e["agent"],
            "kind": e["kind"],
            "text": e["text"][:120] if keep_text else "",
        }
        if e["agent"] == "gate":
            entry["data"] = {k: e["data"].get(k) for k in keep}
        events.append(entry)
    result = data.get("result") or {}
    return {
        "run": data["id"],
        "status": data["status"],
        "repository": PurePosixPath(data["repository_path"]).name,
        "total_tokens": data["total_tokens"],
        "phases": data.get("phases"),
        "blocked": result.get("blocked"),
        "context": result.get("context"),
        "events": events,
    }
