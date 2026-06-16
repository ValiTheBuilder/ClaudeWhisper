#!/usr/bin/env bash
# Start the Whisper transcription daemon using the project venv.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_PYTHON="${PROJECT_ROOT}/.venv/bin/python"

if [[ ! -x "${VENV_PYTHON}" ]]; then
  echo "error: venv not found at ${VENV_PYTHON}. Run scripts/install.sh first." >&2
  exit 1
fi

cd "${PROJECT_ROOT}"
exec "${VENV_PYTHON}" -m daemon.whisper_daemon
