"""Tool: replace one fragment of a text file instead of rewriting all of it."""

from pathlib import Path

from ..core.tool import Tool
from .diff import make_diff
from .sandbox import is_binary, safe_path


class EditFileTool(Tool):
    name = "edit_file"
    description = (
        "Edits a text file by replacing one fragment: 'old_text' must occur in the file "
        "exactly once, copied character for character (including indentation), without "
        "the line numbers read_file shows. Include a few surrounding lines to make it "
        "unique. Prefer this to write_file for changes to an existing file. "
        "Paths are relative to the working directory. The user is asked to confirm the change."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "File relative to the working directory, e.g. 'src/app.py'.",
            },
            "old_text": {
                "type": "string",
                "description": "The exact fragment to replace; must occur exactly once.",
            },
            "new_text": {
                "type": "string",
                "description": "The text to put in its place; empty deletes the fragment.",
            },
        },
        "required": ["path", "old_text", "new_text"],
    }
    requires_confirmation = True

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root or Path.cwd()).resolve()

    def preview(self, path: str, old_text: str, new_text: str) -> str:
        _, text, new_content, _ = self._plan(path, old_text, new_text)
        return make_diff(path, text, new_content)

    def run(self, path: str, old_text: str, new_text: str) -> str:
        file, _, new_content, summary = self._plan(path, old_text, new_text)
        with file.open("w", encoding="utf-8", newline="") as f:
            f.write(new_content)
        return summary

    def _plan(self, path: str, old_text: str, new_text: str) -> tuple[Path, str, str, str]:
        """Checks everything and computes the edit without writing.

        Returns (file, current text, new text, summary for the model):
        preview() and run() share it, so the diff shows exactly what is written.
        """
        file = safe_path(self.root, path)
        if not file.exists():
            raise ValueError(f"'{path}' does not exist: use write_file to create it.")
        if file.is_dir():
            raise ValueError(f"'{path}' is a directory.")
        data = file.read_bytes()
        if is_binary(data):
            raise ValueError(f"'{path}' is a binary file.")
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            # decoding with errors="replace" and writing back would corrupt the file
            raise ValueError(f"'{path}' is not UTF-8 text.") from None

        if not old_text:
            raise ValueError("'old_text' is empty: say what to replace.")
        if old_text == new_text:
            raise ValueError("'old_text' and 'new_text' are the same: nothing to change.")

        # The model sees lines without "\r" (read_file), so in a Windows-style
        # file it would never match: speak the file's own line endings.
        if "\r\n" in text:
            old_text = _crlf(old_text)
            new_text = _crlf(new_text)

        count = text.count(old_text)
        if count == 0:
            raise ValueError(
                f"'old_text' not found in '{path}': read the file again and copy it exactly."
            )
        if count > 1:
            raise ValueError(
                f"'old_text' occurs {count} times in '{path}': "
                "add surrounding lines to make it unique."
            )

        line = text[: text.index(old_text)].count("\n") + 1
        old_lines = len(old_text.splitlines()) or 1
        new_lines = len(new_text.splitlines())
        summary = (
            f"Edited '{path}': replaced {old_lines} lines at line {line} with {new_lines} lines."
        )
        return file, text, text.replace(old_text, new_text, 1), summary


def _crlf(s: str) -> str:
    return s.replace("\r\n", "\n").replace("\n", "\r\n")
