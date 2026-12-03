"""--system-prompt option support for tooled-ai-agent.

--system-prompt accepts either the prompt text or a path to a prompt file.
If the option is set, it replaces [agent] system_prompt from config.toml,
and a description of the available tools is appended automatically.
If the option is not set, system_prompt from config.toml is used as is.
"""

import argparse
from pathlib import Path

DEFAULT_SYSTEM_PROMPT = "You are a helpful AI agent. Use the available tools when needed."

# Extensions that mark a value as a file path (so that a typo in a file name
# is not silently sent to the model as the prompt "prompts/reviwer.md").
PROMPT_FILE_SUFFIXES = (".md", ".txt", ".prompt")


def add_system_prompt_argument(parser: argparse.ArgumentParser) -> None:
    """Add the --system-prompt option to an existing argparse parser."""
    parser.add_argument(
        "--system-prompt",
        metavar="TEXT_OR_FILE",
        default=None,
        help="System prompt: text or a path to a file (.md, .txt, .prompt). "
             "Overrides [agent] system_prompt from config.toml.",
    )


def resolve_system_prompt(value: str | None) -> str:
    """Return the prompt text from the argument (text or file) or the default prompt."""
    if not value:
        return DEFAULT_SYSTEM_PROMPT

    path = Path(value).expanduser()
    if path.is_file():
        text = path.read_text(encoding="utf-8").strip()
        if not text:
            raise SystemExit(f"Error: system prompt file is empty: {path}")
        return text

    if value.lower().endswith(PROMPT_FILE_SUFFIXES):
        raise SystemExit(f"Error: system prompt file not found: {path}")

    return value.strip()


def build_system_prompt(value: str | None, tools) -> str:
    """Build the final system prompt: the user's prompt plus the list of tools.

    tools is an iterable of objects with .name and .description attributes.
    """
    prompt = resolve_system_prompt(value)
    tools = list(tools or [])
    if not tools:
        return prompt
    tool_lines = "\n".join(f"- {t.name}: {t.description}" for t in tools)
    return f"{prompt}\n\n## Available tools\n{tool_lines}"
