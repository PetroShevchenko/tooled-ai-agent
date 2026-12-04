"""Tool: find files by name pattern (like `find -name`)."""

import os
from fnmatch import fnmatchcase
from pathlib import Path

from ..core.tool import Tool
from .sandbox import IGNORED_DIRS, safe_path


class FindFilesTool(Tool):
    name = "find_files"
    description = (
        "Finds files by name pattern in the project, searching all subfolders "
        "(like `find -name`). Supports wildcards: '*.py', 'test_*', '*config*'. "
        "Case-insensitive. A pattern with '/' is matched against the whole relative path, "
        "e.g. 'src/*/*.py'. "
        "Returns paths relative to the working directory."
    )
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "File name pattern with wildcards, e.g. '*.py' or 'README*'.",
            },
            "path": {
                "type": "string",
                "description": "Directory to search in, relative to the working directory. "
                "Omit to search the whole working directory.",
            },
        },
        "required": ["pattern"],
    }

    MAX_RESULTS = 200  # a broad pattern must not flood the model's context

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root or Path.cwd()).resolve()

    def run(self, pattern: str, path: str = ".") -> str:
        pattern = pattern.strip()
        if not pattern:
            raise ValueError("Pattern must not be empty.")
        directory = safe_path(self.root, path)
        if not directory.exists():
            raise ValueError(f"'{path}' does not exist.")
        if not directory.is_dir():
            raise ValueError(f"'{path}' is a file, not a directory.")

        # 'src/*.py' compares the whole path, '*.py' only the name; case-insensitive
        # on every OS, so 'readme*' finds README.md on Linux too
        match_path = "/" in pattern
        found: list[str] = []
        for dirpath, dirnames, filenames in os.walk(directory):
            # prune in place, so os.walk never descends into .git, .venv, ...
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
            for name in sorted(filenames):
                rel = (Path(dirpath) / name).relative_to(self.root).as_posix()
                if fnmatchcase((rel if match_path else name).lower(), pattern.lower()):
                    found.append(rel)

        if not found:
            return f"No files matching '{pattern}' in '{path}'."
        lines = found[: self.MAX_RESULTS]
        if len(found) > self.MAX_RESULTS:
            lines.append(
                f"... and {len(found) - self.MAX_RESULTS} more (narrow the pattern or the path)"
            )
        return "\n".join(lines)
