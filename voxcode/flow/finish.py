"""Finishing a flow that ran in a git worktree: merge, pull request, keep, or discard.

Discard is not offered as a choice: it only happens when the caller sends the exact
confirmation word. Only worktrees under `<repo>/.worktrees/` are ever removed.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

from voxcode.config.settings import settings
from voxcode.execution.testing.test_runner import run_tests
from voxcode.flow.workspace import _GIT_ENV, GitWorktree

OPTIONS = ("merge", "pr", "keep")
CONFIRM_WORD = "discard"


class FinishError(Exception):
    def __init__(self, message: str, status: int = 409):
        super().__init__(message)
        self.status = status


def _git(cwd: Path, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
        env=env,
    )


def _identity_env(repo: Path) -> dict:
    have = all(_git(repo, "config", key).stdout.strip() for key in ("user.name", "user.email"))
    return dict(os.environ) if have else {**os.environ, **_GIT_ENV}


def can_finish(result: dict) -> bool:
    return bool(result.get("branch")) and result.get("isolation") == "worktree" and not result.get("finished")


def _handle(repo: Path, result: dict) -> GitWorktree | None:
    """A GitWorktree-like handle for removal only (the worktree already exists)."""
    path = Path(result["worktree"])
    if path.parent != repo / ".worktrees":
        return None
    handle = GitWorktree.__new__(GitWorktree)
    handle.repo, handle.branch, handle.path = repo, result["branch"], path
    return handle


def _verify(path: Path) -> None:
    """Never offer to integrate work that does not pass its tests."""
    if not path.is_dir():
        raise FinishError("The worktree is gone, so the tests cannot be re-run.")
    report = run_tests(path, settings.TEST_TIMEOUT_SECONDS)
    if report is not None and not report.passed:
        raise FinishError("The tests fail in the worktree; nothing was changed.\n" + report.output[-800:])


def finish(repo_path: str, result: dict, action: str, confirm: str = "") -> dict:
    """Carry out `action` for a finished worktree flow; returns what happened."""
    if not can_finish(result):
        raise FinishError("This flow has no branch to finish (or it was already finished).")
    repo = Path(repo_path).resolve()
    branch, base = result["branch"], result.get("base_branch") or "main"
    if action == "keep":
        return {"action": "keep", "branch": branch, "worktree": result["worktree"]}
    if action == "discard":
        if confirm != CONFIRM_WORD:
            raise FinishError(
                f"This deletes branch {branch}, its commits and the worktree. "
                f'Send confirm="{CONFIRM_WORD}" to proceed.',
                status=400,
            )
        handle = _handle(repo, result)
        if handle is None:
            raise FinishError("Refusing to remove a worktree outside .worktrees/.")
        handle.remove(delete_branch=True)
        return {"action": "discard", "removed": [branch, result["worktree"]]}
    if action not in OPTIONS:
        raise FinishError(f"Unknown action {action!r}; choose merge, pr or keep.", status=400)
    _verify(Path(result["worktree"]))
    if action == "pr":
        return _pull_request(repo, result, branch, base)
    return _merge(repo, result, branch, base)


def _merge(repo: Path, result: dict, branch: str, base: str) -> dict:
    current = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if current != base:
        raise FinishError(
            f"Check out {base} first (the repository is on {current}); merging into the wrong branch is hard to undo."
        )
    if _git(repo, "status", "--porcelain").stdout.strip():
        raise FinishError("The repository has uncommitted changes; commit or stash them first.")
    env = _identity_env(repo)
    merged = _git(repo, "merge", "--no-ff", "-m", f"Merge {branch}", branch, env=env)
    if merged.returncode != 0:
        _git(repo, "merge", "--abort")
        raise FinishError("The merge has conflicts, so nothing was merged.\n" + merged.stdout[-600:])
    report = run_tests(repo, settings.TEST_TIMEOUT_SECONDS)
    if report is not None and not report.passed:
        _git(repo, "reset", "--hard", "ORIG_HEAD")
        raise FinishError("The tests fail after the merge; it was undone.\n" + report.output[-800:])
    handle = _handle(repo, result)
    if handle is not None:
        handle.remove(delete_branch=False)
    _git(repo, "branch", "-d", branch)
    return {"action": "merge", "into": base, "branch": branch}


def _compare_url(repo: Path, base: str, branch: str) -> str | None:
    remote = _git(repo, "remote", "get-url", "origin").stdout.strip()
    match = re.search(r"github\.com[:/]([^/]+/[^/.]+?)(?:\.git)?$", remote)
    return f"https://github.com/{match.group(1)}/compare/{base}...{branch}?expand=1" if match else None


def _pull_request(repo: Path, result: dict, branch: str, base: str) -> dict:
    pushed = _git(repo, "push", "-u", "origin", branch)
    if pushed.returncode != 0:
        raise FinishError("Pushing the branch failed.\n" + (pushed.stderr or pushed.stdout)[-500:])
    url = None
    if shutil.which("gh"):
        title = (result.get("spec") or {}).get("goal") or branch
        made = subprocess.run(
            ["gh", "pr", "create", "--head", branch, "--base", base, "--title", title, "--body", result.get("summary") or ""],
            cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        )  # fmt: skip
        if made.returncode == 0:
            url = made.stdout.strip().splitlines()[-1]
    return {"action": "pr", "branch": branch, "url": url or _compare_url(repo, base, branch), "pushed": True}
