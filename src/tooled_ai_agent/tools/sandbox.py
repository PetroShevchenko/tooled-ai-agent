"""Sandbox for file tools: the agent may touch only the working directory."""

import os
from collections.abc import Iterator
from pathlib import Path

# Folders that are noise for the model: version control, environments, caches.
IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
}


def safe_path(root: Path, path: str) -> Path:
    """Turns a path from the model into an absolute path inside root.

    resolve() expands "..", and symlinks, so neither "../../etc"
    nor a link pointing outside can escape the sandbox.
    """
    root = root.resolve()
    full = (root / path).resolve()
    if not full.is_relative_to(root):
        raise ValueError(f"Access denied: '{path}' is outside the working directory.")
    return full


def walk_files(directory: Path) -> Iterator[Path]:
    """All files under directory, sorted, skipping IGNORED_DIRS (like `find -type f`)."""
    for dirpath, dirnames, filenames in os.walk(directory):
        # prune in place, so os.walk never descends into .git, .venv, ...
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for name in sorted(filenames):
            yield Path(dirpath) / name


def is_binary(data: bytes) -> bool:
    """A NUL byte in the first 8 KB: the same heuristic git and grep use."""
    return b"\0" in data[:8192]
