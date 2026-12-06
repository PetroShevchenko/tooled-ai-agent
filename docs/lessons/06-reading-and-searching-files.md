# Lesson 6. Reading and searching files

!!! abstract "Lesson goal"
    Give the agent four tools for working with project files:
    `list_files`, `read_file`, `find_files` and `search_files`. All of
    them only read, and none of them can leave the working directory.

![Reading a file](../assets/images/read-file-tool.png)

So far the agent can do arithmetic and tell the time. Ask it "How is this
project put together?" and it will answer, but from memory: it can't see
a single file. In this lesson the agent gets tools it will keep until the
end of the course. The Git assistant in lesson 15 will use them to read
code before changing it.

The code for this lesson is in `src/tooled_ai_agent/tools/`: one file per
tool plus a shared `sandbox.py`.

## 6.1 Why not a single shell command

We could give the model one `run_command` tool and let it call `ls`,
`cat` and `grep`. That tool is coming in
[lesson 8](08-running-commands-and-tests.md), with a confirmation for
every command. For reading files I wrote separate tools, for three
reasons. None of them changes anything on disk. Each one checks the path
before reading anything. And the size of the result is capped in code, so
one `cat` of a megabyte of logs can't flood the model's context.

| Tool | Like | Parameters | Returns |
|---|---|---|---|
| `list_files` | `ls` | `path` | one folder's contents, with file sizes |
| `read_file` | `cat -n` | `path`, `offset` | numbered lines, up to 200 per call |
| `find_files` | `find -name` | `pattern`, `path` | paths of files whose name matches |
| `search_files` | `grep -rn` | `query`, `path` | matching lines as `file:line: text` |

Only `read_file.path`, `find_files.pattern` and `search_files.query` are
required. The model may leave out the rest.

## 6.2 The sandbox: the working directory only

The model passes a path as a string, and that string can be anything:
`../../.ssh/id_rsa`, `/etc/passwd`. So every tool first runs the path
through `safe_path()` from `src/tooled_ai_agent/tools/sandbox.py`:

```python
def safe_path(root: Path, path: str) -> Path:
    """Turns a path from the model into an absolute path inside root.

    resolve() expands "..", and symlinks, so neither "../../etc"
    nor a link pointing outside can escape the sandbox.
    """
    root = root.resolve()
    full = (root / path).resolve()
    if not full.is_relative_to(root):
        raise ValueError(f"Access denied: '{path}' is outside the working directory.")
    return full
```

Two things do the work here. `resolve()` expands `..` and symbolic links
and returns the real path on disk. `is_relative_to()` then checks that
this path is still inside `root`. An absolute path like `/etc/passwd`
fails too: in Python `root / "/etc/passwd"` is just `/etc/passwd`, and
the check rejects it.

Checking the string before `resolve()`, say by looking for `..`, isn't
enough. I created a link called `etc-link` in the project root, pointing
to `/etc`. The string `etc-link/hostname` has nothing suspicious in it,
and yet:

```text
Access denied: 'etc-link/hostname' is outside the working directory.
```

Each tool stores the sandbox root (`root`) when it is created. That's
`Path.cwd()`, the folder you started `tooled` from. Start it from your
home folder and the whole home folder becomes the sandbox. So start the
agent from the project folder.

Here is what `qwen3:1.7b` did when I asked it to read `/etc/hostname`:

```text
❯ Прочитай файл /etc/hostname
  ⎿ read_file({'path': '/etc/hostname'}) → Execution error read_file: Access denied: '/etc/hostname' is outside the working directory.

● The file `/etc/hostname` is a system file and typically not accessible via standard
project directories. You need elevated permissions (e.g., sudo) to read system files.
Consider using `sudo` or checking your project's permissions.
```

The sandbox held, but the model decided it was a permissions problem and
suggested `sudo`. A check in code stops the tool. It doesn't control what
the model then tells the user. That's why the error text should name the
reason, "outside the working directory", rather than a bare "Access
denied".

## 6.3 What the agent doesn't need to see

The `.venv` folder of this project holds thousands of library files.
Searching it for `ToolRegistry` finds nothing useful and burns time and
tokens. So `sandbox.py` has a list of folders the tools skip:

```python
IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
}
```

`find_files` and `search_files` walk the folder tree with a shared
`walk_files()` function:

```python
def walk_files(directory: Path) -> Iterator[Path]:
    """All files under directory, sorted, skipping IGNORED_DIRS (like `find -type f`)."""
    for dirpath, dirnames, filenames in os.walk(directory):
        # prune in place, so os.walk never descends into .git, .venv, ...
        dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS)
        for name in sorted(filenames):
            yield Path(dirpath) / name
```

