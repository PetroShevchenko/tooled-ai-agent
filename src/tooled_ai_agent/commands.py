"""Slash commands of the chat."""

import json
from pathlib import Path

from .colors import GRAY, GREEN, RED, RESET, YELLOW
from .core import Agent, Config, ToolRegistry
from .core.agent import DECLINED
from .core.session import SessionLog, list_sessions, search
from .core.tool import Tool

COMMANDS = [
    ("/help", "show this help"),
    ("/models", "list model profiles"),
    ("/model <name>", "switch model (history is kept)"),
    ("/reset", "clear history"),
    ("/usage", "show token usage"),
    ("/debug [on|off]", "show raw requests and responses"),
    ("/tools [name]", "list tools, or show one tool as the model sees it"),
    ("/run <tool> [json]", "run a tool yourself; the model sees the result (see /tools <name>)"),
    ("/run --quiet ...", "run a tool, keep the result out of the history"),
    ("/history", "recent sessions"),
    ("/search <words>", "search questions in all sessions"),
    ("empty line", "exit"),
]


def short(path: Path) -> str:
    return str(path).replace(str(Path.home()), "~", 1)


def print_models(config: Config, current: str | None = None) -> None:
    for name, m in config.models.items():
        marks = []
        if name == config.default_model:
            marks.append("by default")
        if name == current:
            marks.append("current")
        suffix = f"  ({', '.join(marks)})" if marks else ""
        print(f"  {name:<10} {m.model}{suffix}")


def first_sentence(text: str) -> str:
    head, dot, _ = text.strip().partition(". ")
    return head + ("." if dot else "")


def show_tools(tools: ToolRegistry, name: str = "") -> None:
    if not name:
        width = max((len(t.name) for t in tools), default=0)
        for t in tools:
            print(
                f"  {YELLOW}{t.name:<{width}}{RESET}  {GRAY}{first_sentence(t.description)}{RESET}"
            )
        print(f"{GRAY}Details: /tools <name>{RESET}")
        return

    tool = tools.get(name)
    if tool is None:
        print(f"{RED}Unknown tool '{name}'. Available: {', '.join(t.name for t in tools)}{RESET}")
        return
    print(f"{YELLOW}{tool.name}{RESET}\n  {tool.description}")
    print_params(tool)


def usage(tool: Tool) -> str:
    """How to call a tool by hand, built from its JSON schema:
    /run find_files {"pattern": "<pattern>"}
    """
    props = tool.parameters.get("properties", {})
    required = tool.parameters.get("required", [])
    if not required:
        # nothing is required: the bare call works; show one optional to hint the format
        if not props:
            return f"/run {tool.name}"
        first = next(iter(props))
        return f"/run {tool.name}  or  /run {tool.name} {_example({first: props[first]})}"
    return f"/run {tool.name} {_example({n: props.get(n, {}) for n in required})}"


def _example(props: dict) -> str:
    # placeholders by type: "<path>" for strings, 0 for numbers, ...
    placeholders = {"integer": 0, "number": 0, "boolean": False, "array": [], "object": {}}
    return json.dumps({n: placeholders.get(p.get("type"), f"<{n}>") for n, p in props.items()})


def print_params(tool: Tool) -> None:
    props = tool.parameters.get("properties", {})
    required = tool.parameters.get("required", [])
    print(f"  {GRAY}Usage:{RESET} {usage(tool)}")
    if not props:
        print(f"{GRAY}  No parameters.{RESET}")
    for pname, p in props.items():
        mark = "required" if pname in required else "optional"
        print(f"  {GREEN}{pname}{RESET} {GRAY}({p.get('type', 'any')}, {mark}){RESET}")
        if "description" in p:
            print(f"    {GRAY}{p['description']}{RESET}")


def check_args(tool: Tool, args: dict) -> str | None:
    """Catches a wrong call before run(): a clear message instead of a TypeError."""
    props = tool.parameters.get("properties", {})
    missing = [n for n in tool.parameters.get("required", []) if n not in args]
    unknown = [n for n in args if n not in props]
    if missing:
        return f"Missing required parameter: {', '.join(missing)}"
    if unknown:
        return f"Unknown parameter: {', '.join(unknown)}"
    return None


