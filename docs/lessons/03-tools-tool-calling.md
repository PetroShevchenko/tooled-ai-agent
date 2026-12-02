# Lesson 3. Tools (tool calling)

!!! abstract "Lesson goal"
    Trace a tool from its description through the call and its execution
    in Python to the result returned to the model.

![Tool calling](../assets/images/tool-calling.webp)

## 3.1 Who runs the tool

In the [previous lesson](02-how-the-agent-talks-to-the-model.md), we saw
`tool_calls` in the conversation history. Let’s see where that entry
comes from and what the agent does with it.

Suppose the user asks for the value of `(12.5 + 7) * 3 / 2`. The agent
sends the model the messages and the descriptions of the available tools.
The model can return a structured request with the name `calculator` and
the expression. This is a request to call the tool. The calculation runs
in the agent’s Python process.

1. The agent sends the conversation history and the `tools` list to the model.
2. The model returns a message with `tool_calls`.
3. The agent reads the arguments, looks up the tool by name, and runs it.
4. The agent adds the result to the history as a message with the `tool`
   role and calls the model again. The model can respond with text or
   request another tool call.

![Tool calling flow](../assets/images/tool-calling-flow.webp)

## 3.2 What the model knows about the calculator

Enter `/tools` to see the names and short descriptions of the registered
tools. The `/tools calculator` command shows the full calculator
description and lists `expression` as a `required` parameter of type
`string`.

The request to the model carries that description in the format below.
The `parameters` field contains the JSON Schema for the arguments. Use
`/debug on` to see the full JSON in the request’s `tools` field.

```json
{
  "type": "function",
  "function": {
    "name": "calculator",
    "description": "Calculates an arithmetic expression. Use it for any calculations instead of doing the math in your head.",
    "parameters": {
      "type": "object",
      "properties": {
        "expression": {
          "type": "string",
          "description": "An expression such as '(12.5 + 7) * 3 / 2'"
        }
      },
      "required": ["expression"]
    }
  }
}
```

- `name` is the identifier the model uses in a call.
- `description` tells the model when to call the tool.
- `properties` lists the argument names, types, and descriptions.
- `required` lists the mandatory fields. Here, the tool requires one
  string named `expression`.

The schema describes the expected arguments. In this agent, the registry
passes the parsed arguments to `run()` without a separate schema
validation step. The calculator checks which operations the expression contains.

## 3.3 The `Tool` class and the `ToolRegistry`

Each tool inherits from `Tool` in `src/tooled_ai_agent/core/tool.py`.
The subclass defines `name`, `description`, and `parameters`, and
implements `run()`, which returns a string. The `Tool.schema()` method
builds the tool description for the model request.

At startup, the CLI creates a registry with two tools.

```python
tools = ToolRegistry([CalculatorTool(), CurrentTimeTool()])
```

The `schemas()` method gathers descriptions of all registered tools.
The `execute(name, args)` method finds the matching instance and calls
`tool.run(**args)`. If the name is unknown or execution raises an
exception, the registry produces an error message that the agent
returns to the model.

## 3.4 From arguments to result

Here is one example entry in a model message’s `tool_calls` list.

```json
{
  "id": "call_1",
  "type": "function",
  "function": {
    "name": "calculator",
    "arguments": "{\"expression\": \"(12.5 + 7) * 3 / 2\"}"
  }
}
```

In this format, `arguments` is a string containing JSON.
`Agent._handle_tool_call()` parses it with `json.loads()` and passes
the resulting dictionary to the registry. If the string contains invalid
JSON, the agent produces an error message without calling the tool.

In `src/tooled_ai_agent/tools/calculator.py`, `CalculatorTool.run()` uses
`ast.parse()` to parse the expression. The calculator then walks the
expression tree and evaluates numeric constants and the supported operators
`+`, `-`, `*`, `/`, `**`, `%`, and unary minus. Parentheses determine
how operations are grouped in the tree. The expression `abs(-7)` produces
an error because the calculator does not handle function call nodes.

For our expression, the agent adds this result to the history.

```json
{
  "role": "tool",
  "tool_call_id": "call_1",
  "content": "29.25"
}
```

The `tool_call_id` matches the `id` in the model’s request. If the model
asks for several tool calls, it can use these identifiers to match each
result to its request.

## 3.5 How much tool descriptions cost

In `Agent._call_llm()`, the agent passes `self.tools.schemas()` in the
`tools` field each time it calls the model. The descriptions take up
space in the input context even when the model answers without tools.
If the agent receives a calculator call and then sends its result back,
both requests include the descriptions.

Describe when to use the tool and what arguments it takes. Implementation
details can stay in the code. The `/usage` command shows the session
totals, which you can compare before and after a task to see how many
tokens it used.

## 3.6 How to trace a call with `/debug`

`/debug on` prints the request parameters passed to LiteLLM and the
responses it returns. `/debug off` disables this output, and `/debug`
without arguments toggles it. Debug mode starts off.

A task with one calculator call followed by a text answer produces four
blocks in the terminal.

| Block | What to look for |
| --- | --- |
| `→ request (step 1)` | `messages` contains the task, and `tools` contains the `calculator` schema. |
| `← response (step 1)` | `choices[0].message.tool_calls` contains the name `calculator`, its arguments, and the call ID. |
| `→ request (step 2)` | `messages` contains a message with the `tool` role, the result `29.25`, and the same ID in `tool_call_id`. The `tools` field contains the schemas again. |
| `← response (step 2)` | `choices[0].message.content` contains the model’s text answer. |

The `verbose = true` setting in `[agent]` separately controls the short
call summary, such as `⎿ calculator(...) → 29.25`. This line can still
appear after `/debug off`.

## 3.7 Practice

1. Start the agent as in the [first lesson](01-installation-and-first-run.md).
   Enter `/tools`, then `/tools calculator`. Find the calculator’s required
   parameter.
2. Enter `/debug on`, then ask “Use the calculator to evaluate
   `(12.5 + 7) * 3 / 2`.”
3. Find the schema in the first request and compare it with the output
   of `/tools calculator`. Find the call’s `id` in the first response
   and the matching `tool_call_id` in the second request. Check that the
   agent passed back the result `29.25`.
4. Enter `/debug off` and use `/usage` to check the session’s total token
   usage. Explain why the agent called the model again after it received
   the result.

In the [next lesson](04-the-agent-loop.md), we’ll see how the agent repeats
these steps when one task requires multiple calls.

---

[← Back to the course plan](../index.md)