`dirnames[:] = …` changes the list in place. `os.walk` reads that same
list to decide where to go next, so it never enters `.venv` at all. With
`dirnames = …` the variable would simply point to a new list and
`os.walk` would walk everything. The `sorted` calls make the result the
same on Linux, macOS and Windows: `os.walk` returns files in whatever
order the file system gives them.

The list is incomplete, and my own project shows it. `.gitignore`
contains `site/`, where MkDocs builds the HTML of these docs. The tools
don't read `.gitignore`. When I ran the practice task,
`search_files("ToolRegistry")` returned 67 lines, and 28 of them came
from pages in `site/`. Then this lesson landed in `docs/`, mentioning
`ToolRegistry` many times, and MkDocs built it into `site/` as well. Now
there are 120 matches, and the first 100 lines are all documentation:
the limit from section 6.7 never gets as far as `src/` or `tests/`. Until
that's fixed, search the code with `path: "src"`. The fix is one of the
practice tasks.

## 6.4 `list_files`: what's in a folder

The simplest of the four. Folders come first and end with `/`, files show
their size, and the tool stops at 200 entries. This is what the model got
when it called `list_files({'path': '.'})` at the repository root:

```text
.github/
backups/
demo/
docs/
scripts/
site/
src/
tests/
.gitignore  (87 B)
colors.sh  (170 B)
env.ps1  (1.1 KB)
...
pyproject.toml  (988 B)
README.md  (11.4 KB)
```

(shortened)

`.git` and `.venv` aren't there. `site/` and `backups/` are: the same
`.gitignore` problem.

## 6.5 `read_file`: numbered lines, in pages

`read_file` returns a file the way `cat -n` shows it: line number, two
spaces, text. The numbers are there because `search_files` returns
`file:line`, and the model can then ask to read the file from exactly
that place.

The core of `run()` in `src/tooled_ai_agent/tools/read_file.py`:

```python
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
    ...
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
```

(shortened)

A few things to notice.

There are limits in three places: files up to 1 MB, up to 200 lines per
call, lines up to 500 characters. Minified JavaScript can be a single
line hundreds of kilobytes long, so line length gets a cap too.

The error text says what to do next: "is a directory: use list_files",
"larger than 1 MB: use search_files". The model reads these errors like
any other result (we saw that in [lesson 4](04-the-agent-loop.md)), so a
hint in an error works as an instruction.

A binary file is one with a NUL byte in its first 8 KB. Git does a
similar check on the first 8000 bytes. UTF-8 text never contains NUL
bytes, while images, archives and `.pyc` files almost always do:

```python
def is_binary(data: bytes) -> bool:
    """A NUL byte in the first 8 KB: the same heuristic git and grep use."""
    return b"\0" in data[:8192]
```

`errors="replace"` is for files in Windows-1251 or another legacy
encoding. Cyrillic text in such a file turns into `�`, but the tool
doesn't crash with `UnicodeDecodeError`, and the model can still read
the Latin parts.

Checking it by hand with `/run` (more on that in section 6.10):

```text
❯ /run --quiet read_file {"path": "pyproject.toml", "offset": 10}
  10  license = "MIT"
  11  authors = [{ name = "Petro Shevchenko" }]
  12  requires-python = ">=3.11"
...
❯ /run --quiet read_file {"path": "demo/demo.gif"}
Execution error read_file: 'demo/demo.gif' is a binary file.
```

(shortened)

## 6.6 `find_files`: files by name

`find_files` takes a pattern with `*` and `?`, as in a shell. The
matching is done by `name_matches()` in
`src/tooled_ai_agent/tools/find_files.py`:

```python
def name_matches(rel_path: str, pattern: str) -> bool:
    """'src/*.py' compares the whole path, '*.py' only the file name.

    Case-insensitive on every OS, so 'readme*' finds README.md on Linux too.
    """
    target = rel_path if "/" in pattern else rel_path.rsplit("/", 1)[-1]
    return fnmatchcase(target.lower(), pattern.lower())
```

Ignoring case is deliberate. Python's `fnmatch` ignores case on Windows
but not on Linux, so the same model asking the same question would get
different answers. Hence `fnmatchcase` and `.lower()` on both sides: the
same everywhere.

```text
❯ /run --quiet find_files {"pattern": "*sandbox*"}
src/tooled_ai_agent/tools/sandbox.py
```