def run_tool(agent: Agent, session: SessionLog | None, arg: str) -> None:
    """/run [--quiet] <tool> [json]: the user calls a tool without the model.

    By default the result goes into the history, so the next question
    is answered with it in mind (like `!` in Claude Code).
    --quiet only prints it: handy for checking a tool.
    """
    quiet = arg.startswith("--quiet")
    if quiet:
        arg = arg.removeprefix("--quiet").strip()
    name, _, raw_args = arg.partition(" ")

    tool = agent.tools.get(name)
    if tool is None:
        names = ", ".join(t.name for t in agent.tools)
        print(f"{RED}Unknown tool '{name}'. Available: {names}{RESET}")
        return
    try:
        args = json.loads(raw_args) if raw_args.strip() else {}
        if not isinstance(args, dict):
            raise ValueError("Arguments must be a JSON object")
        error = check_args(tool, args)
    except json.JSONDecodeError as e:
        error = f"Arguments must be JSON: {e}"
    except ValueError as e:
        error = str(e)
    if error:
        print(f"{RED}{error}{RESET}")
        print_params(tool)  # show how to call it right
        return

    # same path as for the model: same sandbox, same confirmation
    result = agent.execute_tool(name, args)
    print(result)
    if result == DECLINED:
        return
    if quiet:
        print(f"{GRAY}(not added to the history){RESET}")
        return
    agent.add_tool_result(name, args, result)
    if session:
        session.log_tool(name, args, result)
    print(f"{GRAY}(added to the history: the model will see it){RESET}")


def show_help() -> None:
    print(f"{GRAY}Available commands:{RESET}")
    width = max(len(cmd) for cmd, _ in COMMANDS)
    for cmd, desc in COMMANDS:
        print(f"  {YELLOW}{cmd:<{width}}{RESET} {GRAY}{desc}{RESET}")


def handle_command(text: str, agent: Agent, session: SessionLog) -> None:
    cmd, _, arg = text.partition(" ")  # "/model local" -> cmd="/model", arg="local"
    arg = arg.strip()

    if cmd == "/help":
        show_help()
    elif cmd == "/models":
        print_models(agent.config, agent.llm.name)
    elif cmd == "/model" and arg:
        try:
            agent.set_model(arg)
            session.log_event(
                "model", f"Switched to {agent.llm.name}", name=agent.llm.name, model=agent.llm.model
            )
            print(
                f"{GRAY}Model:{RESET} {YELLOW}{agent.llm.name}{RESET} "
                f"{GREEN}({agent.llm.model}){RESET}\n"
            )
        except KeyError as e:
            print(f"{RED}{e.args[0]}{RESET}\n")
    elif cmd == "/reset":
        agent.reset()
        session.log_event("reset", "History cleared")
        print("History cleared.\n")
    elif cmd == "/usage":
        s = agent.session_tokens
        print(
            f"{GRAY}Session:{RESET} ↑ {s['in']:,} in, ↓ {s['out']:,} out, "
            f"total {s['in'] + s['out']:,}"
        )
    elif cmd == "/debug" and arg in ("", "on", "off"):
        agent.debug = (not agent.debug) if not arg else arg == "on"
        state = f"{GREEN}on{RESET}" if agent.debug else f"{YELLOW}off{RESET}"
        print(f"{GRAY}Debug mode:{RESET} {state}")
    elif cmd == "/tools":
        show_tools(agent.tools, arg)
    elif cmd == "/run" and arg:
        run_tool(agent, session, arg)
    elif cmd == "/history":
        for i, s in enumerate(list_sessions(), 1):
            print(f"  {GRAY}{i:>2}. {s.date}{RESET}  {s.title}")
            print(f"      {GRAY}{s.path}{RESET}")
    elif cmd == "/search" and arg:
        hits = search(arg)
        if not hits:
            print(f"{GRAY}Nothing found.{RESET}")
        for h in hits:
            print(f"  {GRAY}{h.date}{RESET}  {YELLOW}❯{RESET} {h.question}")
            print(f"      {GRAY}{short(h.path)}:{h.line_no}{RESET}")
    else:
        show_help()
