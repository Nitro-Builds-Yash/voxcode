"""The Flow engine: brainstorm -> plan -> per task (red, green, review) -> final review -> finish.

Judgement (writing the spec, plan, tests and code) is the model's. Everything that
decides whether to move on is code: the gates in `gates.py`, run against real test results.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from voxcode.agent.agent_request import AgentRequest
from voxcode.agent.edit_agent import EditAgent
from voxcode.config.settings import settings
from voxcode.core.json_extract import first_json_with
from voxcode.crew.metered import AgentRegistry, MeteredProvider
from voxcode.crew.trace import Trace
from voxcode.flow import docs, gates, skills
from voxcode.flow.workspace import GitWorktree, Workspace, WorktreeError
from voxcode.generation.prompts.prompt_result import PromptResult

logger = logging.getLogger(__name__)

_SKIP_DIRS = {"node_modules", ".git", ".venv", "venv", "target", "__pycache__", ".worktrees"}

# Calls an editing agent: (agent name, query, guidance text, repo path, files to show in full)
# -> (unified diff, summary)
Editor = Callable[[str, str, str, Path, list[str]], tuple[str, str]]

SPEC_ROLE = """You are the BRAINSTORMER. Using the task and the research notes, write the design.
Reply with JSON only:
{"goal": "<one sentence>", "non_goals": ["..."],
 "approaches": [{"name": "...", "summary": "...", "tradeoffs": "...", "recommended": true|false}],
 "why_one": "<only if there is a single approach: why the others do not fit>",
 "acceptance": ["<observable behaviour>", ...], "open_questions": ["..."]}"""

PLAN_ROLE = """You are the PLANNER. Turn the approved spec into tasks. Reply with JSON only:
{"tasks": [{"id": "t1", "title": "...", "files": ["<repo path the task may touch>"],
  "test": {"file": "<test file path>", "asserts": "<what the test checks>"},
  "description": "<concrete: names, signatures, behaviour>", "depends_on": []}]}"""

REVIEW_ROLE = """You are the REVIEWER. Reply with JSON only:
{"spec_ok": true|false, "quality_ok": true|false,
 "issues": [{"severity": "critical|important|minor", "text": "<file and problem>"}]}"""

DEBUG_ROLE = "You are the DEBUGGER. Reply with a diagnosis of at most 5 lines."
FINISH_ROLE = "You are the CLOSER. Write the summary."


class FlowBlocked(Exception):
    """A gate could not be satisfied: the flow stops here instead of continuing."""

    def __init__(self, phase: str, reasons: list[str], task: str = "", escalation: str = ""):
        super().__init__(f"{phase}{' (' + task + ')' if task else ''}: " + "; ".join(reasons))
        self.phase, self.reasons, self.task, self.escalation = phase, reasons, task, escalation
        self.progress: list[dict] | None = None  # tasks finished before the block, set by build()


def _prompt(system: str, user: str) -> PromptResult:
    return PromptResult(system_prompt=system, user_prompt=user, full_prompt=user, prompt_size=len(user))


def _bullets(items: list[str]) -> str:
    return "\n".join(f"- {i}" for i in items)


class Flow:
    def __init__(
        self,
        registry,
        memory,
        runtimes,
        trace: Trace,
        repo: Path,
        repository_key: str,
        editor: Editor | None = None,
        isolation: str = "copy",
        review: str | None = None,
    ):
        self.registry, self.memory, self.runtimes = registry, memory, runtimes
        self.trace, self.repo, self.key = trace, repo, repository_key
        self._base = registry.get_provider()
        self.editor: Editor = editor or self._agent_editor
        self.review = review or settings.FLOW_REVIEW  # "lean" or "thorough"
        self.isolation = isolation  # "copy" = scratch copy; "worktree" = a git branch you can merge
        self.skills_dir = repo / ".voxcode" / "flow-skills"  # project skills replace built-in ones
        self.ws: Workspace | None = None
        self._plan_files: list[list[str]] = []
        self.calls = 0  # model and editor calls, for the always-on comparison
        self.loaded_tokens = 0
        self.notes = ""
        self._tests: list[str] | None = None

    # ------------------------------------------------------------ plumbing
    def _provider(self, agent: str) -> MeteredProvider:
        return MeteredProvider(self._base, self.trace, agent)

    def _guard(self) -> None:
        if self.trace.total_tokens > settings.FLOW_MAX_TOKENS:
            raise FlowBlocked("budget", [f"Token budget of {settings.FLOW_MAX_TOKENS:,} reached."])

    def _phase(self, name: str) -> None:
        self.trace.set_phase(name)
        self.trace.emit("flow", "phase", name)

    def _skill_text(self, phase: str) -> str:
        skill = skills.for_phase(phase, self.skills_dir)
        if not skill:
            return ""
        self.trace.add_skill_tokens(skill.tokens)
        self.loaded_tokens += skill.tokens
        return skill.body

    def _ask(self, agent: str, phase: str, role: str, user: str) -> str:
        self._guard()
        self.calls += 1
        system = role
        body = self._skill_text(phase)
        if body:
            system += "\n\n" + body
        return self._provider(agent).generate(_prompt(system, user)).response.strip()

    def _agent_editor(
        self, agent: str, query: str, guidance: str, repo: Path, focus: list[str]
    ) -> tuple[str, str]:
        registry: Any = AgentRegistry(self.registry, self._provider(agent))
        edit = EditAgent(registry, self.memory, self.runtimes).run(
            AgentRequest(session_id=f"flow-{self.trace.id}-{agent}", repository_key=self.key, query=query),
            repo,
            run_tests=False,
            plan=guidance,
            use_reviewer=False,  # Flow's gates decide; a second model review per attempt only costs tokens
            focus_files=focus,
        )
        return edit.diff or "", edit.summary or ""

    def _edit(
        self, agent: str, phase: str, query: str, task_text: str, task: dict | None = None
    ) -> tuple[str, str]:
        self._guard()
        self.calls += 1
        guidance = (self._skill_text(phase) + "\n\n" + task_text).strip()
        assert self.ws is not None
        # Retrieval and the model's view are driven by the task, not by the generic instruction.
        if task:
            query = f"{task['title']}. {task['description']}\n{query}"
            focus = [*task["files"], task["test"]["file"]]
            if phase == "red":  # follow the project's test conventions
                focus += self._existing_tests()[:2]
        else:
            query = f"{self.trace.task}\n{query}"
            focus = [f for files in self._plan_files for f in files]
        return self.editor(agent, query, guidance, self.ws.path, list(dict.fromkeys(focus)))

    def _gate(self, result: gates.GateResult, task: str = "") -> gates.GateResult:
        self.trace.record_gate(result.passed)
        label = result.gate + (f" ({task})" if task else "")
        self.trace.emit(
            "gate",
            "result",
            f"{label}: {'passed' if result.passed else 'blocked'}",
            gate=result.gate,
            passed=result.passed,
            reasons=result.reasons,
            task=task,
        )
        return result

    # ------------------------------------------------------------ human decisions
    def _approve(self, stage: str, payload: dict) -> dict | None:
        self.trace.emit("you", "start", f"Waiting for you to approve the {stage}", stage=stage)
        decision = self.trace.await_decision({"stage": stage, **payload}, settings.CREW_APPROVAL_TIMEOUT)
        if decision is None or not decision.get("approved"):
            note = str((decision or {}).get("note") or "").strip()
            reason = f"{stage.capitalize()} rejected" if decision else f"No decision on the {stage} in time"
            self.trace.emit("you", "result" if decision else "error", reason + (f": {note}" if note else ""))
            self.trace.finish("cancelled", error=reason, **{stage: payload})
            return None
        self.trace.emit("you", "result", f"Approved the {stage}")
        return decision

    # ------------------------------------------------------------ brainstorm
    def _research(self) -> str:
        from voxcode.crew.crew import Crew

        crew = Crew(self.registry, self.memory, self.runtimes, self.trace, self.repo, self.key, True)
        plan = crew.plan()
        return crew._notes(crew.research(plan["research"]))

    def brainstorm(self) -> dict:
        self._phase("brainstorm")
        self.notes = self._research()
        user = f"TASK:\n{self.trace.task}\n\nRESEARCH NOTES:\n{self.notes[:6000]}"
        for attempt in range(settings.FLOW_REPAIRS + 1):
            self.trace.emit(
                "brainstormer", "start", "Writing the spec" if attempt == 0 else "Revising the spec"
            )
            reply = self._ask("brainstormer", "brainstorm", SPEC_ROLE, user)
            spec = gates.normalize_spec(
                first_json_with(reply, "acceptance") or first_json_with(reply, "goal"), self.trace.task
            )
            result = self._gate(gates.check_spec(spec))
            if result.passed:
                self.trace.emit("brainstormer", "result", spec["goal"], spec=spec)
                return spec
            user += "\n\nYour spec was rejected:\n" + _bullets(result.reasons)
            self.trace.record_retry()
        raise FlowBlocked("brainstorm", result.reasons)

    # ------------------------------------------------------------ plan
    def _existing_tests(self) -> list[str]:
        """Up to 25 test files, so the planner and tester can copy the project's conventions."""
        if self._tests is None:
            found: list[str] = []
            for root, dirs, files in os.walk(self.repo):
                dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS)
                for name in sorted(files):
                    rel = (Path(root) / name).relative_to(self.repo).as_posix()
                    if gates.is_test_path(rel):
                        found.append(rel)
                if len(found) >= 25:
                    break
            self._tests = found[:25]
        return self._tests

    @staticmethod
    def _approach_text(spec: dict) -> str:
        chosen = next((a for a in spec.get("approaches", []) if a["name"] == spec.get("chosen")), None)
        text = f"Chosen approach: {chosen['name']}: {chosen['summary']}\n" if chosen else ""
        for item in spec.get("answers") or []:
            text += f"Decision: {item['question']} {item['answer']}\n"
        if spec.get("assumptions"):
            text += "Assumptions (not confirmed): " + "; ".join(spec["assumptions"]) + "\n"
        return text

    def _resolve_questions(self, spec: dict) -> bool:
        """Ask open questions one at a time when a human approves; otherwise record them as assumptions."""
        questions, spec["open_questions"] = spec["open_questions"], []
        if not self.trace.approve_plan:
            spec["assumptions"] = questions
            return True
        spec["answers"] = []
        for question in questions:
            decision = self._approve("question", {"question": question, "spec": spec})
            if decision is None:
                return False
            answer = str(decision.get("note") or "").strip()
            if answer:
                spec["answers"].append({"question": question, "answer": answer})
            else:  # no answer: the default stands and is recorded as an assumption
                spec.setdefault("assumptions", []).append(question)
        return True

    def write_plan(self, spec: dict) -> dict:
        self._phase("plan")
        tests = self._existing_tests()
        user = (
            f"SPEC:\nGoal: {spec['goal']}\nNot in scope:\n{_bullets(spec['non_goals']) or '- (none)'}\n"
            f"Acceptance criteria:\n{_bullets(spec['acceptance'])}\n"
            + self._approach_text(spec)
            + (
                f"Clarifications from the user: {spec['clarifications']}\n"
                if spec.get("clarifications")
                else ""
            )
            + f"\nEXISTING TEST FILES (follow their conventions):\n{_bullets(tests) or '- (none found)'}"
            f"\n\nRESEARCH NOTES:\n{self.notes[:6000]}"
        )
        for attempt in range(settings.FLOW_REPAIRS + 1):
            self.trace.emit("planner", "start", "Writing the plan" if attempt == 0 else "Revising the plan")
            reply = self._ask("planner", "plan", PLAN_ROLE, user)
            plan = gates.normalize_plan(first_json_with(reply, "tasks"))
            result = self._gate(
                gates.check_plan(plan, settings.FLOW_MAX_TASKS, settings.FLOW_MAX_FILES_PER_TASK)
            )
            if result.passed:
                plan["tasks"] = gates.order_tasks(plan["tasks"]) or plan["tasks"]
                self.trace.emit("planner", "result", f"{len(plan['tasks'])} tasks", plan=plan)
                return plan
            user += "\n\nYour plan was rejected:\n" + _bullets(result.reasons)
            self.trace.record_retry()
        raise FlowBlocked("plan", result.reasons)

    # ------------------------------------------------------------ build
    def _context(self, spec: dict, task: dict) -> str:
        return (
            f"OVERALL GOAL: {spec['goal']}\nACCEPTANCE CRITERIA:\n{_bullets(spec['acceptance'])}\n\n"
            f"THIS TASK ({task['id']}): {task['title']}\n{task['description']}\n"
            f"Files you may touch: {', '.join(task['files'])}\n"
            f"Test file: {task['test']['file']} (asserts: {task['test']['asserts']})"
        )

    def _apply(self, diff: str) -> str | None:
        assert self.ws is not None
        ok, error = self.ws.apply(diff)
        return None if ok else f"The patch does not apply: {error[:300]}"

    def _check_patch(self, diff: str, check: gates.GateResult) -> tuple[gates.GateResult, bool]:
        """Apply a patch that passed its scope check. Returns (result, applied)."""
        if not check.passed:
            return check, False
        error = self._apply(diff)
        if error:
            return gates.GateResult("scope", False, [error]), False
        return check, True

    def _red(self, spec: dict, task: dict) -> None:
        """Write the test and prove it fails before the implementation exists."""
        assert self.ws is not None
        self._phase("red")
        allowed = {task["test"]["file"]}
        feedback = ""
        reasons: list[str] = []
        for attempt in range(settings.FLOW_TASK_RETRIES + 1):
            self.trace.emit(
                "tester",
                "start",
                f"Writing the failing test for {task['id']}" + (f" (try {attempt + 1})" if attempt else ""),
            )
            diff, summary = self._edit(
                "tester",
                "red",
                f"Write only the test for this task.{feedback}",
                self._context(spec, task),
                task,
            )
            result, applied = self._check_patch(diff, gates.check_scope(diff, allowed, tests_only=True))
            if applied:
                report = self.ws.run_tests(settings.TEST_TIMEOUT_SECONDS)
                result = gates.check_red(report, sorted(allowed))
                self.trace.emit(
                    "tester",
                    "result",
                    summary or "Test written",
                    files=sorted(allowed),
                    output=(report.output[-600:] if report else ""),
                )
            self._gate(result, task["id"])
            if result.passed:
                return
            reasons = result.reasons
            self.ws.rollback()
            self.trace.record_retry()
            feedback = "\n\nThe previous test was rejected:\n" + _bullets(reasons)
        raise FlowBlocked("red", reasons, task["id"])

    def _green(self, spec: dict, task: dict) -> str:
        """Implement until the tests pass; after two failures, diagnose before trying again."""
        assert self.ws is not None
        self._phase("green")
        allowed = set(task["files"])
        feedback, reasons = "", []
        for attempt in range(settings.FLOW_TASK_RETRIES + 1):
            self.trace.emit(
                "coder", "start", f"Implementing {task['id']}" + (f" (try {attempt + 1})" if attempt else "")
            )
            diff, summary = self._edit(
                "coder",
                "green",
                f"Implement this task so its test passes.{feedback}",
                self._context(spec, task),
                task,
            )
            result, applied = self._check_patch(diff, gates.check_scope(diff, allowed, no_tests=True))
            output = ""
            if applied:
                report = self.ws.run_tests(settings.TEST_TIMEOUT_SECONDS)
                result = gates.check_green(report)
                output = report.output[-1500:] if report else ""
                self.trace.emit(
                    "coder",
                    "result",
                    summary or "Patch ready",
                    files=sorted(allowed),
                    diff=diff[:3000],
                    output=output[-600:],
                )
            self._gate(result, task["id"])
            if result.passed:
                return summary
            reasons = result.reasons
            self.ws.rollback()
            self.trace.record_retry()
            feedback = "\n\nThe previous attempt was rejected:\n" + _bullets(reasons)
            if output:
                feedback += "\n\nFailing test output:\n" + output
            if attempt >= 1 and output:
                self._phase("debug")
                self.trace.emit("debugger", "start", f"Diagnosing {task['id']}")
                diagnosis = self._ask(
                    "debugger",
                    "debug",
                    DEBUG_ROLE,
                    f"TASK:\n{self._context(spec, task)}\n\nFAILURE:\n{output}",
                )
                self.trace.emit("debugger", "result", diagnosis[:600])
                feedback += "\n\nDiagnosis:\n" + diagnosis
                self._phase("green")
        raise FlowBlocked(
            "green",
            reasons,
            task["id"],
            escalation=(
                f"{settings.FLOW_TASK_RETRIES + 1} attempts failed, so the plan or the design may be wrong. "
                "Reconsider the approach or split the task before trying again."
            ),
        )

    def _review(self, spec: dict, task: dict | None, diff: str, test_note: str, pushback: str = "") -> dict:
        scope = f"TASK ({task['id']}): {task['title']}\n{task['description']}" if task else "THE WHOLE CHANGE"
        if pushback:
            scope += f"\n\nTHE IMPLEMENTER DISAGREES WITH YOUR LAST ISSUES: {pushback}\nWeigh it; drop issues that are wrong."
        prompt = (
            f"GOAL: {spec['goal']}\nACCEPTANCE:\n{_bullets(spec['acceptance'])}\n\n{scope}\n\n"
            f"PATCH:\n{diff[:12000]}\n\nTESTS: {test_note}"
        )
        reply = self._ask("reviewer", "review", REVIEW_ROLE, prompt)
        parsed = first_json_with(reply, "issues") or first_json_with(reply, "spec_ok")
        if parsed is None:  # ask once more, in strict terms, rather than treat noise as approval
            reply = self._ask(
                "reviewer", "review", REVIEW_ROLE, "Reply with the JSON object only.\n\n" + prompt
            )
            parsed = first_json_with(reply, "issues") or first_json_with(reply, "spec_ok")
        if parsed is None:
            raise FlowBlocked(
                "review",
                [
                    "The reviewer did not return a readable verdict, so the change cannot be approved. Try a stronger model."
                ],
                task["id"] if task else "",
            )
        return gates.normalize_review(parsed)

    def _fix(self, spec: dict, task: dict | None, reasons: list[str]) -> str:
        """Address a blocking review. Returns the implementer's pushback when it disagreed and changed nothing."""
        assert self.ws is not None
        self._phase("fix")
        self.trace.record_retry()
        who = task["id"] if task else "final"
        self.trace.emit("coder", "start", f"Weighing the reviewer's issues on {who}")
        allowed = set(task["files"]) if task else {f for files in self._plan_files for f in files}
        context = self._context(spec, task) if task else f"OVERALL GOAL: {spec['goal']}"
        diff, summary = self._edit(
            "coder",
            "fix",
            "Address these review issues without editing tests:\n" + _bullets(reasons),
            context,
            task,
        )
        if not diff.strip():
            self.trace.emit("coder", "result", summary or "Disagreed with the issues", pushback=True)
            return summary or "The issues do not apply."
        outcome, applied = self._check_patch(diff, gates.check_scope(diff, allowed, no_tests=True))
        if applied:
            outcome = gates.check_green(self.ws.run_tests(settings.TEST_TIMEOUT_SECONDS))
        self._gate(outcome, f"{who}-fix")
        if not outcome.passed:
            self.ws.rollback()
            raise FlowBlocked("review", reasons + outcome.reasons, who)
        self.trace.emit("coder", "result", summary or "Fixed", diff=diff[:3000])
        return ""

    def _task_review(self, spec: dict, task: dict, since: str) -> list[dict]:
        """Review a task, then a capped fix loop. Lean: spec only per task. Thorough: spec and quality."""
        assert self.ws is not None
        thorough = self.review == "thorough"
        pushback = ""
        for round_no in range(settings.FLOW_REVIEW_FIXES + 1):
            self._phase("review")
            self.trace.emit(
                "reviewer",
                "start",
                f"Checking {task['id']} against the spec" + (" and for quality" if thorough else ""),
            )
            review = self._review(spec, task, self.ws.task_diff(since), "passing (verified)", pushback)
            result = self._gate(gates.check_review(review, require_quality=thorough), task["id"])
            self.trace.emit(
                "reviewer",
                "result",
                "Approved" if result.passed else "Blocked",
                issues=[i["text"] for i in review["issues"]],
            )
            if result.passed:
                return review["issues"]
            if round_no == settings.FLOW_REVIEW_FIXES:
                raise FlowBlocked("review", result.reasons, task["id"])
            pushback = self._fix(spec, task, result.reasons)
        raise FlowBlocked("review", ["unreachable"], task["id"])

    def build(self, spec: dict, plan: dict) -> list[dict]:
        assert self.ws is not None
        progress: list[dict] = []
        for task in plan["tasks"]:
            entry = {"id": task["id"], "title": task["title"], "status": "running", "files": task["files"]}
            progress.append(entry)
            try:
                start = self.ws.head()
                self._red(spec, task)
                # Keep the verified failing test: a failed implementation attempt rolls back to here.
                self.ws.commit(f"{task['id']}: failing test")
                self._green(spec, task)
                entry["notes"] = self._task_review(spec, task, start)
            except FlowBlocked as blocked:
                entry["status"] = "blocked"
                blocked.progress = progress
                raise
            self.ws.commit(f"{task['id']}: {task['title']}")
            entry["status"] = "done"
            self.trace.emit("flow", "task", f"{task['id']} done: {task['title']}", task=task["id"])
        return progress

    # ------------------------------------------------------------ finish
    def _final_review(self, spec: dict, plan: dict) -> dict:
        """Stage two of review, once, on the whole change; one fix round if it finds critical issues."""
        assert self.ws is not None
        self._plan_files = [t["files"] for t in plan["tasks"]]
        for round_no in (1, 2):
            self._phase("review")
            self.trace.emit("reviewer", "start", "Reviewing the whole change for quality")
            review = self._review(spec, None, self.ws.diff(), "passing (verified)")
            result = self._gate(gates.check_review(review, require_quality=True), "final")
            self.trace.emit(
                "reviewer",
                "result",
                "Approved" if result.passed else "Changes requested",
                issues=[i["text"] for i in review["issues"]],
            )
            if result.passed:
                return review
            if round_no == 2:
                raise FlowBlocked("review", result.reasons)
            self._fix(spec, None, result.reasons)
            self.ws.commit("final fixes")
        raise FlowBlocked("review", ["unreachable"])

    def finish(self, spec: dict, plan: dict, progress: list[dict], review: dict) -> dict:
        assert self.ws is not None
        self._phase("finish")
        doc_files: list[str] = []
        if settings.FLOW_WRITE_DOCS:
            doc_files = docs.write_docs(self.ws.path, spec, plan)
            self.ws.commit("docs: design and plan")
        report = self.ws.run_tests(settings.TEST_TIMEOUT_SECONDS)
        result = self._gate(gates.check_green(report), "final")
        if not result.passed:
            raise FlowBlocked("finish", result.reasons)
        diff = self.ws.diff()
        files = sorted({p for t in plan["tasks"] for p in t["files"] + [t["test"]["file"]]} | set(doc_files))
        summary = self._ask(
            "closer",
            "finish",
            FINISH_ROLE,
            f"GOAL: {spec['goal']}\nTASKS:\n{_bullets([t['title'] for t in plan['tasks']])}\n"
            f"FILES: {', '.join(files)}\nREVIEW NOTES:\n{_bullets([i['text'] for i in review['issues']]) or '- none'}",
        )
        worktree = (
            {
                "branch": self.ws.branch,
                "worktree": str(self.ws.path),
                "base_branch": self.ws.base_branch,
                "dirty": self.ws.dirty,
            }
            if isinstance(self.ws, GitWorktree)
            else {}
        )
        return {
            **worktree,
            "isolation": self.isolation,
            "kind": "flow",
            "spec": spec,
            "plan": plan,
            "tasks": progress,
            "diff": diff,
            "files": files,
            "summary": summary,
            "tests": {"ran": True, "passed": True, "output": report.output[-2000:] if report else ""},
            "review": {"approved": True, "issues": [i["text"] for i in review["issues"]]},
            "context": self.context_metrics(),
        }

    def context_metrics(self) -> dict:
        """Skill text actually loaded vs what always-on skills would have cost in the same calls."""
        always = skills.always_on_tokens() * self.calls
        return {
            "calls": self.calls,
            "skill_tokens_loaded": self.loaded_tokens,
            "skill_tokens_if_always_on": always,
            "estimated": True,
        }

    # ------------------------------------------------------------ run
    def _setup(self) -> None:
        """Make the workspace and prove the existing tests pass, before spending any model tokens."""
        self._phase("setup")
        try:
            if self.isolation == "worktree":
                self.trace.emit("flow", "start", "Creating a git worktree and checking the tests pass first")
                branch = f"flow/{docs.slug(self.trace.task)[:40]}-{self.trace.id[:6]}"
                self.ws = GitWorktree(self.repo, branch)
            else:
                self.trace.emit("flow", "start", "Copying the repository and checking the tests pass first")
                self.ws = Workspace(self.repo)
        except WorktreeError as exc:
            raise FlowBlocked("setup", [str(exc)]) from exc
        except RuntimeError as exc:  # the repository is too large to copy
            raise FlowBlocked(
                "setup", [f"{exc}. Try worktree mode, which does not copy the repository."]
            ) from exc
        report = self.ws.run_tests(settings.TEST_TIMEOUT_SECONDS)
        if report is None:
            reasons = ["No test command was found; Flow needs a runnable test suite."]
        elif not report.passed:
            tail = (report.output or "").strip()[-600:]
            reasons = [
                "The existing tests already fail; fix them first so failures can be attributed.",
                *([f"Last output:\n{tail}"] if tail else []),
            ]
        else:
            reasons = []
        if not self._gate(gates.GateResult("baseline", not reasons, reasons)).passed:
            raise FlowBlocked("setup", reasons)

    def _approve_spec(self, spec: dict) -> bool:
        """Let the human pick an approach and edit the criteria. False means they declined."""
        decision = self._approve("spec", {"spec": spec})
        if decision is None:
            return False
        picked = str(decision.get("approach") or "")
        if picked and any(a["name"] == picked for a in spec["approaches"]):
            spec["chosen"] = picked
        if decision.get("acceptance"):
            spec["acceptance"] = [str(a).strip() for a in decision["acceptance"] if str(a).strip()]
        note = str(decision.get("note") or "").strip()
        if note:
            spec["clarifications"] = note
        result = self._gate(gates.check_spec(spec))
        if not result.passed:
            raise FlowBlocked("brainstorm", result.reasons)
        return True

    def _approve_plan(self, spec: dict, plan: dict) -> bool:
        """Let the human drop tasks. The edited plan has to pass the plan gate again."""
        decision = self._approve("plan", {"spec": spec, "plan": plan})
        if decision is None:
            return False
        drop = {str(d) for d in decision.get("drop") or []}
        if drop:
            plan["tasks"] = [
                {**t, "depends_on": [d for d in t["depends_on"] if d not in drop]}
                for t in plan["tasks"]
                if t["id"] not in drop
            ]
            check = self._gate(
                gates.check_plan(plan, settings.FLOW_MAX_TASKS, settings.FLOW_MAX_FILES_PER_TASK)
            )
            if not check.passed:
                raise FlowBlocked("plan", check.reasons)
        return True

    def run(self) -> dict:
        spec: dict = {}
        plan: dict = {}
        progress: list[dict] = []
        try:
            self._setup()
            spec = self.brainstorm()
            if not self._resolve_questions(spec):
                return self.trace.result
            if self.trace.approve_plan and not self._approve_spec(spec):
                return self.trace.result
            plan = self.write_plan(spec)
            if self.trace.approve_plan and not self._approve_plan(spec, plan):
                return self.trace.result
            progress = self.build(spec, plan)
            review = self._final_review(spec, plan)
            result = self.finish(spec, plan, progress, review)
            self.trace.emit("flow", "done", "Finished")
            self.trace.finish("done", **result)
        except FlowBlocked as blocked:
            logger.info("Flow blocked: %s", blocked)
            self.trace.emit("flow", "error", f"Blocked at {blocked}")
            self.trace.finish(
                "blocked",
                kind="flow",
                error=str(blocked),
                blocked={
                    "phase": blocked.phase,
                    "task": blocked.task,
                    "reasons": blocked.reasons,
                    "escalation": blocked.escalation,
                },
                spec=spec,
                plan=plan,
                tasks=blocked.progress if blocked.progress is not None else progress,
                partial_diff=self.ws.diff() if self.ws else "",
                context=self.context_metrics(),
            )
        except Exception as exc:
            logger.exception("Flow failed")
            self.trace.emit("flow", "error", str(exc))
            self.trace.finish("failed", error=str(exc), kind="flow")
        finally:
            if isinstance(self.ws, GitWorktree) and self.trace.status != "done":
                self.ws.remove()  # nothing worth merging: drop the branch and folder
            elif self.ws:
                self.ws.close()
        return self.trace.result
