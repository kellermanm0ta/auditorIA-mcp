"""Utilitários Git: detecção de repositório, diff (staged + unstaged) e metadados."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .errors import NotAGitRepoError

_GIT_TIMEOUT = 60


def _run_git(args: list[str], cwd: Path, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    """Executa um comando git. ``check`` só rejeita código de erro (0/1 são aceitos)."""
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            timeout=_GIT_TIMEOUT,
        )
    except FileNotFoundError as exc:
        raise NotAGitRepoError(
            "O executável 'git' não foi encontrado no PATH. Instale o Git para usar analyze_local_changes."
        ) from exc
    except subprocess.TimeoutExpired as exc:
        raise NotAGitRepoError(f"Tempo esgotado ao executar 'git {' '.join(args)}'.") from exc

    # Código 1 é esperado em `git diff` quando há diferenças.
    if check and proc.returncode not in (0, 1):
        stderr = proc.stderr.strip() or f"returncode={proc.returncode}"
        raise NotAGitRepoError(f"Comando 'git {' '.join(args)}' falhou: {stderr}")
    return proc


def resolve_repo_path(repo_path: str | None) -> Path:
    """Resolve o diretório do repositório: parâmetro > AUDITORIA_REPO_PATH > cwd."""
    raw = repo_path or os.getenv("AUDITORIA_REPO_PATH") or os.getcwd()
    path = Path(raw).expanduser().resolve()
    if not path.is_dir():
        raise NotAGitRepoError(f"Diretório inexistente: '{path}'.")
    return path


def is_git_repo(path: Path) -> bool:
    proc = _run_git(["rev-parse", "--is-inside-work-tree"], path, check=False)
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def require_git_repo(path: Path) -> None:
    if not is_git_repo(path):
        raise NotAGitRepoError(
            f"'{path}' não é um repositório Git. Rode o OpenCode na raiz do projeto "
            "ou informe o parâmetro 'repo_path' apontando para um repositório."
        )


def git_root(path: Path) -> Path:
    proc = _run_git(["rev-parse", "--show-toplevel"], path, check=False)
    top = proc.stdout.strip()
    return Path(top) if top else path


def git_diff(path: Path, include_untracked: bool = False) -> str:
    """Diff unificado de alterações staged + unstaged (arquivos rastreados).

    Quando ``include_untracked`` é True, arquivos novos ainda não rastreados são
    incluídos via diffs sintéticos (``git diff --no-index``).
    """
    proc = _run_git(["diff", "--no-color", "HEAD"], path, check=False)

    if proc.returncode != 0:
        # Repositório sem nenhum commit (HEAD ainda não existe): soma staged + unstaged.
        staged = _run_git(["diff", "--no-color", "--cached"], path, check=False).stdout
        unstaged = _run_git(["diff", "--no-color"], path, check=False).stdout
        diff_text = staged + unstaged
    else:
        diff_text = proc.stdout

    if include_untracked:
        diff_text += _untracked_diff(path)
    return diff_text


def _untracked_diff(path: Path) -> str:
    listing = _run_git(["ls-files", "--others", "--exclude-standard"], path, check=False)
    chunks: list[str] = []
    for rel in listing.stdout.splitlines():
        rel = rel.strip()
        if not rel:
            continue
        file_diff = _run_git(
            ["diff", "--no-color", "--no-index", "--", "/dev/null", rel], path, check=False
        ).stdout
        if file_diff:
            chunks.append(file_diff)
    return "".join(chunks)


def _remote_repo(path: Path) -> str | None:
    proc = _run_git(["config", "--get", "remote.origin.url"], path, check=False)
    url = proc.stdout.strip()
    if not url:
        return None
    # git@github.com:org/repo.git -> org/repo
    if url.startswith("git@") and ":" in url:
        url = url.split(":", 1)[1]
    elif "://" in url:
        without_scheme = url.split("://", 1)[1]
        url = without_scheme.split("/", 1)[1] if "/" in without_scheme else without_scheme
    return url[:-4] if url.endswith(".git") else url


def git_metadata(path: Path) -> dict[str, str | None]:
    """Coleta repo/branch/commit_sha para enviar como metadados do scan."""
    branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], path, check=False).stdout.strip()
    if branch == "HEAD":  # detached HEAD
        branch = None
    commit = _run_git(["rev-parse", "HEAD"], path, check=False).stdout.strip() or None
    repo = _remote_repo(path) or path.resolve().name
    return {"repo": repo, "branch": branch, "commit_sha": commit}
