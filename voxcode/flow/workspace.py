"""A scratch copy of the repository where tasks are built, committed and rolled back."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from voxcode.codebase.indexer.scanner import IGNORED_DIRS
from voxcode.execution.diff.diff_utils import normalize_diff
from voxcode.execution.testing.test_runner import TestReport, _copy_repo, run_tests

_GIT_ENV = {
    "GIT_AUTHOR_NAME": "voxcode-flow",
    "GIT_AUTHOR_EMAIL": "flow@voxcode.local",
    "GIT_COMMITTER_NAME": "voxcode-flow",
    "GIT_COMMITTER_EMAIL": "flow@voxcode.local",
    "GIT_CONFIG_NOSYSTEM": "1",
}


class Workspace:
    """Copy of a repo with its own git history: every finished task is a commit,
    a failed attempt is rolled back, and the final patch is a diff against the start."""

    def __init__(self, repo: Path):
        self._tmp = tempfile.mkdtemp(prefix="voxcode-flow-")
        self.path = Path(self._tmp) / "repo"
        _copy_repo(repo, self.path)
        self._git("init", "-q")
        # Test runs leave caches and build output behind; they must never end up in the patch.
        exclude = self.path / ".git" / "info" / "exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text(
            "\n".join([f"{name}/" for name in sorted(IGNORED_DIRS - {".git"})] + ["*.pyc", "*.pyo", "target"])
            + "\n"
        )
        self._git("add", "-A")
        self._git("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "baseline")
        self.base = self._git("rev-parse", "HEAD").stdout.strip()

    def _git(self, *args: str, input: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args],
            cwd=self.path,
            input=input,
            capture_output=True,
            text=True,
            timeout=120,
            env={**os.environ, **_GIT_ENV},
        )

    def apply(self, diff: str) -> tuple[bool, str]:
        patch = normalize_diff(diff)
        result = self._git("apply", "--recount", "-", input=patch if patch.endswith("\n") else patch + "\n")
        return result.returncode == 0, result.stderr.strip()

    def commit(self, message: str) -> None:
        self._git("add", "-A")
        self._git("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", message)

    def rollback(self) -> None:
        """Drop everything since the last commit (a failed attempt)."""
        self._git("reset", "-q", "--hard", "HEAD")
        self._git("clean", "-fdq")

    def diff(self) -> str:
        """Everything changed since the workspace was created, as a unified diff."""
        self._git("add", "-A")
        return self._git("diff", "--cached", "--no-color", self.base).stdout

    def head(self) -> str:
        return self._git("rev-parse", "HEAD").stdout.strip()

    def task_diff(self, since: str) -> str:
        """What changed since commit `since` (the start of the current task)."""
        self._git("add", "-A")
        return self._git("diff", "--cached", "--no-color", since).stdout

    def run_tests(self, timeout: int) -> TestReport | None:
        # Bytecode is keyed on mtime (to the second) and size, so a quick rewrite of a file
        # can be shadowed by a stale .pyc; start every run clean.
        for cache in self.path.rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)
        return run_tests(self.path, timeout)

    def close(self) -> None:
        shutil.rmtree(self._tmp, ignore_errors=True)
