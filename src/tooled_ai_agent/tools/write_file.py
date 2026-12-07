"""Tool: create or overwrite a text file (like `cat > file`)."""

from pathlib import Path

from ..core.tool import Tool
from .diff import make_diff
from .sandbox import is_binary, safe_path


class WriteFileTool(Tool):
    name = "write_file"
    description = (
        "Creates a text file or overwrites an existing one with the given content. "
        "Missing parent directories are created. The whole file is replaced, "
        "so pass its complete content. Paths are relative to the working directory. "
        "The user is asked to confirm the change."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File relative to the working directory, e.g. 'src/app.py'.",
            },
            "content": {
                "type": "string",
                "description": "The complete new content of the file.",
            },
        },
        "required": ["path", "content"],
    }
    requires_confirmation = True

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root or Path.cwd()).resolve()

    def preview(self, path: str, content: str) -> str:
        _, old = self._target(path)
        return make_diff(path, old, content)

    def run(self, path: str, content: str) -> str:
        file, old = self._target(path)
        file.parent.mkdir(parents=True, exist_ok=True)
        # newline="" writes the text as is: no "\n" -> "\r\n" conversion on Windows
        with file.open("w", encoding="utf-8", newline="") as f:
            f.write(content)

        action = "Created" if old is None else "Overwrote"
        lines = len(content.splitlines())
        size = len(content.encode("utf-8"))
        return f"{action} '{path}' ({lines} lines, {size} B)."

    def _target(self, path: str) -> tuple[Path, str | None]:
        """Checks the path; returns the file and its current text (None: no file yet)."""
        file = safe_path(self.root, path)
        if file == self.root or file.is_dir():
            raise ValueError(f"'{path}' is a directory.")
        if not file.exists():
            return file, None
        data = file.read_bytes()
        if is_binary(data):
            raise ValueError(f"'{path}' is a binary file: it cannot be overwritten with text.")
        return file, data.decode("utf-8", errors="replace")