A small model doesn't always get that the pattern is about file names.
When I asked `qwen3:1.7b` to explain how `tooled-ai-agent` works, it
called `find_files({'pattern': 'tooled-ai-agent'})` and got
`No files matching 'tooled-ai-agent' in '.'`. There's no file with that
name; it's the name of the project.

## 6.7 `search_files`: text inside files

`search_files` looks for plain text, not a regular expression, and
ignores case. Small models get regular expressions wrong: they forget to
escape `(` or `.`, and a search for `run(` fails with `re.error`. Plain
text has no such problem.

```text
❯ /run --quiet search_files {"query": "def safe_path"}
src/tooled_ai_agent/tools/sandbox.py:20: def safe_path(root: Path, path: str) -> Path:
(35 binary or large files skipped)
```

The `file:line: text` format is the same as `grep -rn`, which the model
has probably seen plenty of in training. Line 20 can go straight into
`read_file` as `offset`.

The limits are the same as in `read_file`, plus one of its own: at most
100 matches. Past that, the result ends with
`... and N more matches (narrow the query or the path)`. Long lines are
cut to 200 characters, but around the match, not from the start. My
first version cut from the start, and a test caught it right away: in a
line of 500 `x` characters followed by `needle`, the result didn't
contain `needle` at all.

## 6.8 The parameter I removed

At first `search_files` had a third parameter, `pattern`, to search only
`*.py` or `*.md` files. Here is what happened with `qwen3:1.7b` on this
lesson's practice task:

```text
❯ Знайди всі місця, де використовується ToolRegistry, і поясни, як влаштований tooled-ai-agent.
  ⎿ search_files({'query': 'ToolRegistry', 'path': '.', 'pattern': 'ToolRegistry'}) → No matches for 'ToolRegistry' in '.'.
  ⎿ list_files({'path': '.'}) → .github/ ...
```

