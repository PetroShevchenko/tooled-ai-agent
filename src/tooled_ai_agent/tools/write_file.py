"""Tool: create or overwrite a text file (like `cat > file`)."""

from pathlib import Path

from ..core.tool import Tool
from .sandbox import safe_path


class WriteFileTool(Tool):
    name = "write_file"
    description = (
        "Creates a text file or overwrites an existing one with the given content. "
        "Missing parent directories are created. The whole file is replaced, "
        "so pass its complete content. Paths are relative to the working directory."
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

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root or Path.cwd()).resolve()

    def run(self, path: str, content: str) -> str:
        file = safe_path(self.root, path)
        if file == self.root or file.is_dir():
            raise ValueError(f"'{path}' is a directory.")

        existed = file.exists()
        file.parent.mkdir(parents=True, exist_ok=True)
        # newline="" writes the text as is: no "\n" -> "\r\n" conversion on Windows
        with file.open("w", encoding="utf-8", newline="") as f:
            f.write(content)

        action = "Overwrote" if existed else "Created"
        lines = len(content.splitlines())
        size = len(content.encode("utf-8"))
        return f"{action} '{path}' ({lines} lines, {size} B)."
