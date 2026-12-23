"""A scratch copy of the repository where tasks are built, committed and rolled back."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from voxcode.codebase.indexer.scanner import IGNORED_DIRS
from voxcode.execution.diff.diff_utils import normalize_diff
from voxcode.execution.testing.test_runner import _LINKED, TestReport, _copy_repo, run_tests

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
            "\n".join([*sorted(IGNORED_DIRS - {".git"}), "*.pyc", "*.pyo", "target"]) + "\n", encoding="utf-8"
        )
        self._git("add", "-A")
        self._git("-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "baseline")
        self.base = self._git("rev-parse", "HEAD").stdout.strip()

    _env: dict[str, str] | None = None

    def _git(self, *args: str, input: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args],
            cwd=self.path,
            input=input,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            env=self._env or {**os.environ, **_GIT_ENV},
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


class WorktreeError(Exception):
    pass


def _exclude_lines() -> list[str]:
    # No trailing slash: the linked dependency folders are symlinks, which "name/" does not match,
    # and they would otherwise be committed to the branch and merged.
    return [*sorted(IGNORED_DIRS - {".git"}), "*.pyc", "*.pyo", "target", ".worktrees/"]


class GitWorktree(Workspace):
    """A real git worktree on a new branch under `<repo>/.worktrees/`.

    Tasks are committed on the branch with your own git identity, so finishing
    is an ordinary merge or pull request. Uncommitted changes in the repo are not
    in the worktree (it starts from HEAD); `dirty` says whether there were any.
    """

    def __init__(self, repo: Path, branch: str):
        self.repo, self.branch, self._tmp = repo.resolve(), branch, ""
        top = self._run("rev-parse", "--show-toplevel")
        if top.returncode != 0 or Path(top.stdout.strip()).resolve() != self.repo:
            raise WorktreeError("Worktree mode needs the top folder of a git repository.")
        head = self._run("rev-parse", "--verify", "HEAD")
        if head.returncode != 0:
            raise WorktreeError("The repository has no commits yet; commit once, then try again.")
        self.base = head.stdout.strip()
        self.base_branch = self._run("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        self.dirty = bool(self._run("status", "--porcelain").stdout.strip())
        self.path = self.repo / ".worktrees" / branch.replace("/", "-")
        self._exclude()
        made = self._run("worktree", "add", "-q", "-b", branch, str(self.path), "HEAD")
        if made.returncode != 0:
            raise WorktreeError(made.stderr.strip() or "git worktree add failed")
        for name in _LINKED:  # dependencies are not in git: link them so the tests can import them
            if (self.repo / name).is_dir() and not (self.path / name).exists():
                os.symlink(self.repo / name, self.path / name, target_is_directory=True)
        identity = [
            self._run_in(self.path, "config", key).stdout.strip() for key in ("user.name", "user.email")
        ]
        self._env = dict(os.environ) if all(identity) else {**os.environ, **_GIT_ENV}

    def _run_in(self, cwd: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return self._run_in(self.repo, *args)

    def _exclude(self) -> None:
        raw = self._run("rev-parse", "--git-path", "info/exclude").stdout.strip()
        path = Path(raw) if Path(raw).is_absolute() else self.repo / raw
        path.parent.mkdir(parents=True, exist_ok=True)
        have = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        missing = [line for line in _exclude_lines() if line not in have]
        if missing:
            path.write_text("\n".join(have + missing) + "\n", encoding="utf-8")

    def remove(self, delete_branch: bool = True) -> None:
        """Remove the worktree (only ever one under .worktrees/) and, optionally, its branch."""
        if self.path.parent == self.repo / ".worktrees":
            self._run("worktree", "remove", "--force", str(self.path))
            shutil.rmtree(self.path, ignore_errors=True)
            self._run("worktree", "prune")
        if delete_branch:
            self._run("branch", "-D", self.branch)

    def close(self) -> None:  # the worktree outlives the run; finishing (or a block) removes it
        return None
