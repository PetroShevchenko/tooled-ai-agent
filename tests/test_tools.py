import re

import pytest

from tooled_ai_agent.core.tool import Tool, ToolRegistry
from tooled_ai_agent.tools import (
    CalculatorTool,
    CurrentTimeTool,
    FindFilesTool,
    ListFilesTool,
)
from tooled_ai_agent.tools.sandbox import safe_path


def test_calculator_arithmetic():
    calc = CalculatorTool()
    assert calc.run("(12.5 + 7) * 3 / 2") == "29.25"
    assert calc.run("2 ** 100") == str(2**100)
    assert calc.run("-5 % 3") == "1"


def test_calculator_rejects_code():
    with pytest.raises(ValueError):
        CalculatorTool().run("__import__('os').getcwd()")


def test_current_time_format():
    # "2026-11-25 21:42:00 EET (Wednesday)"
    assert re.fullmatch(
        r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} \S+ \(\w+\)", CurrentTimeTool().run("Europe/Kyiv")
    )


def test_registry_executes_and_reports_errors():
    reg = ToolRegistry([CalculatorTool()])
    assert reg.execute("calculator", {"expression": "1 + 1"}) == "2"
    assert "unknown tool" in reg.execute("nope", {})
    assert "Execution error" in reg.execute("calculator", {"expression": "x"})
    # the model reads these messages: no terminal color codes
    assert "\x1b" not in reg.execute("nope", {})
    assert "\x1b" not in reg.execute("calculator", {"expression": "x"})


def test_registry_rejects_duplicates():
    with pytest.raises(ValueError):
        ToolRegistry([CalculatorTool(), CalculatorTool()])


def test_schema_format():
    schema = CalculatorTool().schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "calculator"
    assert issubclass(CalculatorTool, Tool)


def test_tools_command_lists_and_describes(capsys):
    from tooled_ai_agent.commands import show_tools

    reg = ToolRegistry([CalculatorTool(), CurrentTimeTool()])
    assert [t.name for t in reg] == ["calculator", "current_time"]

    show_tools(reg)
    out = capsys.readouterr().out
    assert "calculator" in out and "current_time" in out

    show_tools(reg, "current_time")
    out = capsys.readouterr().out
    assert "timezone" in out and "optional" in out

    show_tools(reg, "nope")
    assert "Unknown tool" in capsys.readouterr().out


@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / "README.md").write_text("x" * 2048)
    return tmp_path


def test_list_files_lists_dirs_first_and_sizes(project):
    out = ListFilesTool(project).run()
    assert out.splitlines() == ["src/", "README.md  (2.0 KB)"]  # .git is hidden
    assert ListFilesTool(project).run("src") == "main.py  (12 B)"


def test_list_files_errors(project):
    tool = ListFilesTool(project)
    with pytest.raises(ValueError, match="does not exist"):
        tool.run("nope")
    with pytest.raises(ValueError, match="not a directory"):
        tool.run("README.md")


def test_safe_path_blocks_escape(project):
    assert safe_path(project, "src/../src") == (project / "src").resolve()
    with pytest.raises(ValueError, match="outside"):
        safe_path(project, "..")
    with pytest.raises(ValueError, match="outside"):
        safe_path(project, "/etc")
    with pytest.raises(ValueError, match="outside"):
        ListFilesTool(project).run("../..")


def test_find_files_by_name_recursively(project):
    (project / "src" / "pkg").mkdir()
    (project / "src" / "pkg" / "util.py").write_text("")
    (project / ".git" / "hook.py").write_text("")  # ignored folder
    tool = FindFilesTool(project)
    assert tool.run("*.py").splitlines() == ["src/main.py", "src/pkg/util.py"]
    assert tool.run("readme*") == "README.md"  # case-insensitive
    assert tool.run("*.py", path="src/pkg") == "src/pkg/util.py"
    assert tool.run("src/*/*.py") == "src/pkg/util.py"  # '/' matches the path
    assert "No files matching" in tool.run("*.rs")


def test_find_files_limits_and_errors(project):
    for i in range(FindFilesTool.MAX_RESULTS + 5):
        (project / f"f{i}.txt").write_text("")
    out = FindFilesTool(project).run("*.txt").splitlines()
    assert len(out) == FindFilesTool.MAX_RESULTS + 1
    assert out[-1].startswith("... and 5 more")

    tool = FindFilesTool(project)
    with pytest.raises(ValueError, match="empty"):
        tool.run("  ")
    with pytest.raises(ValueError, match="does not exist"):
        tool.run("*", path="nope")
    with pytest.raises(ValueError, match="outside"):
        tool.run("*", path="..")
