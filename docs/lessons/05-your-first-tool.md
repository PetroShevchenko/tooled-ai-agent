# Lesson 5. Writing your first tool

!!! abstract "Lesson goal"
    Write your own tool, connect it to the agent and cover it with a test.
    Along the way, see why a tool's description matters more than its code.

![First Tool](../assets/images/first-tool.webp)

In [lesson 4](04-the-agent-loop.md) we saw a tool error go back to the
model. We also found that the model gets terminal color codes along with
the error text. We'll fix that in this lesson, but first we'll write a tool
the agent doesn't have yet: `unix_time`.

## 5.1 What Unix time is

Unix time is the number of seconds since January 1, 1970, 00:00:00 UTC.
That moment is called the Unix epoch. You can see the current value in a
Linux or macOS terminal:

```bash
date +%s
```

```text
1796307188
```

`date -u -d @…` turns the number back into a date (on macOS it's
`date -u -r …`):

```bash
date -u -d @1764763262
```

```text
Wed Dec  3 12:01:02 UTC 2025
```

Why store time as a number? Because it's the same in Kyiv and in Tokyo:
Unix time has no time zones. Two moments are easy to compare, and to get a
duration you just subtract one number from the other. That's why Unix time
shows up wherever a program records time, not a person:

- git stores the time of every commit as Unix time plus a time zone
  offset. In this repository, `git log -1 --format='%at %ad'` for the
  lesson 4 commit prints `1796304218 Thu Dec 3 15:23:38 2026 +0200`;
- file modification time: `stat -c %Y file` on Linux,
  `os.stat(...).st_mtime` in Python;
- in Python, `time.time()` returns Unix time with a fractional part;
- in APIs and tokens: for example, the `X-RateLimit-Reset` header in the
  GitHub API or the `exp` field in JWT tokens;
- in the logs of many servers and programs.

Two traps you may run into. JavaScript (`Date.now()`) and some APIs count
milliseconds, not seconds, so their number has 13 digits instead of 10.
And a signed 32-bit integer can hold Unix time only up to January 19, 2038,
03:14:07 UTC. Old programs that store time that way will break after that
date. This is the "year 2038 problem".

## 5.2 Why the agent might need this tool

For a person, turning `1764763262` into a date takes a second in the
terminal. The model sees the number as a few tokens and does the math "in
its head", and we already know how that goes. I asked `qwen3:1.7b` three
questions without the `unix_time` tool, in the `local` profile (with
thinking) and with `think = false`:

| Question | Correct | `local` | `think = false` |
|---|---|---|---|
| Convert Unix time 1764763262 to a UTC date and time. | 2025-12-03 12:01:02 | December 13, 2023, 15:36:02 | called `current_time` and returned the current time |
| What Unix timestamp corresponds to 24 August 2026, 09:00 UTC? | 1787562000 | no number, only "1970-01-01 00:00:00 UTC plus 56 years, 8 months, 24 days, and 9 hours" | 1728563200 |
| What day of the week was 15 March 2026? | Sunday | Tuesday | no answer: "Let me calculate that for you." and stopped |

With `think = false` I ran every question twice. The answers sometimes
differed (the second run gave `1728768600` for the timestamp), but none
was correct. The model with thinking spent 3415 output tokens on the first
question. On the second one it tried the calculator three times with
`2026-08-24 09:00` and got "leading zeros in decimal integer literals are
not permitted" each time. It took four steps and 5371 input tokens to
produce a formula instead of a number.

When the agent reads logs or git history (lessons 6–8 and 15), it will run
into numbers like these. That's where `unix_time` comes in handy. But it
isn't in the course code: you'll write this tool yourself, and section 5.6
shows why it didn't become part of the agent.

## 5.3 How `current_time` is built

Let's start with a ready-made tool. Here's
`src/tooled_ai_agent/tools/current_time.py` in full:

