#!/usr/bin/env python3

"""Entry point: interaction with an agent at the terminal.

Run:
    ./tooled                  # model by default ([llm] default)
    ./tooled -m local         # profile [models.local]
    ./tooled --list           # show all profiles
    ./tooled -c other.toml    # another setting file
    AGENT_MODEL=pro ./tooled  # profile through environment variable
    ./tooled --system-prompt "Answer briefly."        # prompt as text
    ./tooled --system-prompt prompts/reviewer.md      # prompt from a file

Chat commands:
    /help           — show help message
    /models         — profile list
    /model <name>   — switch model (stored history)
    /reset          — reset history
    /usage          — show token usage
    /debug [on|off] — show raw requests and responses
    /tools [name]   — list tools, or show one tool as the model sees it
    /run <tool> [json]  — run a tool yourself; the model sees the result
    /run --quiet ...    — run a tool, keep the result out of the history
    /history        — recent sessions
    /search <words> — search questions in all sessions
    empty lines     — exit
"""

import argparse
import shutil
import sys
import time
from datetime import datetime
from importlib import resources
from pathlib import Path

from platformdirs import user_config_dir

from .colors import BOLD, CYAN, GRAY, GREEN, RED, RESET, YELLOW
from .commands import handle_command, print_models
from .confirm import ask_confirmation
from .core import Agent, Config, ToolRegistry
from .core.session import SessionLog
from .core.system_prompt import add_system_prompt_argument, build_system_prompt
from .tools import (
    CalculatorTool,
    CurrentTimeTool,
    EditFileTool,
    FindFilesTool,
    ListFilesTool,
    ReadFileTool,
    SearchFilesTool,
    WriteFileTool,
)

print(f"{GRAY}Loading LLM library...{RESET}\n", flush=True)


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Simple AI agent")
    parser.add_argument(
        "-c", "--config", help="config file (default: ~/.config/tooled-ai-agent/config.toml)"
    )
    parser.add_argument("-m", "--model", help="profile name from config.toml")
    parser.add_argument("--list", action="store_true", help="show model profiles and exit")
    add_system_prompt_argument(parser)
    return parser.parse_args()


def config_path(cli_path: str | None) -> Path:
    """Config from -c, otherwise ~/.config/tooled-ai-agent/config.toml.
    Creates it from the built-in template on first run."""
    if cli_path:
        return Path(cli_path)
    path = Path(user_config_dir("tooled-ai-agent", appauthor=False)) / "config.toml"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        template = resources.files("tooled_ai_agent") / "default_config.toml"
        with resources.as_file(template) as src:
            shutil.copy(src, path)
        print(f"{GRAY}Created default config: {path}{RESET}")
    return path


def separator() -> None:
    width = shutil.get_terminal_size().columns
    stamp = datetime.now().strftime("%H:%M:%S")
    print(f"\n{GRAY}{'─' * (width - len(stamp) - 2)} {stamp}{RESET}")


def read_input() -> str | None:
    """Reads a user request.

    Returns the entered text, or None if the user wishes to exit
    (Ctrl+D, or Ctrl+C pressed twice within 2 seconds).
    A single Ctrl+C discards the typed line and prompts for input again.
    """
    last_interrupt = 0.0
    while True:
        try:
            separator()
            return input(f"{BOLD}{GREEN}❯{RESET} ").strip()
        except EOFError:  # Ctrl+D — exit
            print()
            return None
        except KeyboardInterrupt:  # Ctrl+C
            now = time.monotonic()
            if now - last_interrupt < 2:  # second time in 2 seconds — exit
                print()
                return None
            last_interrupt = now
            print(f"\n{GRAY}(press Ctrl+C again to exit){RESET}")


def main():
    args = parse_arguments()
    config = Config.load(config_path(args.config))

    if args.list:
        print_models(config)
        return

    try:
        tools = ToolRegistry(
            [
                CalculatorTool(),
                CurrentTimeTool(),
                ListFilesTool(),
                ReadFileTool(),
                FindFilesTool(),
                SearchFilesTool(),
                WriteFileTool(),
                EditFileTool(),
            ]
        )
        if args.system_prompt:  # the CLI option overrides config.toml
            config.agent.system_prompt = build_system_prompt(args.system_prompt, tools)
        agent = Agent(config, tools, model=args.model)
        agent.confirm = ask_confirmation  # write_file, edit_file ask first
        session = SessionLog(agent.llm.name, agent.llm.model)
        agent.session = session
    except KeyError as e:
        sys.exit(f"{RED}{BOLD}Error: {e.args[0]}{RESET}")

    print(
        f"{GRAY}Model:{RESET} {BOLD}{YELLOW}{agent.llm.name}{RESET} "
        f"{GRAY}({agent.llm.model}){RESET}"
    )
    print(f"{GRAY}Type {YELLOW}/help{GRAY} for commands, empty line to exit.{RESET}")

    while True:
        task = read_input()
        if not task:
            break

        if task.startswith("/"):
            handle_command(task, agent, session)
            continue

        try:
            session.log_user(task)
            answer = agent.run(task).strip().replace("\n", "\n  ")
            print(f"\n{CYAN}●{RESET} {answer}")
            t = agent.last_tokens
            session.log_answer(answer, t["in"], t["out"])
            print(f"  {GRAY}↑ {t['in']:,} ↓ {t['out']:,} tokens{RESET}")
        except KeyboardInterrupt:
            session.log_event("cancelled", "Request cancelled")
            print(f"\n{YELLOW}Request cancelled.{RESET}")
            continue
        except Exception as e:
            session.log_event("error", f"Error: {e}")
            print(f"{RED}Error:{RESET} {e}\n")

    if session.md_path:
        print(f"{GRAY}Saved: {session.md_path}{RESET}")


if __name__ == "__main__":
    main()
