"""Compactação de um diretório em .zip para análise via upload."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from .errors import AuditoriaError

# Mesmas listas de ruído da ingestão do auditorIA-api (app/services/ingest.py).
IGNORED_DIRS = {
    ".git", "node_modules", "venv", ".venv", "env", "__pycache__", "dist",
    "build", "target", "vendor", ".next", ".nuxt", ".idea", ".vscode",
    "coverage", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".tox",
    "bin", "obj", ".gradle", ".terraform", ".eggs",
}

IGNORED_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "npm-shrinkwrap.json",
    "poetry.lock", "pipfile.lock", "composer.lock", "gemfile.lock",
    "cargo.lock", "go.sum", "gradle.lockfile", "packages.lock.json",
}

IGNORED_EXTENSIONS = {
    ".pyc", ".pyo", ".class", ".o", ".obj", ".so", ".dll", ".dylib", ".exe",
    ".bin", ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp",
    ".pdf", ".zip", ".tar", ".gz", ".rar", ".7z", ".mp3", ".mp4", ".mov",
    ".avi", ".woff", ".woff2", ".ttf", ".eot", ".otf", ".map", ".min.js",
    ".min.css", ".lock", ".log", ".db", ".sqlite", ".sqlite3", ".ds_store",
}

# Limites defensivos (o servidor rejeita acima de MAX_UPLOAD_BYTES, padrão 20 MB).
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_TOTAL_BYTES = 20 * 1024 * 1024
MAX_FILES = 2000


def _is_relevant(rel: Path) -> bool:
    parts = rel.parts
    if any(part in IGNORED_DIRS for part in parts[:-1]):
        return False
    name = parts[-1]
    if name in IGNORED_FILES or name.lower() in {f.lower() for f in IGNORED_FILES}:
        return False
    lowered = rel.as_posix().lower()
    return not any(lowered.endswith(ext) for ext in IGNORED_EXTENSIONS)


def _is_binary(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return b"\x00" in fh.read(1024)
    except OSError:
        return True


def zip_directory(root: Path) -> tuple[bytes, int]:
    """Compacta ``root`` em memória, ignorando diretórios de dependência e binários.

    Retorna ``(zip_bytes, arquivos_incluidos)``.
    """
    candidates = [
        path
        for path in sorted(root.rglob("*"))
        if path.is_file() and _is_relevant(path.relative_to(root))
    ]
    if not candidates:
        raise AuditoriaError(f"Nenhum arquivo relevante encontrado em '{root}' para analisar.")

    buffer = io.BytesIO()
    added = 0
    total = 0
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in candidates:
            if added >= MAX_FILES:
                break
            try:
                size = path.stat().st_size
            except OSError:
                continue
            if size > MAX_FILE_BYTES or _is_binary(path):
                continue
            if added > 0 and total + size > MAX_TOTAL_BYTES:
                break
            archive.write(path, path.relative_to(root).as_posix())
            added += 1
            total += size

    if added == 0:
        raise AuditoriaError(f"Nenhum arquivo de texto relevante encontrado em '{root}'.")
    return buffer.getvalue(), added