(The question: "Find every place where ToolRegistry is used and explain
how tooled-ai-agent works.")

The model put the search word into both `query` and `pattern`. No file
is named `ToolRegistry`, so the filter let nothing through, and the tool
honestly said nothing was found. The model then looked at `list_files`
and made up a structure with `agent/`, `utils/` and `api/` folders that
don't exist. About `ToolRegistry` it said this might be "a different
project or a typo".

I changed two things at once. I added "Not the text to search for: that
goes in 'query'" to the parameter's description. And I made the message
specific: `No files named 'ToolRegistry' in '.', so nothing was
searched`, so the model could see the filter was to blame. It didn't
help: in three runs out of three the model passed
`pattern: 'ToolRegistry'` again. In one of them it called `search_files`
five times and never once without `pattern` (four times `ToolRegistry`,
once `config*`). That request cost 9,906 input tokens.

The bigger `qwen3:8b` (a profile with `ollama_chat/qwen3:latest`), with
the same tool, called `search_files({'query': 'ToolRegistry'})` without
`pattern` both times. So the problem was the model's size, not the code.
But this course is meant to work with `qwen3:1.7b` too, so I removed
`pattern` altogether. You can still search only the code with
`path: "src"`. After that, `qwen3:1.7b` found the matches on its first
`search_files` call in five runs out of five.

The takeaway is the same as in [lesson 5](05-your-first-tool.md): test a
tool on the model you'll actually use. And one more: a small model may
fill in any optional parameter, even when it isn't needed. If a tool can
do without a parameter, leave it out.

## 6.9 Tools give facts, not correct answers

Here is how `qwen3:1.7b` answered the same question with the final
version of `search_files`. The tool returned 67 lines of real matches,
and the answer included this (the model answered in Ukrainian; here are
the component names it listed):

```text
   - **Компоненти**:
     - **Manager**: ...
     - **Logger**: ...
     - **Interface**: ...
```

There are no `Manager`, `Logger` or `Interface` classes in the project.
`qwen3:8b` did much better, but still made things up: it wrote that
`cli.py` builds the registry with `MyTool()` (that line exists only in an
example in `README.md`) and that `ToolRegistry` can "remove" tools. The
class has no method for that.

Asked "What is the minimum Python version this project needs?",
`qwen3:1.7b` answered twice without calling a single tool, even when I
added "Look in the project files":

```text
● There is no function available in the provided tools to determine the minimum
Python version required for the project. You would need to check the project's
`setup.py` file ...
```

The answer is on line 12 of `pyproject.toml`: `requires-python = ">=3.11"`.
The system prompt is probably part of the problem: it only mentions the
calculator ("use the calculator tool for any calculations") and says
nothing about files. System prompts and agent profiles are coming in
[lesson 9](09-system-prompt-agent-profiles-and-memory.md).

## 6.10 Checking by hand: `/run`

You don't need a model to check a tool. The `/run` command calls it
through the same path the model uses, with the same sandbox. With
`--quiet` the result stays out of the conversation history.

Arguments are passed as JSON. If you get them wrong, `/run` says what's
wrong and shows the correct call. It builds the hint from the tool's
`parameters`, so new tools get it for free:

```text
❯ /run --quiet read_file
Missing required parameter: path
  Usage: /run read_file {"path": "<path>"}
  path (string, required)
    File relative to the working directory, e.g. 'pyproject.toml'.
  offset (integer, optional)
    Line number to start from, counted from 1. Omit to read from the beginning.
```

`/tools read_file` shows the same hint.

## 6.11 What four tools cost

In [lesson 5](05-your-first-tool.md) we saw that the agent sends every
tool's description with every request. Here are the input tokens for
"Привіт" ("Hi": one step, no tool calls) with `qwen3:1.7b`, adding the
tools one at a time:

| Tools | ↑ |
|---|---|
| `calculator`, `current_time` | 302 |
| + `list_files` | 400 |
| + `read_file` | 524 |
| + `find_files` | 674 |
| + `search_files` | 818 |

The four file tools add 516 tokens to every step. The results cost more
than that: the `ToolRegistry` question took about 4,500 input tokens, and
most of them were the 67 lines from `search_files`. This is where the
limits from sections 6.5–6.7 pay off.

## 6.12 Tests

The tool tests in `tests/test_tools.py` work on a temporary folder, not
on this repository. The `project` fixture builds a tiny project in
`tmp_path`, which `pytest` deletes after the test:

```python
@pytest.fixture
def project(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "main.py").write_text("print('hi')\n")
    (tmp_path / ".git").mkdir()
    (tmp_path / "README.md").write_text("x" * 2048)
    return tmp_path
```

Every tool takes the sandbox root in its constructor:
`ReadFileTool(project)`. So the tests don't depend on which folder
`pytest` was started from. Here are the `read_file` error checks,
including an escape from the sandbox:

```python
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
```

(shortened)

Running this lesson's tests:

```bash
pytest tests/test_tools.py -k "files or read_file or safe_path" -v
```

```text
tests/test_tools.py::test_list_files_lists_dirs_first_and_sizes PASSED   [ 11%]
tests/test_tools.py::test_list_files_errors PASSED                       [ 22%]
tests/test_tools.py::test_safe_path_blocks_escape PASSED                 [ 33%]
tests/test_tools.py::test_find_files_by_name_recursively PASSED          [ 44%]
tests/test_tools.py::test_find_files_limits_and_errors PASSED            [ 55%]
tests/test_tools.py::test_search_files_finds_lines PASSED                [ 66%]
tests/test_tools.py::test_search_files_skips_binary_and_limits PASSED    [ 77%]
tests/test_tools.py::test_read_file_numbers_lines_and_pages PASSED       [ 88%]
tests/test_tools.py::test_read_file_errors PASSED                        [100%]

======================= 9 passed, 7 deselected in 0.09s ========================
```

## 6.13 Practice

!!! example "Practice"
    1. Start `tooled` from the repository root and ask: "Find every place
       where `ToolRegistry` is used and explain how `tooled-ai-agent`
       works." Look at which tools the model called and how many input
       tokens (`↑`) it took. Find at least one claim in the answer that
       isn't in the tool results.
    2. Ask "What is the minimum Python version this project needs?". If
       the model doesn't call a tool, rephrase: "Read `pyproject.toml` and
       tell me…". Compare.
    3. Teach `walk_files()` to skip what `.gitignore` lists. Lines ending
       in `/` (folders) are enough to start with. Compare the output of
       `/run --quiet search_files {"query": "ToolRegistry"}` before and
       after: does it include files from `src/` now?
    4. Test the sandbox yourself: `ln -s /etc etc-link`, then
       `/run --quiet read_file {"path": "etc-link/hostname"}`. Remember
       to delete the link.
    5. Put the `pattern` parameter back into `search_files` and see
       whether the story from section 6.8 repeats on your model.

In the [next lesson](07-changing-files-safety-and-confirmation.md) the
agent learns to change files. A sandbox won't be enough there: a person
will confirm every write.

---

[← Back to the course plan](../index.md)
