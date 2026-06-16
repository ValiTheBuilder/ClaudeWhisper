#!/usr/bin/env bash
# One-shot installer for ClaudeWhisper (voice dictation).
#
# Idempotent: safe to re-run. Each step prints a clear status line and the
# script aborts on the first hard error.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"

PYTHON_BIN="${PYTHON_BIN:-/opt/homebrew/bin/python3.11}"
VENV_DIR="${PROJECT_ROOT}/.venv"
HAMMERSPOON_DIR="${HOME}/.hammerspoon"
LAUNCH_AGENTS_DIR="${HOME}/Library/LaunchAgents"
PLIST_NAME="com.claudewhisper.daemon.plist"
LOG_PATH="${HOME}/Library/Logs/voicedaemon.log"
STDIO_LOG="${HOME}/Library/Logs/voicedaemon.stdio.log"

info()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()    { printf '\033[1;32m  ✓\033[0m %s\n' "$*"; }
warn()  { printf '\033[1;33m  !\033[0m %s\n' "$*"; }
die()   { printf '\033[1;31merror:\033[0m %s\n' "$*" >&2; exit 1; }

# --- Preconditions ----------------------------------------------------------
[[ "$(uname -s)" == "Darwin" ]] || die "macOS required."
command -v brew >/dev/null 2>&1 || die "Homebrew required: https://brew.sh"

# --- Homebrew CLI tools -----------------------------------------------------
info "Installing CLI tools (sox, terminal-notifier)"
for tool in sox terminal-notifier; do
  if brew list --versions "${tool}" >/dev/null 2>&1; then
    ok "${tool} already installed"
  else
    brew install "${tool}" && ok "${tool} installed"
  fi
done

# --- Hammerspoon (hotkey + typing) ------------------------------------------
info "Checking Hammerspoon"
if [[ -d "/Applications/Hammerspoon.app" ]]; then
  ok "Hammerspoon present"
else
  warn "Hammerspoon missing — installing cask (hotkey + typing need it)"
  brew install --cask hammerspoon || warn "Hammerspoon cask install failed; install manually."
fi

# --- Python venv ------------------------------------------------------------
info "Setting up Python venv"
[[ -x "${PYTHON_BIN}" ]] || die "Python 3.11 not found at ${PYTHON_BIN}. Run: brew install python@3.11"
if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
fi
"${VENV_DIR}/bin/python" -m pip install --upgrade pip >/dev/null
"${VENV_DIR}/bin/python" -m pip install -r "${PROJECT_ROOT}/requirements.txt"
ok "Python dependencies installed"

# --- Hammerspoon config -----------------------------------------------------
info "Installing Hammerspoon config"
mkdir -p "${HAMMERSPOON_DIR}"
if [[ -e "${HAMMERSPOON_DIR}/init.lua" && ! -L "${HAMMERSPOON_DIR}/init.lua" ]]; then
  backup="${HAMMERSPOON_DIR}/init.lua.backup.$(date +%s)"
  mv "${HAMMERSPOON_DIR}/init.lua" "${backup}"
  warn "Backed up existing init.lua -> ${backup}"
fi
ln -sf "${PROJECT_ROOT}/hammerspoon/init.lua" "${HAMMERSPOON_DIR}/init.lua"
ok "Linked Hammerspoon init.lua (reload Hammerspoon to activate)"

# --- LaunchAgent ------------------------------------------------------------
info "Installing LaunchAgent (autostart at login)"
mkdir -p "${LAUNCH_AGENTS_DIR}"
plist_dst="${LAUNCH_AGENTS_DIR}/${PLIST_NAME}"
sed -e "s#__START_DAEMON__#${SCRIPT_DIR}/start_daemon.sh#g" \
    -e "s#__STDIO_LOG__#${STDIO_LOG}#g" \
    "${SCRIPT_DIR}/${PLIST_NAME}" > "${plist_dst}"
chmod +x "${SCRIPT_DIR}/start_daemon.sh"
launchctl unload "${plist_dst}" >/dev/null 2>&1 || true
launchctl load "${plist_dst}" && ok "LaunchAgent loaded" || warn "launchctl load failed; load manually."

info "Done. Reload Hammerspoon, then grant it Accessibility + Microphone permissions."
info "Hold ⌘⇧Space, speak, release — the text types itself where your cursor is."
info "First transcription downloads Whisper Large V3 (~3 GB)."
