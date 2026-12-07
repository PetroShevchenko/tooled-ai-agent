"""Unified diff of a file change: what the user sees before saying yes or no."""

import difflib


def make_diff(path: str, old: str | None, new: str) -> str:
    """Diff like `git diff`; old=None means the file is created."""
    lines = difflib.unified_diff(
        (old or "").splitlines(),  # splitlines also drops "\r" of Windows files
        new.splitlines(),
        fromfile="/dev/null" if old is None else f"a/{path}",
        tofile=f"b/{path}",
        lineterm="",
    )
    return "\n".join(lines)


def diff_stats(diff: str) -> tuple[int, int]:
    """(added, removed) lines, without the ---/+++ header."""
    lines = diff.splitlines()
    added = sum(1 for s in lines if s.startswith("+") and not s.startswith("+++"))
    removed = sum(1 for s in lines if s.startswith("-") and not s.startswith("---"))
    return added, removed
