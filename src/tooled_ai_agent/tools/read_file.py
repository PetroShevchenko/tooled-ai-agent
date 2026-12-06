"""Tool: read a text file (like `cat -n`)."""

from pathlib import Path

from ..core.tool import Tool
from .sandbox import is_binary, safe_path


class ReadFileTool(Tool):
    name = "read_file"
    description = (
        "Reads a text file of the project and returns its lines with line numbers "
        "(like `cat -n`). Long files are returned in parts: pass 'offset' to read further. "
        "Paths are relative to the working directory."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File relative to the working directory, e.g. 'pyproject.toml'.",
            },
            "offset": {
                "type": "integer",
                "description": "Line number to start from, counted from 1. "
                "Omit to read from the beginning.",
            },
        },
        "required": ["path"],
    }

    MAX_LINES = 200  # one call must not flood the model's context
    MAX_LINE = 500  # minified files have kilometre-long lines
    MAX_FILE_SIZE = 1024 * 1024  # 1 MB: bigger files are logs, dumps, data

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root or Path.cwd()).resolve()

    def run(self, path: str, offset: int = 1) -> str:
        file = safe_path(self.root, path)
        if not file.exists():
            raise ValueError(f"'{path}' does not exist.")
        if file.is_dir():
            raise ValueError(f"'{path}' is a directory: use list_files.")
        if file.stat().st_size > self.MAX_FILE_SIZE:
            raise ValueError(f"'{path}' is larger than 1 MB: use search_files to find lines in it.")
        data = file.read_bytes()
        if is_binary(data):
            raise ValueError(f"'{path}' is a binary file.")

        lines = data.decode("utf-8", errors="replace").splitlines()
        if not lines:
            return f"'{path}' is empty."
        offset = max(1, int(offset))
        if offset > len(lines):
            raise ValueError(f"'{path}' has only {len(lines)} lines.")

        end = min(offset - 1 + self.MAX_LINES, len(lines))
        out = [
            f"{no:>4}  {_cut(line, self.MAX_LINE)}"
            for no, line in enumerate(lines[offset - 1 : end], offset)
        ]
        if end < len(lines):
            out.append(
                f"... lines {end + 1}-{len(lines)} not shown: call again with offset={end + 1}"
            )
        return "\n".join(out)


def _cut(line: str, limit: int) -> str:
    return line if len(line) <= limit else line[:limit] + "…"
