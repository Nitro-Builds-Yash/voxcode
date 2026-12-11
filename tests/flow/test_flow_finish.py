"""Finishing a worktree flow: merge, pull request, keep, discard. Real git repositories, no mocks of git."""

import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.flow.test_engine import GOOD_IMPL, WRONG_IMPL, git, git_repo
from voxcode.config.settings import settings
from voxcode.flow import finish as finishing
from voxcode.flow.workspace import GitWorktree

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(settings, "TEST_TIMEOUT_SECONDS", 60)
    monkeypatch.setattr(finishing.shutil, "which", lambda name: None)  # never call a real `gh`


def make_branch(repo: Path, impl: str = GOOD_IMPL):
    tree = GitWorktree(repo, "flow/mul-abc123")
    (tree.path / "mathlib" / "ops.py").write_text(impl)
    tree.commit("add mul")
    result = {
        "branch": tree.branch,
        "worktree": str(tree.path),
        "base_branch": "main",
        "isolation": "worktree",
        "summary": "Added mul",
        "spec": {"goal": "Add mul"},
    }
    return tree, result


def test_merge_brings_the_work_into_the_base_branch_and_cleans_up(tmp_path):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo)
    outcome = finishing.finish(str(repo), result, "merge")
    assert outcome["into"] == "main"
    assert "def mul" in (repo / "mathlib" / "ops.py").read_text()
    assert not tree.path.exists() and git(repo, "branch", "--list", "flow/*") == ""
    assert git(repo, "status", "--porcelain") == ""
    assert "Merge flow/mul-abc123" in git(repo, "log", "--format=%s", "-1")


def test_merge_refuses_the_wrong_branch_and_a_dirty_tree(tmp_path):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo)
    git(repo, "checkout", "-q", "-b", "other")
    with pytest.raises(finishing.FinishError, match="Check out main"):
        finishing.finish(str(repo), result, "merge")
    git(repo, "checkout", "-q", "main")
    (repo / "scratch.txt").write_text("wip")
    with pytest.raises(finishing.FinishError, match="uncommitted"):
        finishing.finish(str(repo), result, "merge")
    assert tree.path.exists() and git(repo, "branch", "--list", "flow/*")  # nothing was lost


def test_merge_conflict_is_aborted_and_leaves_the_repo_clean(tmp_path):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo)
    (repo / "mathlib" / "ops.py").write_text("def add(a, b):\n    return a + b + 0\n")
    git(repo, "commit", "-q", "-am", "diverge")
    with pytest.raises(finishing.FinishError, match="conflicts"):
        finishing.finish(str(repo), result, "merge")
    assert git(repo, "status", "--porcelain") == ""
    assert not (repo / ".git" / "MERGE_HEAD").exists() and tree.path.exists()


def test_tests_failing_in_the_worktree_block_every_integration_action(tmp_path):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo)
    (tree.path / "tests" / "test_ops.py").write_text(
        "from mathlib.ops import mul\n\n\ndef test_mul():\n    assert mul(3, 4) == 13\n"
    )
    for action in ("merge", "pr"):
        with pytest.raises(finishing.FinishError, match="tests fail"):
            finishing.finish(str(repo), result, action)
    assert "def mul" not in (repo / "mathlib" / "ops.py").read_text()


def test_a_merge_that_breaks_the_tests_is_undone(tmp_path, monkeypatch):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo)
    before = git(repo, "rev-parse", "HEAD")
    calls = []

    def fake(path, timeout):  # the worktree passes, the merged repository does not
        calls.append(path)
        return SimpleNamespace(passed=len(calls) == 1, output="boom")

    monkeypatch.setattr(finishing, "run_tests", fake)
    with pytest.raises(finishing.FinishError, match="undone"):
        finishing.finish(str(repo), result, "merge")
    assert git(repo, "rev-parse", "HEAD") == before and tree.path.exists()


def test_keep_changes_nothing(tmp_path):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo)
    assert finishing.finish(str(repo), result, "keep")["branch"] == "flow/mul-abc123"
    assert tree.path.exists() and git(repo, "branch", "--list", "flow/*")


def test_discard_needs_the_typed_word_and_only_touches_worktrees(tmp_path):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo)
    with pytest.raises(finishing.FinishError) as err:
        finishing.finish(str(repo), result, "discard")
    assert err.value.status == 400 and tree.path.exists()
    with pytest.raises(finishing.FinishError):
        finishing.finish(str(repo), result, "discard", confirm="yes")
    outsider = tmp_path / "precious"
    outsider.mkdir()
    with pytest.raises(finishing.FinishError, match="outside"):
        finishing.finish(str(repo), {**result, "worktree": str(outsider)}, "discard", confirm="discard")
    assert outsider.exists()
    finishing.finish(str(repo), result, "discard", confirm="discard")
    assert not tree.path.exists() and git(repo, "branch", "--list", "flow/*") == ""


def test_pr_pushes_the_branch_and_names_where_to_open_it(tmp_path):
    repo = git_repo(tmp_path / "repo")
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    git(repo, "remote", "add", "origin", str(remote))
    tree, result = make_branch(repo)
    outcome = finishing.finish(str(repo), result, "pr")
    assert outcome["pushed"] and outcome["url"] is None  # no gh and not a GitHub remote
    assert "flow/mul-abc123" in git(remote, "branch", "--list")
    git(repo, "remote", "set-url", "origin", "git@github.com:acme/widgets.git")
    url = finishing._compare_url(repo, "main", "flow/mul-abc123")
    assert url == "https://github.com/acme/widgets/compare/main...flow/mul-abc123?expand=1"


def test_pr_without_a_remote_fails_clearly(tmp_path):
    repo = git_repo(tmp_path / "repo")
    _, result = make_branch(repo)
    with pytest.raises(finishing.FinishError, match="Pushing"):
        finishing.finish(str(repo), result, "pr")


def test_a_finished_or_copy_flow_cannot_be_finished_again(tmp_path):
    repo = git_repo(tmp_path / "repo")
    _, result = make_branch(repo)
    assert finishing.can_finish(result)
    assert not finishing.can_finish({**result, "finished": {"action": "keep"}})
    assert not finishing.can_finish({**result, "isolation": "copy"})
    with pytest.raises(finishing.FinishError):
        finishing.finish(str(repo), {**result, "isolation": "copy"}, "merge")


def test_wrong_implementation_never_reaches_the_base(tmp_path):
    repo = git_repo(tmp_path / "repo")
    tree, result = make_branch(repo, impl=WRONG_IMPL)
    (tree.path / "tests" / "test_mul.py").write_text(
        "from mathlib.ops import mul\n\n\ndef test_mul():\n    assert mul(3, 4) == 12\n"
    )
    tree.commit("test")
    with pytest.raises(finishing.FinishError, match="tests fail"):
        finishing.finish(str(repo), result, "merge")