```python
"""Tool: current date and time."""

from datetime import datetime
from zoneinfo import ZoneInfo

from ..core.tool import Tool


class CurrentTimeTool(Tool):
    name = "current_time"
    description = (
        "Returns the current date and time. "
        "Use it whenever the answer depends on today's date or the current time."
    )
    parameters = {
        "type": "object",
        "properties": {
            "timezone": {
                "type": "string",
                "description": "IANA time zone, e.g. 'Europe/Kyiv' or 'Asia/Tokyo'. "
                "Omit to use the local time of this computer.",
            }
        },
        "required": [],
    }

    def run(self, timezone: str | None = None) -> str:
        now = datetime.now(ZoneInfo(timezone)) if timezone else datetime.now().astimezone()
        return now.strftime("%Y-%m-%d %H:%M:%S %Z (%A)")
```

These are the four parts we went through in
[lesson 3](03-tools-tool-calling.md): `name`, `description`, `parameters`
and the `run()` method. Note two details. The second sentence of
`description` tells the model when to call the tool. And `run()` returns
one short line, such as `2026-12-03 14:41:51 EET (Thursday)`, with the day
of the week already in it. The model doesn't have to work it out.

## 5.4 Writing `unix_time`

The tool has to do two conversions: number → date and date → number. We
could make two tools, but every description costs tokens in every request
(section 5.6), so we'll make one tool with two optional parameters. Create
`src/tooled_ai_agent/tools/unix_time.py`:

```python
from datetime import UTC, datetime

from ..core.tool import Tool


class UnixTimeTool(Tool):
    name = "unix_time"
    description = (
        "Converts a Unix timestamp to a date or a date to a Unix timestamp. "
        "Pass exactly one of 'timestamp' or 'date'. The result always has the timestamp, "
        "the UTC date and the weekday. Use it for any timestamp conversion and to find "
        "the weekday of a date; do not calculate these yourself. "
        "For the current date and time use current_time instead."
    )
    parameters = {
        "type": "object",
        "properties": {
            "timestamp": {
                "type": "integer",
                "description": "Seconds since 1970-01-01 00:00 UTC, e.g. 1764763262",
            },
            "date": {
                "type": "string",
                "description": "ISO 8601 date, e.g. '2026-08-24T09:00' or "
                "'2026-08-24T09:00+03:00'. Without a time zone it is treated as UTC.",
            },
        },
        "required": [],
    }

    def run(self, timestamp: int | None = None, date: str | None = None) -> str:
        if (timestamp is None) == (date is None):
            raise ValueError("pass exactly one of 'timestamp' or 'date'")
        if timestamp is not None:
            dt = datetime.fromtimestamp(int(timestamp), UTC)
        else:
            dt = datetime.fromisoformat(date)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=UTC)
        dt = dt.astimezone(UTC)
        # The same answer in both directions: "1787562000 = 2026-08-24 09:00:00 UTC (Monday)"
        return f"{int(dt.timestamp())} = {dt:%Y-%m-%d %H:%M:%S} UTC ({dt:%A})"
```

A few things to notice:

- `"required": []` means both parameters are optional. JSON Schema has no
  simple way to say "exactly one of the two", so we say it in words in
  `description` and check it in `run()`.
- If there are no parameters or two of them, `run()` raises `ValueError`.
  There's no need to catch it: the registry turns the exception into text
  and returns it to the model, as in [lesson 4](04-the-agent-loop.md).
- The result is the same in both directions:
  `1787562000 = 2026-08-24 09:00:00 UTC (Monday)`. In my first version,
  the date → number direction returned just the number. The model got the
  right timestamp and then made up the weekday anyway. Now everything it
  needs is in one line.

To make the tool importable, add it to
`src/tooled_ai_agent/tools/__init__.py`:

```python
from .unix_time import UnixTimeTool
```

and register it in `src/tooled_ai_agent/cli.py`:

```python
tools = ToolRegistry([CalculatorTool(), CurrentTimeTool(), UnixTimeTool()])
```

Restart `tooled` and check `/tools`:

```text
  calculator    Calculates an arithmetic expression.
  current_time  Returns the current date and time.
  unix_time     Converts a Unix timestamp to a date or a date to a Unix timestamp.
Details: /tools <name>
```

