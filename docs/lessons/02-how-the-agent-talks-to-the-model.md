# Lesson 2. How the agent talks to the model

!!! abstract "Lesson goal"
    Understand what happens during a single model call.

![A building blueprint](../assets/images/building-blueprint.webp)

In the [first lesson](01-installation-and-first-run.md) we used the agent as a ready-made program. Now let's look inside: where the code lives, how the agent reads its settings, what exactly it sends to the model and what it gets back.

For this lesson you need the [development install](01-installation-and-first-run.md#12-installing-tooled-for-development) with the virtual environment activated. Switch to the code of the second lesson:

```bash
git checkout lesson-02    # lesson 2 code
git checkout main         # back to the latest version
```

How not to lose your own changes along the way — see [How to use the lesson code](../index.md#lesson-code).

## 2.1 Reviewing what we've learned

In the previous lesson you learned how to install the agent and connect models such as qwen3:1.7b and gemini-3.8-flash. That is quite enough to experiment with different kinds of models and compare their results.

Before we start the second lesson, let's go back to the practice task I suggested at the end of the previous one.

!!! example "Practice"
    Ask the agent 3–4 questions, find one of them with
    `/search` and open the saved conversation as an `.md` file.

If, for example, you asked the agent what time it is, `/search time` will print something like this:

```text
  2026-11-27 22:31  ❯ what time is it in Kyiv?
      ~/.local/share/tooled-ai-agent/sessions/2026/11/2026-11-27_223133_hello.md:20
```

The first line is the conversation date and the matching question, the second is the file path and the line number where that question is recorded. Open this `.md` file in any editor: it contains the whole conversation with questions, answers, tool calls and token counts.

You already know how to work with the `config.toml` configuration file, which stores the settings, including the system prompt (`system_prompt`).
Let's tune `system_prompt` to our needs by editing this parameter in the `[agent]` section.

```toml
system_prompt = """
You are a helpful assistant. Use the calculator tool for any calculations.
Use the current_time tool for any time-related queries. Respond in English.
Only if the user's request is in Russian, add "Glory to Ukraine!" at the end of your response.
"""
```

The agent reads `config.toml` only at startup, so restart `tooled` after every change to the file. Start `tooled` and send the model a request ("what time is it in Moscow?") in Russian:

```text
сколько времени в Москве?
```

![Time in Moscow](../assets/images/time-in-Moscow-prompt.png)

As you can see, the model answered in English, even though the question was in Russian. It also followed the rule "append 'Glory to Ukraine!' at the end only if the user's request is in Russian".

Let's ask the model a question in English to check whether the rule really works, or whether the model adds "Glory to Ukraine!" to every answer, not only to questions in Russian.

```text
how are you?
```

```text
Loading LLM library...

Model: local (ollama_chat/qwen3:1.7b)
Type /help for commands, empty line to exit.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────── 18:14:41
❯ how are you?

● I'm doing great! I'm here to help with calculations and time-related queries. How can I assist you today? Glory to Ukraine!
  ↑ 311 ↓ 139 tokens

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────── 18:15:03
❯ 
```

The model added "Glory to Ukraine!" to an answer in English too, so the "only if the request is in Russian" condition was ignored.

So, as you can see, the model doesn't always follow the rules stated in the prompt, especially conditional ones. Rules for small models should be as simple and explicit as possible. We'll talk more about the system prompt in [lesson 9](09-system-prompt-agent-profiles-and-memory.md).

## 2.2 Project structure

Before getting to know the code, let's look at the overall layout of the project. We're going "top down", so the diagram deliberately leaves out unnecessary details.

![How tooled-ai-agent is built](../assets/images/agent-architecture.svg)

The model and the system prompt are set in the settings — in the `config.toml` file. The agent reads them at startup. The `/model` command switches the model only until the end of the session and doesn't write anything to `config.toml`.

You don't talk to the agent itself but to the terminal chat (`cli.py`): it takes your question and passes it to the agent. The agent sends the model the conversation history together with the list of available tools, so that the model can ask for the right tool when needed. The agent then runs the tool from the `tools/` folder and returns the result to the model. A weak model may "not think of" using a tool, so it's better to mention it explicitly in the system prompt, as we did in [section 2.1](#21-reviewing-what-weve-learned).

The diagram also shows that what the agent can do depends not only on the model but also on its set of tools: the more tools, the more tasks the agent can solve with the same model. Over the course the number of tools will keep growing — no wonder the agent is called *tooled*, that is, "equipped with tools".

Now it's time to look into the tooled-ai-agent source code.
All of the agent's code lives in the `src/tooled_ai_agent/` folder:

```text
src/tooled_ai_agent/
├── cli.py               # entry point: startup options and the chat loop
├── commands.py          # the /help, /models, /usage commands, etc.
├── default_config.toml  # config.toml template
├── colors.py            # terminal colors
├── spinner.py           # the "Thinking…" animation
├── core/
│   ├── agent.py         # the agent: conversation history and model calls
│   ├── config.py        # reading config.toml
│   ├── session.py       # saving and searching conversations
│   └── tool.py          # tool base class and registry
└── tools/
    ├── calculator.py    # the "calculator" tool
    └── current_time.py  # the "current time" tool
```

The code is split into three parts:

- **`core/`** — the agent's core: settings, talking to the model, tools, the archive;
- **`tools/`** — the concrete tools the agent can use;
- **`cli.py` and `commands.py`** — everything you see in the terminal.

The path of your question is shown in the following picture:

![The path of a question](../assets/images/question-path-en.webp)

`completion()` is a function from the [LiteLLM](https://docs.litellm.ai/) library that the agent uses to call the model. It takes the model name and a list of messages, sends the request to the right provider (Ollama, Gemini, etc.) and returns the model's answer together with token statistics. Thanks to LiteLLM, the agent's code is the same for any model. More about this call in [section 2.4](#24-the-completion-call-and-message-roles).

In this lesson we're interested in two files: `core/config.py` and `core/agent.py`.

## 2.3 config.toml and model profiles

### Where the file comes from

At startup `cli.py` decides which configuration file to read:

1. if `-c <file>` is given, that file is read;
2. otherwise — `config.toml` in the user's settings folder (the paths for each system are listed in the [first lesson](01-installation-and-first-run.md#the-configtoml-configuration-file));
3. if that file doesn't exist yet, the agent copies the `default_config.toml` template there.

### What it consists of

```toml
[llm]
default = "local"            # default profile

[models.local]               # one profile = one [models.<name>] section
model = "ollama_chat/qwen3:1.7b"
temperature = 0.2

[agent]
max_steps = 10               # safeguard against an endless loop
verbose = true               # show tool calls
system_prompt = """
You are a helpful assistant. Use the calculator tool for any calculations.
Respond in English.
"""
```

Profile parameters:

| Parameter | Required | Meaning |
|---|---|---|
| `model` | yes | the model name for LiteLLM in the `provider/model` format |
| `temperature` | no | the "randomness" of the answers |
| `extra` | no | any other parameters the agent passes to `completion()` unchanged |

### How the agent reads it

`Config.load()` in `core/config.py` reads the file with the standard `tomllib` module and turns each `[models.<name>]` section into an `LLMConfig` object:

```python
@dataclass
class LLMConfig:
    name: str  # short profile name, e.g. "local"
    model: str  # name for LiteLLM
    temperature: float | None = None
    extra: dict[str, Any] = field(default_factory=dict)
```

Which profile to use is decided by the `get_model()` method:

```python
name = name or os.getenv("AGENT_MODEL") or self.default_model
```

That is, first the `-m` option, then the `AGENT_MODEL` environment variable, and only then `[llm] default`.

### Your own profile

To add a profile, write a new section with a **unique** name:

```toml
[models.local-fast]
model = "ollama_chat/qwen3:1.7b"
temperature = 0.2
extra = { think = false }    # no thinking mode, see 2.5
```

Unlike the existing sections, a new one can be appended to the end of the file. Check that the agent sees it:

```bash
tooled --list
```

## 2.4 The completion() call and message roles

### One call without the agent

All the "magic" of talking to the model is a call to the `completion()` function from the LiteLLM library. Let's make it without the agent. Create a file `one_call.py` outside the repository (the tooled virtual environment must be activated, since that's where LiteLLM is installed, and the Ollama server must be running):

```python
from litellm import completion

messages = [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "Name the capital of Ukraine in one word."},
]

response = completion(model="ollama_chat/qwen3:1.7b", messages=messages)

print(response.choices[0].message.content)
print(response.usage.prompt_tokens, response.usage.completion_tokens)
```

```bash
python one_call.py
```

Example output (your text and numbers may differ):

```text
Kyiv
35 122
```

We sent a **list of messages** and got back **one new message** plus token statistics.

For a cloud model only `model` changes (for example, `gemini/gemini-3.8-flash`) and, if needed, extra parameters. The code stays the same — that's exactly what LiteLLM is for.

### Message roles

Every message has a role:

| Role | Who writes it | What for |
|---|---|---|
| `system` | the agent developer | rules of behavior; taken from `system_prompt` |
| `user` | you | a question or a task |
| `assistant` | the model | an answer or a request to call a tool |
| `tool` | the agent | the result of running a tool |

### The model remembers nothing

The model doesn't keep the conversation between calls. To make it "remember" previous questions, the agent keeps a `self.messages` list and **sends it in full every time**.

- At startup and after `/reset` the list contains only `system`.
- Every question and every answer is appended to the end of the list.
- The `/model` command changes the model but not the list, so the new model sees the whole previous conversation.

### What the agent does

Here is a shortened `_call_llm()` method from `core/agent.py`:

```python
params = {
    "model": llm.model,
    "messages": self.messages,  # the whole history
    "tools": self.tools.schemas(),  # tool descriptions
    **llm.extra,  # extra profile parameters
}
if llm.temperature is not None:
    params["temperature"] = llm.temperature

response = completion(**params)
```

Compared to our `one_call.py`, the tool descriptions and the profile parameters have been added.

### What the history looks like with a tool

After the question "Calculate 15% of 2400" the `self.messages` list looks roughly like this:

```json
[
  {"role": "system", "content": "You are a helpful assistant. ..."},
  {"role": "user", "content": "Calculate 15% of 2400"},
  {
    "role": "assistant",
    "content": "",
    "tool_calls": [
      {
        "id": "call_eibjjqlw",
        "type": "function",
        "function": {
          "name": "calculator",
          "arguments": "{\"expression\": \"(2400 * 0.15)\"}"
        }
      }
    ]
  },
  {"role": "tool", "tool_call_id": "call_eibjjqlw", "content": "360"},
  {"role": "assistant", "content": "15% of 2400 is 360."}
]
```

Note: for a single question of yours the agent called the model **twice**. First the model asked to call the calculator, and after getting the result it composed the answer. We'll look at how this works in lessons [3](03-tools-tool-calling.md) and [4](04-the-agent-loop.md).

!!! note
    If a request is interrupted (`Ctrl+C`) or an error occurs, the agent removes the unfinished exchange from the history so that it doesn't stay "broken".

## 2.5 Tokens, temperature and thinking mode

### Tokens

The model reads and writes neither in letters nor in words, but in **tokens** — pieces of text. One word can consist of several tokens; Ukrainian text usually needs more of them than English text with the same meaning.

After every answer the agent shows:

```text
↑ 621 ↓ 51 tokens
```

- `↑` — input tokens: the system prompt, the history and the tool descriptions;
- `↓` — output tokens: everything the model generated.

The numbers add up all model calls for one question. The `/usage` command shows the total for the whole session.

Since the history is sent in full every time, **each next question costs more**. In our example the second question ("Now 20%") already used 787 input tokens instead of 621. The `/reset` command clears the history but doesn't reset the `/usage` counter.

There's also a limit: the **context window** — the maximum number of tokens the model can process at once. So a long conversation on different topics is worth restarting from time to time.

### temperature

The model generates the answer token by token, each time choosing from several likely options. `temperature` determines how bold that choice is:

- **low** (0–0.3) — answers are predictable and similar between runs; good for code, calculations and tool calls;
- **high** (0.8 and above) — answers are more varied; good for ideas and texts, but more mistakes.

Even `temperature = 0` doesn't guarantee identical answers. If the parameter isn't set, the provider's default applies.

### Thinking mode

Some models, including qwen3, "think" before answering: they generate intermediate text that the agent doesn't show you. This often improves answers to hard questions, but every thinking token has to be generated — and that takes time (and money with paid models).

Here are the results of running the same task "Calculate 15% of 2400" on `qwen3:1.7b`:

| Profile | Time | ↑ input | ↓ output |
|---|---|---|---|
| `local` (with thinking) | about 20 s | 900 | 440 |
| `local-fast` (`think = false`) | about 2 s | 621 | 51 |

On your computer the time will be different, but the ratio is similar. Both profiles gave the correct answer here. On harder tasks a model without thinking may make mistakes more often.

The `think` parameter is an Ollama setting. For cloud models LiteLLM has the `reasoning_effort` parameter (for example, `extra = { reasoning_effort = "low" }`); which values are supported depends on the model — see the [LiteLLM documentation](https://docs.litellm.ai/docs/reasoning_content).

## 2.6 Local vs cloud models

| | Local (Ollama) | Cloud (Gemini API, Vertex AI, etc.) |
|---|---|---|
| Speed | depends on your computer | depends on the service and the network, usually high |
| Quality | noticeably lower for small models | usually much higher |
| Cost | free (your hardware and electricity) | a free tier with limits or pay per token |
| Internet | not needed once the model is downloaded | required |
| Data | stays on your computer | is sent to the provider |

There's no universally best option: a local model is convenient for learning and experiments, and a cloud model for complex tasks. Thanks to profiles you can switch between them with a single command.

---

!!! example "Practice"
    1. Add your own model profile to config.toml (for example, `local-fast`) and check it with `tooled --list`.
    2. Start the agent and ask the first model a question. Look at `/usage`.
    3. Run `/reset`, switch to the second model with `/model <name>` and ask the same question.
    4. Compare the answers, the time and the difference in `/usage` (the counter accumulates, so subtract the previous value).
    5. Ask a few more questions without `/reset` and watch `↑` grow.

---

[← Back to the course plan](../index.md)
