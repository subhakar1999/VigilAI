"""Consistent source traversal that prunes local environments before descending."""
import os
from pathlib import Path
from collections.abc import Iterator

EXCLUDED = {".git", ".next", ".tox", ".nox", ".uv-cache", ".uv-python", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", ".production", ".artifacts", ".pytest_cache", ".mypy_cache", ".ruff_cache", "htmlcov", "coverage"}


def excluded(name: str) -> bool:
    return name in EXCLUDED or name.startswith((".venv-", ".verification-"))


def files(path: Path) -> Iterator[Path]:
    if path.is_symlink():
        return
    if path.is_file():
        yield path
        return
    for directory, directories, names in os.walk(path, followlinks=False):
        directories[:] = sorted(name for name in directories if not excluded(name) and not (Path(directory) / name).is_symlink())
        for name in sorted(names):
            candidate = Path(directory) / name
            if not candidate.is_symlink():
                yield candidate
