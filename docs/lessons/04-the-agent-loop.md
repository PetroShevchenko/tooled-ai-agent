# Lesson 4. The agent loop

!!! abstract "Lesson goal"
    Take apart the "model → tool → model" loop in the `run()` method
    and see how it behaves when a task takes more than one step.

![Agent Loop](../assets/images/agent-loop.webp)

In [lesson 3](03-tools-tool-calling.md) the agent called the model twice:
first the model asked for the calculator, then it wrote the answer. But
nobody knows in advance how many tools the model will ask for, not even
the model. So the agent doesn't call the model "twice". It runs a loop
until the model replies with text.

## 4.1 The `run()` method

The whole loop fits in one method in `src/tooled_ai_agent/core/agent.py`:

```python
def run(self, task: str) -> str:
    """Performs a single user task and returns the final response."""
    self.last_tokens = {"in": 0, "out": 0}
    start = len(self.messages)  # remember history state
    self.messages.append({"role": "user", "content": task})

    try:
        for step in range(1, self.config.agent.max_steps + 1):
            msg = self._call_llm(step)
            # We must save the model's response in the history.
            self.messages.append(msg.model_dump(exclude_none=True))

            if not msg.tool_calls:
                return msg.content or ""

            for call in msg.tool_calls:
                self._handle_tool_call(step, call)

        return f"{RED}Stopped: step limit exceeded.{RESET}"
    except BaseException:
        del self.messages[start:]  # remove not finished exchange
        raise
```

One pass through the loop is one **step**: the agent sends the model the
whole history and gets one message back. Then there are only two options.

1. The message has no `tool_calls`. That's the final answer, and `run()`
   returns its text.
2. The message has `tool_calls`. The agent runs each call, appends the
   results to the history, and the next step begins.

The model's reply goes into the history either way. Without it, on the
next step the model would see a tool result but not its own request that
the result answers.

The loop is a `for` over a `range`, not a `while True`. A small model
sometimes calls the same tool over and over, and without a limit the
agent would keep burning tokens until you hit `Ctrl+C`. We'll get to the
limit in section 4.5.

## 4.2 A task that takes several steps

I gave the agent with `qwen3:1.7b` (the `local` profile from lesson 1)
this task:

```text
Calculate 15% of 2400, then add 120 to the result and divide everything by 3.
```

Here's what showed up in the terminal:

```text
  ⎿ calculator({'expression': '(15% of 2400 + 120) / 3'}) → Execution error calculator: invalid syntax. Perhaps you forgot a comma? (<unknown>, line 1)
  ⎿ calculator({'expression': '(2400 * 0.15 + 120) / 3'}) → 160

● The final result of the calculation is **160**. Here's the breakdown:

  1. **15% of 2400** = $ 2400 \times 0.15 = 360 $
  2. **Add 120** = $ 360 + 120 = 480 $
  3. **Divide by 3** = $ 480 \div 3 = 160 $

  ✅ **Answer:** 160
  ↑ 2,100 ↓ 1,043 tokens
```

The model tried to do it all in one expression and wrote `15% of 2400`,
the way a person would. That's a syntax error in Python, so the calculator
failed. The agent didn't stop there: the error text went back to the
model, and on the second step it rewrote the expression with `0.15`. The
third step produced the text answer.

| Step | What the agent sent | What the model returned |
|---|---|---|
| 1 | `system`, `user` | a `calculator` call with `15% of` |
| 2 | + model reply, + `tool` with the error | a `calculator` call with `0.15` |
| 3 | + model reply, + `tool` with `160` | the text answer |

The error reached the model thanks to `ToolRegistry.execute()` in
`src/tooled_ai_agent/core/tool.py`:

```python
try:
    return tool.run(**args)
except Exception as e:
    # We return the error to the model as text—it will attempt to correct itself.
    return f"{RED}Execution error {name}: {e}{RESET}"
```

The exception never leaves the registry. To the loop, a tool error looks
just like a normal result: it's a string with different text in it. The
registry handles an unknown tool name the same way, and so does
`_handle_tool_call()` with arguments that aren't valid JSON.

!!! warning "Colors for the model"
    Look at the `tool` message with the error in `/debug`. Its `content`
    starts with `\u001b[31m`, the escape code for red from `RED`. The model
    gets it along with the text, though it has no use for colors. We'll fix
    this in [lesson 5](05-your-first-tool.md), when we talk about the fact
    that tool results are read by the model, not by a person.

