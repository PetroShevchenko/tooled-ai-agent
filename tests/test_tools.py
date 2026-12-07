import re

import pytest

from tooled_ai_agent.core.tool import Tool, ToolRegistry
from tooled_ai_agent.tools import (
    CalculatorTool,
    CurrentTimeTool,
    EditFileTool,
    FindFilesTool,
    ListFilesTool,
    ReadFileTool,
    SearchFilesTool,
    WriteFileTool,
)
from tooled_ai_agent.tools.diff import diff_stats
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


def test_search_files_finds_lines(project):
    (project / "src" / "util.py").write_text("import os\n\ndef helper():\n    return 'Hi'\n")
    (project / "notes.md").write_text("say hi\n")
    (project / ".git" / "config").write_text("hi\n")  # ignored folder
    tool = SearchFilesTool(project)
    assert tool.run("hi").splitlines() == [
        "notes.md:1: say hi",
        "src/main.py:1: print('hi')",
        "src/util.py:4: return 'Hi'",  # case-insensitive, stripped
    ]
    assert tool.run("hi", path="notes.md") == "notes.md:1: say hi"
    assert tool.run("def", path="src/util.py") == "src/util.py:3: def helper():"
    assert tool.run("nothing here") == "No matches for 'nothing here' in '.'."


def test_search_files_skips_binary_and_limits(project):
    (project / "image.png").write_bytes(b"\x89PNG\0hi")
    (project / "big.txt").write_text("hi\n" * 300)
    tool = SearchFilesTool(project)
    out = tool.run("hi").splitlines()
    assert len(out) == SearchFilesTool.MAX_MATCHES + 2
    assert out[-2].startswith("... and 201 more matches")  # 300 + main.py - 100 shown
    assert out[-1] == "(1 binary or large files skipped)"
    (project / "long.txt").write_text("x" * 500 + "needle" + "y" * 500)
    line = tool.run("needle").splitlines()[0]
    assert "needle" in line and line.startswith("long.txt:1: …") and line.endswith("…")
    assert len(line) < 250

    with pytest.raises(ValueError, match="empty"):
        tool.run(" ")
    with pytest.raises(ValueError, match="outside"):
        tool.run("hi", path="..")


def test_read_file_numbers_lines_and_pages(project):
    tool = ReadFileTool(project)
    assert tool.run("src/main.py") == "   1  print('hi')"
    (project / "long.txt").write_text("".join(f"line {i}\n" for i in range(1, 251)))
    first = tool.run("long.txt").splitlines()
    assert first[0] == "   1  line 1"
    assert first[-1] == "... lines 201-250 not shown: call again with offset=201"
    rest = tool.run("long.txt", offset=201).splitlines()
    assert rest[0] == " 201  line 201" and rest[-1] == " 250  line 250"


def test_read_file_errors(project):
    tool = ReadFileTool(project)
    (project / "image.png").write_bytes(b"\x89PNG\0")
    for path, message in [
        ("nope.txt", "does not exist"),
        ("src", "is a directory"),
        ("image.png", "binary"),
        ("../secret.txt", "outside"),
    ]:
        with pytest.raises(ValueError, match=message):
            tool.run(path)
    with pytest.raises(ValueError, match="only 1 lines"):
        tool.run("src/main.py", offset=5)


def test_write_file_creates_and_overwrites(project):
    tool = WriteFileTool(project)
    assert (
        tool.run("docs/notes/todo.md", "a\nb\n") == "Created 'docs/notes/todo.md' (2 lines, 4 B)."
    )
    assert (project / "docs/notes/todo.md").read_text() == "a\nb\n"
    assert tool.run("src/main.py", "print('привіт')") == "Overwrote 'src/main.py' (1 lines, 21 B)."
    assert (project / "src/main.py").read_bytes().decode() == "print('привіт')"


def test_write_file_errors(project):
    tool = WriteFileTool(project)
    for path, message in [
        ("src", "is a directory"),
        (".", "is a directory"),
        ("../x.txt", "outside"),
    ]:
        with pytest.raises(ValueError, match=message):
            tool.run(path, "x")


def test_edit_file_replaces_unique_fragment(project):
    tool = EditFileTool(project)
    (project / "app.py").write_text("a = 1\nb = 2\nc = 3\n")
    assert tool.run("app.py", "b = 2\n", "b = 20\nd = 4\n") == (
        "Edited 'app.py': replaced 1 lines at line 2 with 2 lines."
    )
    assert (project / "app.py").read_text() == "a = 1\nb = 20\nd = 4\nc = 3\n"
    tool.run("app.py", "d = 4\n", "")  # empty new_text deletes
    assert (project / "app.py").read_text() == "a = 1\nb = 20\nc = 3\n"


def test_edit_file_keeps_crlf(project):
    (project / "win.txt").write_bytes(b"one\r\ntwo\r\n")
    EditFileTool(project).run("win.txt", "one\ntwo", "1\n2")
    assert (project / "win.txt").read_bytes() == b"1\r\n2\r\n"


def test_edit_file_errors(project):
    tool = EditFileTool(project)
    (project / "dup.txt").write_text("x\nx\n")
    (project / "image.png").write_bytes(b"\x89PNG\0")
    (project / "latin1.txt").write_bytes(b"caf\xe9")
    for path, old, message in [
        ("nope.txt", "x", "does not exist"),
        ("src", "x", "is a directory"),
        ("image.png", "x", "binary"),
        ("latin1.txt", "caf", "not UTF-8"),
        ("../secret.txt", "x", "outside"),
        ("dup.txt", "", "empty"),
        ("dup.txt", "y", "not found"),
        ("dup.txt", "x", "occurs 2 times"),
    ]:
        with pytest.raises(ValueError, match=message):
            tool.run(path, old, "z")
    with pytest.raises(ValueError, match="the same"):
        tool.run("dup.txt", "x", "x")


def test_write_file_preview_is_a_diff_and_changes_nothing(project):
    tool = WriteFileTool(project)
    assert tool.requires_confirmation
    new = tool.preview("new.txt", "hello\n")
    assert new.splitlines() == ["--- /dev/null", "+++ b/new.txt", "@@ -0,0 +1 @@", "+hello"]
    assert not (project / "new.txt").exists()
    diff = tool.preview("src/main.py", "print('bye')\n")
    assert "-print('hi')" in diff and "+print('bye')" in diff
    assert (project / "src/main.py").read_text() == "print('hi')\n"
    (project / "image.png").write_bytes(b"\x89PNG\0")
    with pytest.raises(ValueError, match="binary"):
        tool.preview("image.png", "x")


def test_edit_file_preview_matches_run(project):
    tool = EditFileTool(project)
    assert tool.requires_confirmation
    diff = tool.preview("src/main.py", "'hi'", "'bye'")
    assert diff_stats(diff) == (1, 1)
    assert (project / "src/main.py").read_text() == "print('hi')\n"  # untouched
    with pytest.raises(ValueError, match="not found"):
        tool.preview("src/main.py", "nope", "x")  # errors come before the question