## 5.5 Why the description matters more than the code

The model never sees the code of `run()`. All it knows about a tool is
what's in `name`, `description` and `parameters`. To check how much that
matters, I replaced the description with a short `"Converts Unix time."`
and asked the same three questions with `think = false`:

```text
❯ Convert Unix time 1764763262 to a UTC date and time.
  ⎿ unix_time({'date': '2026-08-24T09:00'}) → 1787562000 = 2026-08-24 09:00:00 UTC (Monday)

● The Unix time 1764763262 corresponds to the UTC date and time of **2026-08-24 09:00:00**.
```

The model called the tool, but instead of its own number it passed the
date from the example in the `date` parameter description. Then it
faithfully repeated the result. The tool worked correctly, and the answer
was still wrong. It did this in both runs. For the weekday question, the
model with the short description didn't call the tool at all: once it
answered "Wednesday", once it said the date wasn't available.

With the full description, the model got the first question right, though
not on the first try:

```text
  ⎿ unix_time({'date': 'date', 'timestamp': 1764763262}) → Execution error unix_time: pass exactly one of 'timestamp' or 'date'
  ⎿ unix_time({'timestamp': 1764763262}) → 1764763262 = 2025-12-03 12:01:02 UTC (Wednesday)

● The Unix time 1764763262 corresponds to the UTC date and time of December 3, 2025, at 12:01:02.
```

It sent both parameters, got the error from `run()` and fixed the call
on the next step. That's the loop from lesson 4 at work.

To be honest, the full description didn't help everywhere. Here's what
else happened in the same runs:

- In one of two runs of the second question, the model passed
  `{'timestamp': 'date', 'date': '2026-08-24T09:00'}`, got the error and,
  instead of trying again, answered `1764763262`. That's the number from
  the example in the description again.
- The `local` profile passed `{'timestamp': 1764763262, 'date': 'ISO 8601
  date'}` for the first question, copying words straight from the
  parameter description. It got the error, fixed the call and answered
  correctly.
- For the weekday, the model with `think = false` called `current_time`
  in both runs and answered "Thursday", even though the description says
  "For the current date and time use current_time instead". The `local`
  profile called `unix_time` and answered "Sunday", correctly. In a run
  with Ukrainian questions, the same profile replied that "the tools don't
  include a function to determine the day of the week" and guessed wrong.

What this means for your own tools:

1. Say in the description **when** to call the tool and when **not** to
   ("For the current date and time use current_time instead").
2. A small model may take the examples in parameter descriptions as real
   arguments. Pick examples that don't look like data from a typical
   request.
3. Return everything from the tool that the model would otherwise try to
   guess.
4. A small model makes mistakes even with a good description. The
   description improves the odds but guarantees nothing, so test your
   tools on the model you'll actually use.

## 5.6 Every tool costs tokens

The agent sends the tool descriptions with every request, on every step of
the loop, even when the tool isn't needed. Here are the input tokens of the
first step for the same questions:

| Tool set | ↑ on the first step |
|---|---|
| `calculator`, `current_time` | 286–299 |
| + `unix_time` with the short description | 437–444 |
| + `unix_time` with the full description | 499–512 |

The full `unix_time` description adds about 210 tokens to every step. The
agent answers a question in two or three steps, and a conversation has many
questions. That's why `unix_time` isn't in the course code: it's of
little use for working with code, and we'd pay for it in every request.
After the lesson, keep it in your copy or remove it from `ToolRegistry`. In [lesson 9](09-system-prompt-agent-profiles-and-memory.md) we'll
build agent profiles, and each profile will have only the tools it needs.

## 5.7 The result is read by the model, not a person

Now back to the colors from lesson 4. The registry wrapped the error text in
`RED` and `RESET`, and the model got `\u001b[31mExecution error …\u001b[0m`.
The same codes also ended up in the saved `.md` conversations. The fix in
`src/tooled_ai_agent/core/tool.py` is simple: the registry returns plain
text.

