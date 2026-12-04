"""Tool: search for text inside files (like `grep -rn`)."""

from pathlib import Path

from ..core.tool import Tool
from .find_files import name_matches
from .sandbox import safe_path, walk_files


class SearchFilesTool(Tool):
    name = "search_files"
    description = (
        "Searches for text inside the project's files, in all subfolders (like `grep -rn`). "
        "Plain text, not a regex; case-insensitive. "
        "Returns matches as 'path:line: text'. "
        "Use it to find where something is defined or used. "
        "Binary and very large files are skipped."
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Text to search for, e.g. 'ToolRegistry' or 'def run'.",
            },
            "path": {
                "type": "string",
                "description": "Directory or file to search in, relative to the working "
                "directory. Omit to search the whole working directory.",
            },
            "pattern": {
                "type": "string",
                "description": "Only search files whose name matches this pattern, "
                "e.g. '*.py' or '*.md'. Omit to search all files.",
            },
        },
        "required": ["query"],
    }

    MAX_MATCHES = 100  # a common word must not flood the model's context
    MAX_LINE = 200  # minified files have kilometre-long lines
    MAX_FILE_SIZE = 1024 * 1024  # 1 MB: bigger files are logs, dumps, data

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root or Path.cwd()).resolve()

    def run(self, query: str, path: str = ".", pattern: str = "*") -> str:
        if not query.strip():
            raise ValueError("Query must not be empty.")
        target = safe_path(self.root, path)
        if not target.exists():
            raise ValueError(f"'{path}' does not exist.")
        files = [target] if target.is_file() else walk_files(target)

        needle = query.lower()
        matches: list[str] = []
        total = skipped = 0
        for file in files:
            rel = file.relative_to(self.root).as_posix()
            if not name_matches(rel, pattern):
                continue
            text = _read_text(file, self.MAX_FILE_SIZE)
            if text is None:
                skipped += 1
                continue
            for no, line in enumerate(text.splitlines(), 1):
                line = line.strip()
                at = line.lower().find(needle)
                if at >= 0:
                    total += 1
                    if len(matches) < self.MAX_MATCHES:
                        matches.append(f"{rel}:{no}: {_around(line, at, self.MAX_LINE)}")

        lines = matches or [f"No matches for '{query}' in '{path}'."]
        if total > len(matches):
            lines.append(
                f"... and {total - len(matches)} more matches (narrow the query, path or pattern)"
            )
        if skipped:
            lines.append(f"({skipped} binary or large files skipped)")
        return "\n".join(lines)


def _read_text(file: Path, max_size: int) -> str | None:
    """File contents as text, or None for binary / too large / unreadable files."""
    try:
        if file.stat().st_size > max_size:
            return None
        data = file.read_bytes()
    except OSError:
        return None
    if b"\0" in data[:8192]:  # the same heuristic git and grep use for "binary"
        return None
    return data.decode("utf-8", errors="replace")


def _around(line: str, at: int, limit: int) -> str:
    """Cuts a long line to `limit` chars around the match, so the match stays visible."""
    if len(line) <= limit:
        return line
    start = max(0, min(at - limit // 2, len(line) - limit))
    snippet = line[start : start + limit]
    return ("…" if start > 0 else "") + snippet + ("…" if start + limit < len(line) else "")
