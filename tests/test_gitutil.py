"""Testes dos utilitários Git (em repositórios temporários reais)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from auditoria_mcp import gitutil
from auditoria_mcp.errors import NotAGitRepoError


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "tester@example.com")
    _git(tmp_path, "config", "user.name", "Tester")
    (tmp_path / "a.py").write_text("print('a')\n", encoding="utf-8")
    _git(tmp_path, "add", "a.py")
    _git(tmp_path, "commit", "-qm", "init")
    return tmp_path


def test_diff_detects_unstaged_change(repo: Path) -> None:
    (repo / "a.py").write_text("print('a')\nprint('b')\n", encoding="utf-8")
    diff = gitutil.git_diff(repo)
    assert "+++ b/a.py" in diff
    assert "+print('b')" in diff


def test_diff_detects_staged_change(repo: Path) -> None:
    (repo / "a.py").write_text("print('a')\nprint('c')\n", encoding="utf-8")
    _git(repo, "add", "a.py")
    diff = gitutil.git_diff(repo)
    assert "+print('c')" in diff


def test_untracked_excluded_by_default_included_on_demand(repo: Path) -> None:
    (repo / "new.py").write_text("x = 1\n", encoding="utf-8")
    assert "new.py" not in gitutil.git_diff(repo)
    assert "+++ b/new.py" in gitutil.git_diff(repo, include_untracked=True)


def test_require_git_repo_raises(tmp_path: Path) -> None:
    with pytest.raises(NotAGitRepoError):
        gitutil.require_git_repo(tmp_path)


def test_git_metadata(repo: Path) -> None:
    meta = gitutil.git_metadata(repo)
    assert meta["branch"] in {"main", "master"}
    assert len(meta["commit_sha"] or "") == 40
    assert meta["repo"]