## 4.3 Several calls in one step

The model can ask for several tools in one message. `qwen3:1.7b` handled
"What time is it in Kyiv, and what is 17 * 23?" in two steps:

```text
  ⎿ current_time({'timezone': 'Europe/Kyiv'}) → 2026-12-03 14:59:02 EET (Thursday)
  ⎿ calculator({'expression': '(17 * 23)'}) → 391

● The current time in Kyiv is **14:59 EET on December 3, 2026**.
  The result of $17 \times 23$ is **391**.
```

On the first step the model returned one `tool_calls` with two items.
The agent ran both, one after the other, and appended two `tool` messages
to the history. On the second step the model got five messages: `system`,
`user`, its own reply with two calls, and the two results.

How does the model know which result belongs to which call? By
`tool_call_id`. Every call has its own `id`, and the agent copies it into
the `tool_call_id` of the matching result (we saw this in
[lesson 3](03-tools-tool-calling.md)). The order of the `tool` messages
doesn't matter here.

This time the model got the date right. When I asked the same question in
Ukrainian, the tool returned December 3 and the model wrote "March 3". In
lesson 2 the same model mixed up the day of the week. A small model can
get correct data and still get it wrong when it retells it.

## 4.4 Why tokens grow with every step

The model doesn't remember earlier steps (that was in
[lesson 2](02-how-the-agent-talks-to-the-model.md#the-model-remembers-nothing)).
On every step the agent sends it the whole history from the start, plus
the tool descriptions. Here are the input tokens for each step of the
task from section 4.2:

| Step | Messages in history | ↑ input tokens |
|---|---|---|
| 1 | 2 | 298 |
| 2 | 4 | 774 |
| 3 | 6 | 1028 |

That adds up to 2100, the number the agent printed after the answer. The
task itself is a couple of dozen tokens. The rest is the system prompt,
the tool descriptions and repeats of history that was already sent. The
failed attempt with `15% of` cost tokens twice: once when the model
generated it, and again each time the agent sent it back on later steps.

The next question in the same conversation starts with all of that
history. If the new question has nothing to do with the previous one, type
`/reset`: the first step will cost a few hundred tokens again, not a few
thousand.

## 4.5 The `max_steps` limit

The limit lives in `config.toml`:

```toml
[agent]
max_steps = 10                        # safeguard against an infinite loop
```

If the model hasn't replied with text within `max_steps` steps, the loop
ends and `run()` returns `Stopped: step limit exceeded.` Let's see what
happens with `max_steps = 1`. I asked two questions in a row:

```text
❯ What is 2400 * 0.15?
  ⎿ calculator({'expression': '(2400 * 0.15)'}) → 360

● Stopped: step limit exceeded.

❯ Now divide that by 3
  ⎿ calculator({'expression': '360 / 3'}) → 120

● Stopped: step limit exceeded.
```

On the first step the model asked for the calculator, the agent ran it,
and that used up the limit. The result `360` is in the history, but
there's no way to show it to the model: that would take a second step.

The second question is more interesting. The model wrote `360 / 3`, so it
saw the result of the earlier call. After the limit the history stays
valid: every call has its result, and the conversation can go on.
`Ctrl+C` or an error work differently: the `except BaseException` block
removes the whole unfinished exchange from the history.

What value should you use? For the calculator and the clock, 3–4 steps are
enough. In later lessons the agent will read files and run tests, and
10 steps is normal there. The limit shouldn't get in the way of ordinary
tasks. It's there for the case when the model gets stuck in a loop.

## 4.6 Practice

1. Turn on `/debug on` and give the agent a task that needs at least three
   steps. For example: "Calculate 15% of 2400, then add 120 to the result
   and divide everything by 3. Do each operation with a separate
   calculator call."
2. Follow the `→ request (step N)` blocks and watch the `messages` list
   grow. For each `tool_call_id`, find the matching `id`.
3. Look at the `↑ … ↓ … tokens` line after the answer and compare it with
   the same task solved in a single call.
4. Set `max_steps = 1` in `config.toml`, restart `tooled` and repeat the
   task. Then ask a second question that builds on the first one, and check
   whether the model sees the tool result.
5. Set `max_steps = 10` back.

In the [next lesson](05-your-first-tool.md) we'll write our own tool and
remove the colors from the text the model receives along the way.

---

[← Back to the course plan](../index.md)