```python
def execute(self, name: str, args: dict[str, Any]) -> str:
    tool = self._tools.get(name)
    if tool is None:
        return f"Error: unknown tool '{name}'"
    try:
        return tool.run(**args)
    except Exception as e:
        # We return the error to the model as plain text so it can correct itself.
        # No colors here: the model reads this, not a person.
        return f"Execution error {name}: {e}"
```

The same goes for `Agent._handle_tool_call()` with arguments that aren't
valid JSON. Color is left only where a person sees the text: the `⎿ …` line
in the terminal now highlights errors in red by itself.

```python
color = RED if result.startswith(("Error", "Execution error")) else GRAY
print(f"  {GRAY}⎿ {name}({args}) →{RESET} {color}{result}{RESET}")
```

A rule for any tool: the result is short plain text with everything the
model needs and nothing more. No colors, no tables meant for human eyes, no
whole API response when you only need one number from it. Every character
of the result becomes input tokens on all the following steps.

## 5.8 Testing with `pytest`

You don't need a model to check a tool: `run()` is an ordinary Python
method. Add `UnixTimeTool` to the import at the top of
`tests/test_tools.py`:

```python
from tooled_ai_agent.tools import CalculatorTool, CurrentTimeTool, UnixTimeTool
```

and add three tests at the end of the file:

```python
def test_unix_time_from_timestamp():
    assert UnixTimeTool().run(timestamp=1764763262) == (
        "1764763262 = 2025-12-03 12:01:02 UTC (Wednesday)"
    )


def test_unix_time_from_date():
    tool = UnixTimeTool()
    expected = "1787562000 = 2026-08-24 09:00:00 UTC (Monday)"
    assert tool.run(date="2026-08-24T09:00") == expected  # no time zone -> UTC
    assert tool.run(date="2026-08-24T12:00+03:00") == expected


def test_unix_time_needs_exactly_one_argument():
    tool = UnixTimeTool()
    with pytest.raises(ValueError):
        tool.run()
    with pytest.raises(ValueError):
        tool.run(timestamp=0, date="1970-01-01")
```

The second test checks that a date with a `+03:00` offset gives the same
number as the UTC date three hours earlier. That's exactly the kind of place
where it's easy to slip. To run them (output shortened):

```bash
pytest tests/test_tools.py -k unix -v
```

```text
tests/test_tools.py::test_unix_time_from_timestamp PASSED                [ 33%]
tests/test_tools.py::test_unix_time_from_date PASSED                     [ 66%]
tests/test_tools.py::test_unix_time_needs_exactly_one_argument PASSED    [100%]

======================= 3 passed, 7 deselected in 0.02s ========================
```

The easiest way to get expected values is `date -u -d @…` from section 5.1,
not the model's answer.

## 5.9 Practice

1. If you haven't done it in section 5.4 yet, write `unix_time`, register
   it in `cli.py` and ask the agent the three questions from section 5.2. Compare the answers with the table.
2. Replace `description` with `"Converts Unix time."`, restart the agent
   and repeat. Check in `/debug` which arguments the model passes. Compare
   `↑` on the first step with the full description.
3. Write your own tool:
    - `exchange_rate`: an exchange rate from the open National Bank of
      Ukraine API,
      `https://bank.gov.ua/NBUStatService/v1/statdirectory/exchange?valcode=USD&json`;
    - or `get_weather`: the current temperature from Open-Meteo,
      `https://api.open-meteo.com/v1/forecast?latitude=50.45&longitude=30.52&current=temperature_2m`.

    The API returns JSON with several fields. Think about which short line
    to return to the model, and what happens if the network is down.
4. Write a test for your tool. Hint: the test shouldn't go to the internet,
   so move parsing of the API response into a separate function and test it
   on a saved JSON sample.

In the [next lesson](06-reading-and-searching-files.md) the agent gets tools
that will stay with it until the end of the course: reading files and
searching the project.

---

[← Back to the course plan](../index.md)
