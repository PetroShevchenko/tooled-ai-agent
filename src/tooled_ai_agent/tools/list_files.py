"""Tool: list the contents of a directory (like `ls`)."""

from pathlib import Path

from ..core.tool import Tool
from .sandbox import IGNORED_DIRS, safe_path


class ListFilesTool(Tool):
    name = "list_files"
    description = (
        "Lists files and folders in a directory of the project (like `ls`). "
        "Folders end with '/', files show their size. "
        "Use it to explore the project before reading files. "
        "Paths are relative to the working directory."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Directory relative to the working directory, e.g. 'src'. "
                "Omit to list the working directory itself.",
            }
        },
        "required": [],
    }

    MAX_ENTRIES = 200  # a huge folder must not flood the model's context

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root or Path.cwd()).resolve()

    def run(self, path: str = ".") -> str:
        directory = safe_path(self.root, path)
        if not directory.exists():
            raise ValueError(f"'{path}' does not exist.")
        if not directory.is_dir():
            raise ValueError(f"'{path}' is a file, not a directory.")

        entries = [e for e in directory.iterdir() if e.name not in IGNORED_DIRS]
        if not entries:
            return f"'{path}' is empty."

        # folders first, then files; alphabetically inside each group
        entries.sort(key=lambda e: (not e.is_dir(), e.name.lower()))
        lines = [
            f"{e.name}/" if e.is_dir() else f"{e.name}  ({_human_size(e.stat().st_size)})"
            for e in entries[: self.MAX_ENTRIES]
        ]
        if len(entries) > self.MAX_ENTRIES:
            lines.append(f"... and {len(entries) - self.MAX_ENTRIES} more")
        return "\n".join(lines)


def _human_size(size: int) -> str:
    """1536 → '1.5 KB'."""
    if size < 1024:
        return f"{size} B"
    value = size / 1024
    for unit in ("KB", "MB"):
        if value < 1024:
            return f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GB"
