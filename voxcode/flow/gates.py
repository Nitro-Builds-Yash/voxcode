"""Gates: deterministic checks between phases. Nothing here calls a model."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from voxcode.execution.diff.diff_utils import UnsafeDiffError, touched_paths

_PLACEHOLDER = re.compile(
    r"\b(TODO|TBD|FIXME|XXX)\b|\betc\.?(?=\W|$)|\band so on\b|\bsimilar to\b|\bas needed\b"
    r"|\bappropriate(?:ly)?\b|\bhandle (?:all )?edge cases\b|\badd error handling\b",
    re.I,
)
_TEST_PATH = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs)/|(^|/)test_[^/]+\.py$|_test\.(py|go)$|\.(test|spec)\.[cm]?[jt]sx?$"
)
_BAD_RED = re.compile(r"\b(SyntaxError|IndentationError|TabError)\b")
SEVERITIES = ("critical", "important", "minor")


@dataclass
class GateResult:
    gate: str
    passed: bool
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"gate": self.gate, "passed": self.passed, "reasons": self.reasons}


def is_test_path(path: str) -> bool:
    return bool(_TEST_PATH.search(path))


_TEXT_KEYS = ("question", "text", "name", "title", "description", "summary", "criterion")


def _text(item) -> str:
    """One entry as clean text: models send strings, but also dicts, numbers and nulls."""
    if item is None or isinstance(item, bool):
        return ""
    if isinstance(item, dict):
        return next((_text(item[k]) for k in _TEXT_KEYS if _text(item.get(k))), "")
    return str(item).strip()


def _clean_list(value, commas: bool = False) -> list[str]:
    """A list of non-empty strings; a lone string becomes its lines (and, for paths, comma parts)."""
    if isinstance(value, str):
        parts = re.split(r"[\n,]" if commas else r"\n", value)
        value = [re.sub(r"^\s*(?:[-*\u2022]|\d+[.)])\s+", "", part) for part in parts]
    if not isinstance(value, list):
        return []
    return [t for t in (_text(v) for v in value) if t]


def _truthy(value) -> bool:
    return value is True or str(value).strip().lower() in {"true", "yes", "1"}


def _safe_path(path: str) -> bool:
    pure = PurePosixPath(path)
    return bool(path) and not pure.is_absolute() and ".." not in pure.parts


# ---------------------------------------------------------------- spec


def _approaches(value) -> list[dict]:
    if isinstance(value, dict):  # {"Name": "summary", ...}
        value = [{"name": k, "summary": v} for k, v in value.items()]
    items = []
    for item in value if isinstance(value, list) else []:
        if isinstance(item, dict):
            name, summary = (
                _text(item.get("name") or item.get("title")),
                _text(item.get("summary") or item.get("description")),
            )
            tradeoffs = _text(item.get("tradeoffs") or item.get("trade_offs") or item.get("cons"))
            recommended = _truthy(item.get("recommended"))
        else:  # a bare string is both the name and the summary
            summary = _text(item)
            name = re.split(r"[:\u2014\u2013-]\s", summary, maxsplit=1)[0][:60].strip()
            tradeoffs, recommended = "", False
        if name or summary:
            items.append(
                {
                    "name": name or summary[:60],
                    "summary": summary,
                    "tradeoffs": tradeoffs,
                    "recommended": recommended,
                }
            )
    return items


def normalize_spec(raw: dict | None, task: str) -> dict:
    raw = raw or {}
    approaches = _approaches(raw.get("approaches"))
    chosen = next(
        (a["name"] for a in approaches if a["recommended"]), approaches[0]["name"] if approaches else ""
    )
    return {
        "goal": str(raw.get("goal") or "").strip(),
        "non_goals": _clean_list(raw.get("non_goals")),
        "approaches": approaches,
        "why_one": str(raw.get("why_one") or "").strip(),
        "chosen": chosen,
        "acceptance": _clean_list(raw.get("acceptance")),
        "open_questions": _clean_list(raw.get("open_questions"))[:3],
        "task": task,
    }


def check_spec(spec: dict) -> GateResult:
    reasons = []
    if len(spec["goal"]) < 8:
        reasons.append("The spec has no clear goal.")
    if not spec["acceptance"]:
        reasons.append("The spec has no acceptance criteria, so nothing can be tested.")
    if len(spec["acceptance"]) > 8:
        reasons.append("Too many acceptance criteria (max 8): split the work.")
    for item in spec["acceptance"]:
        if len(item) < 8 or _PLACEHOLDER.search(item):
            reasons.append(f"Acceptance criterion is vague or a placeholder: {item!r}")
    approaches = spec.get("approaches") or []
    if not approaches:
        reasons.append(
            "Offer 2 or 3 approaches with trade-offs (or one, with why_one saying why the others do not fit)."
        )
    elif len(approaches) > 4:
        reasons.append("Too many approaches (max 4): pick the real candidates.")
    elif len(approaches) == 1 and len(spec.get("why_one") or "") < 15:
        reasons.append("Only one approach: say in why_one why the alternatives do not fit.")
    for a in approaches:
        if not a["name"] or len(a["summary"]) < 10:
            reasons.append("Every approach needs a name and a summary.")
            break
    return GateResult("spec", not reasons, reasons)


# ---------------------------------------------------------------- plan


def normalize_plan(raw: dict | None) -> dict:
    tasks = []
    for index, item in enumerate((raw or {}).get("tasks") or [], start=1):
        if not isinstance(item, dict):
            continue
        test = item.get("test")
        if isinstance(test, str):
            test = {"file": test, "asserts": ""}
        test = test if isinstance(test, dict) else {}
        tasks.append(
            {
                "id": str(item.get("id") or f"t{index}").strip(),
                "title": str(item.get("title") or "").strip(),
                "files": _clean_list(item.get("files"), commas=True),
                "test": {
                    "file": str(test.get("file") or "").strip(),
                    "asserts": str(test.get("asserts") or test.get("description") or "").strip(),
                },
                "description": str(item.get("description") or "").strip(),
                "depends_on": _clean_list(item.get("depends_on"), commas=True),
            }
        )
    return {"tasks": tasks}


def check_plan(plan: dict, max_tasks: int = 12, max_files: int = 5) -> GateResult:
    reasons: list[str] = []
    tasks = plan["tasks"]
    if not tasks:
        return GateResult("plan", False, ["The plan has no tasks."])
    if len(tasks) > max_tasks:
        reasons.append(f"The plan has {len(tasks)} tasks (max {max_tasks}): combine or cut scope.")
    ids = [t["id"] for t in tasks]
    for dup in sorted({i for i in ids if ids.count(i) > 1}):
        reasons.append(f"Task id {dup!r} is used twice.")
    for t in tasks:
        who = f"Task {t['id']}"
        if not t["title"]:
            reasons.append(f"{who} has no title.")
        if len(t["description"]) < 15:
            reasons.append(f"{who} needs a concrete description (names, signatures, behaviour).")
        if not t["files"]:
            reasons.append(f"{who} lists no files it may touch.")
        if len(t["files"]) > max_files:
            reasons.append(f"{who} touches {len(t['files'])} files (max {max_files}): split it.")
        for path in t["files"] + [t["test"]["file"]]:
            if path and not _safe_path(path):
                reasons.append(f"{who} has an unsafe path: {path!r}")
        if not t["test"]["file"]:
            reasons.append(f"{who} has no test file.")
        elif not is_test_path(t["test"]["file"]):
            reasons.append(f"{who}: {t['test']['file']!r} does not look like a test file.")
        if not t["test"]["asserts"]:
            reasons.append(f"{who} does not say what its test asserts.")
        for text in (t["title"], t["description"], t["test"]["asserts"]):
            hit = _PLACEHOLDER.search(text)
            if hit:
                reasons.append(f"{who} contains a placeholder ({hit.group(0)!r}); be specific.")
                break
        for dep in t["depends_on"]:
            if dep not in ids:
                reasons.append(f"{who} depends on unknown task {dep!r}.")
    if not reasons and order_tasks(tasks) is None:
        reasons.append("The task dependencies contain a cycle.")
    return GateResult("plan", not reasons, reasons)


def order_tasks(tasks: list[dict]) -> list[dict] | None:
    """Dependency order, keeping the written order otherwise; None if there is a cycle."""
    done: set[str] = set()
    ordered: list[dict] = []
    pending = list(tasks)
    while pending:
        ready = [t for t in pending if all(d in done for d in t["depends_on"])]
        if not ready:
            return None
        nxt = ready[0]
        ordered.append(nxt)
        done.add(nxt["id"])
        pending.remove(nxt)
    return ordered


# ---------------------------------------------------------------- patches and tests


def check_scope(
    diff: str, allowed: set[str], *, tests_only: bool = False, no_tests: bool = False
) -> GateResult:
    """A patch may only touch the files its task allows (and tests only / no tests, per phase)."""
    gate = "scope"
    if not diff.strip():
        return GateResult(gate, False, ["The patch is empty."])
    try:
        touched = touched_paths(diff)
    except UnsafeDiffError as exc:
        return GateResult(gate, False, [str(exc)])
    reasons = []
    for path in touched:
        if no_tests and is_test_path(path):
            reasons.append(f"{path} is a test file; do not edit tests while implementing.")
        elif tests_only and not is_test_path(path):
            reasons.append(f"{path} is not a test file; write only the test in this step.")
        elif path not in allowed:
            reasons.append(f"{path} is not one of this task's files ({', '.join(sorted(allowed))}).")
    return GateResult(gate, not reasons, reasons)


def check_red(report, test_files: list[str]) -> GateResult:
    """The new test must FAIL before the implementation exists, and fail because of the test."""
    gate = "red"
    if report is None:
        return GateResult(gate, False, ["No test command was found, so TDD cannot be verified."])
    if report.timed_out:
        return GateResult(gate, False, ["The test run timed out."])
    if report.passed:
        return GateResult(
            gate,
            False,
            ["The new test passes before any implementation: it proves nothing. Make it fail first."],
        )
    if _BAD_RED.search(report.output):
        return GateResult(gate, False, ["The test fails with a syntax error, not a missing behaviour."])
    mentioned = any(f in report.output or PurePosixPath(f).name in report.output for f in test_files)
    if not mentioned:
        return GateResult(
            gate,
            False,
            ["Tests fail, but not in the new test file; fix the setup so the new test is the one failing."],
        )
    return GateResult(gate, True, [])


def check_green(report) -> GateResult:
    gate = "green"
    if report is None:
        return GateResult(gate, False, ["No test command was found."])
    if report.timed_out:
        return GateResult(gate, False, ["The test run timed out."])
    return GateResult(gate, report.passed, [] if report.passed else ["The tests still fail."])


def _verdict(value) -> bool:
    """A yes/no from a model: real booleans, and the strings it often sends instead. Missing means yes."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() not in {"false", "no", "0", "fail", "failed", "reject", "rejected"}
    return bool(value)


