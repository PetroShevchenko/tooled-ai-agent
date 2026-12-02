#!/bin/sh
# Install tooled-ai-agent on Linux, macOS or WSL with uv.
#
#   curl -fsSL https://raw.githubusercontent.com/PetroShevchenko/tooled-ai-agent/main/scripts/get-tooled.sh | sh
#
# Only curl is needed: uv is installed if missing, and uv downloads Python 3.11+
# if there is no suitable one on the system. Git is not needed.
#
# Environment variables:
#   TOOLED_REF   branch, tag or commit to install (default: main),
#                e.g. TOOLED_REF=lesson-05-first-tool
set -eu

REPO="PetroShevchenko/tooled-ai-agent"
REF="${TOOLED_REF:-main}"
SOURCE="https://github.com/$REPO/archive/$REF.tar.gz"

if [ -t 1 ]; then
    RED=$(printf '\033[0;31m')
    GREEN=$(printf '\033[0;32m')
    YELLOW=$(printf '\033[0;33m')
    RESET=$(printf '\033[0m')
else
    RED="" GREEN="" YELLOW="" RESET=""
fi

info() { printf '%s\n' "${GREEN}$*${RESET}"; }
warn() { printf '%s\n' "${YELLOW}$*${RESET}"; }
fail() { printf '%s\n' "${RED}$*${RESET}" >&2; exit 1; }

case "$(uname -s)" in
    Linux | Darwin) ;;
    *) fail "Unsupported OS: $(uname -s). On Windows use scripts/get-tooled.ps1." ;;
esac

command -v curl >/dev/null 2>&1 || fail "curl is required but not found."

# 1. uv
if command -v uv >/dev/null 2>&1; then
    UV="$(command -v uv)"
else
    info "Installing uv..."
    curl -LsSf https://astral.sh/uv/install.sh | sh
    UV=""
    for candidate in "${XDG_BIN_HOME:-}/uv" "$HOME/.local/bin/uv" "$HOME/.cargo/bin/uv"; do
        if [ -x "$candidate" ]; then
            UV="$candidate"
            break
        fi
    done
    [ -n "$UV" ] || fail "uv was installed, but its binary was not found. Open a new terminal and run this script again."
fi

# 2. tooled-ai-agent
info "Installing tooled-ai-agent ($REF)..."
"$UV" tool install --python ">=3.11" --reinstall "tooled-ai-agent @ $SOURCE"

# 3. PATH
BIN_DIR="$("$UV" tool dir --bin)"
if command -v tooled >/dev/null 2>&1; then
    info "Installed. Start the agent with: tooled"
else
    "$UV" tool update-shell >/dev/null 2>&1 || true
    info "Installed to $BIN_DIR"
    warn "Open a new terminal (or run: export PATH=\"$BIN_DIR:\$PATH\"), then start the agent with: tooled"
fi
printf '%s\n' "Next: connect a model, see https://github.com/$REPO#pick-a-model"
