"""Central configuration for the ClaudeWhisper dictation daemon.

All paths, model settings, and hotkey docs live here so the rest of the
codebase reads from a single source of truth.
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Repository layout ------------------------------------------------------
# Resolve the project root relative to this file so the daemon works no matter
# where the repo is checked out.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent
DAEMON_DIR: Path = PROJECT_ROOT / "daemon"

# --- IPC + audio paths ------------------------------------------------------
SOCKET_PATH: str = os.environ.get("VOICE_SOCKET_PATH", "/tmp/whisper.sock")
AUDIO_PATH: str = os.environ.get("VOICE_AUDIO_PATH", "/tmp/voice_input.wav")
VOCAB_PATH: Path = DAEMON_DIR / "tech_vocabulary.txt"
LOG_PATH: str = os.environ.get(
    "VOICE_LOG_PATH",
    str(Path.home() / "Library" / "Logs" / "voicedaemon.log"),
)

# --- Whisper model settings -------------------------------------------------
MODEL: str = os.environ.get("VOICE_MODEL", "mlx-community/whisper-large-v3-mlx")
LANGUAGE: str = os.environ.get("VOICE_LANGUAGE", "de")
TEMPERATURE: float = float(os.environ.get("VOICE_TEMPERATURE", "0.0"))

# Recordings shorter than this many seconds are discarded to avoid Whisper
# hallucinating words out of silence.
MIN_AUDIO_SECONDS: float = float(os.environ.get("VOICE_MIN_AUDIO_SECONDS", "0.5"))

# --- Hotkey (documented here, defined in Hammerspoon) -----------------------
HOTKEY: str = "cmd+shift+space"

# --- Audio recording (documented; sox runs from Hammerspoon) ----------------
SAMPLE_RATE: int = 16000
CHANNELS: int = 1


def read_vocabulary() -> str:
    """Return the Whisper ``initial_prompt`` text, or empty string if missing."""
    try:
        return VOCAB_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return ""