_SEVERITY_ALIASES = {"blocker": "critical", "blocking": "critical", "major": "important", "nit": "minor"}


def normalize_review(raw: dict | None) -> dict:
    raw = raw or {}
    items = raw.get("issues")
    items = items if isinstance(items, list) else _clean_list(items)
    issues = []
    for item in items:
        if isinstance(item, dict):
            severity = str(item.get("severity") or "important").strip().lower()
            text = _text(
                item.get("text") or item.get("issue") or item.get("description") or item.get("message")
            )
        else:
            severity, text = "important", _text(item)
        severity = _SEVERITY_ALIASES.get(severity, severity)
        if text:
            issues.append({"severity": severity if severity in SEVERITIES else "important", "text": text})
    return {
        "spec_ok": _verdict(raw.get("spec_ok")),
        "quality_ok": _verdict(raw.get("quality_ok")),
        "issues": issues,
    }


def check_review(review: dict, require_quality: bool = False) -> GateResult:
    """Critical issues, or a failed verdict, block progress; the rest is reported.

    With require_quality both verdicts (spec compliance and code quality) must be good.
    """
    reasons = [i["text"] for i in review["issues"] if i["severity"] == "critical"]
    if require_quality and not review.get("quality_ok", True) and not reasons:
        reasons.append("The patch does not meet the code quality bar.")
    if not review["spec_ok"]:
        reasons.insert(0, "The patch does not match the task or acceptance criteria.")
    return GateResult("review", not reasons, reasons)
