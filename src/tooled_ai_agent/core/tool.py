"""Agent tool: base class, registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import Any

from ..colors import RESET, YELLOW


class Tool(ABC):
    """Base class for a tool.

    To add a new tool, inherit from this class and define:
      name        — the name visible to the model
      description — when and why it should be called (the model sees ONLY this)
      parameters  — JSON Schema for the arguments
      run()       — the actual logic; returns a string

    A tool that changes something (files, ...) also sets
      requires_confirmation = True
      preview()   — what run() would change (a diff), without changing it;
                    the user sees it and decides whether run() is called
    """

    name: str
    description: str
    parameters: dict[str, Any]
    requires_confirmation: bool = False

    @abstractmethod
    def run(self, **kwargs: Any) -> str: ...

    def preview(self, **kwargs: Any) -> str:
        """Describes the change run() would make. Raises the same errors as run()."""
        return ""

    def schema(self) -> dict[str, Any]:
        """Tool description in a format understood by an LLM (OpenAI tools)."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    """Stores tools and executes them by name."""

    def __init__(self, tools: list[Tool] | None = None) -> None:
        self._tools: dict[str, Tool] = {}
        for tool in tools or []:
            self.register(tool)

    def register(self, tool: Tool) -> None:
        if tool.name in self._tools:
            raise ValueError(f"{YELLOW}The tool '{tool.name}' is already registered{RESET}")
        self._tools[tool.name] = tool

    def __iter__(self) -> Iterator[Tool]:
        return iter(self._tools.values())

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def schemas(self) -> list[dict[str, Any]]:
        return [t.schema() for t in self._tools.values()]

    def execute(self, name: str, args: dict[str, Any]) -> str:
        tool = self._tools.get(name)
        if tool is None:
            return f"Error: unknown tool '{name}'"
        try:
            return tool.run(**args)
        except Exception as e:
            return error_text(name, e)


def error_text(name: str, error: Exception) -> str:
    """A tool error, returned to the model as plain text so it can correct itself.

    No colors here: the model reads this, not a person.
    """
    return f"Execution error {name}: {error}"
