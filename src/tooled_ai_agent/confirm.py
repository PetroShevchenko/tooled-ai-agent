"""Asking the user before a tool changes something: show the diff, ask [y/n/d]."""

from typing import Any

from .colors import BOLD, CYAN, GRAY, GREEN, RED, RESET, YELLOW
from .tools.diff import diff_stats

SHORT_DIFF = 30  # a diff up to this many lines is shown at once, a longer one on "d"


def ask_confirmation(name: str, args: dict[str, Any], diff: str) -> bool:
    """y — apply, n or empty line — skip, d — show the whole diff.

    Ctrl+C is not caught here: it cancels the whole request,
    and Agent.run rolls back the history.
    """
    added, removed = diff_stats(diff)
    print(
        f"  {YELLOW}✎ {name}{RESET} {args.get('path', '')}  "
        f"{GREEN}+{added}{RESET} {RED}-{removed}{RESET}"
    )
    lines = diff.splitlines()
    if len(lines) <= SHORT_DIFF:
        print_diff(diff)
    else:
        print(f"  {GRAY}({len(lines)} lines of diff: press d to see them){RESET}")

    while True:
        try:
            answer = input(f"  {BOLD}Apply?{RESET} [y/n/d] ").strip().lower()
        except EOFError:  # Ctrl+D: the safe answer
            print()
            return False
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):  # nothing changes unless you say yes
            return False
        if answer == "d":
            print_diff(diff)
        else:
            print(f"  {GRAY}y — apply, n — skip, d — show the diff{RESET}")


def print_diff(diff: str) -> None:
    for line in diff.splitlines():
        if line.startswith(("+++", "---")):
            color = BOLD
        elif line.startswith("+"):
            color = GREEN
        elif line.startswith("-"):
            color = RED
        elif line.startswith("@@"):
            color = CYAN
        else:
            color = GRAY
        print(f"  {color}{line}{RESET}")
