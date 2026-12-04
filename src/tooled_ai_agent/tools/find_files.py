"""Tool: find files by name pattern (like `find -name`)."""

from fnmatch import fnmatchcase
from pathlib import Path

from ..core.tool import Tool
from .sandbox import safe_path, walk_files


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

        found = [
            rel
            for file in walk_files(directory)
            if name_matches(rel := file.relative_to(self.root).as_posix(), pattern)
        ]

        if not found:
            return f"No files matching '{pattern}' in '{path}'."
        lines = found[: self.MAX_RESULTS]
        if len(found) > self.MAX_RESULTS:
            lines.append(
                f"... and {len(found) - self.MAX_RESULTS} more (narrow the pattern or the path)"
            )
        return "\n".join(lines)


def name_matches(rel_path: str, pattern: str) -> bool:
    """'src/*.py' compares the whole path, '*.py' only the file name.

    Case-insensitive on every OS, so 'readme*' finds README.md on Linux too.
    """
    target = rel_path if "/" in pattern else rel_path.rsplit("/", 1)[-1]
    return fnmatchcase(target.lower(), pattern.lower())
