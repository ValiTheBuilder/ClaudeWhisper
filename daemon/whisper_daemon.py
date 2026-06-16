"""ClaudeWhisper transcription daemon.

Holds Whisper Large V3 in RAM and listens on a Unix domain socket. On a
``transcribe`` command it reads the recorded WAV, transcribes it with the tech
vocabulary prompt, and returns the plain text. The caller (Hammerspoon) types
that text wherever the cursor currently is.

Protocol (newline-terminated text in, one JSON line out):
    "ping"                       -> {"ok": true, "type": "pong"}
    "transcribe"                 -> {"ok": true, "type": "transcribed", "transcript": "..."}
    "transcribe /path/to.wav"    -> transcribe an explicit path
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import signal
import socket
import sys
import threading
from typing import Protocol

from . import config
from .audio import load_wav_float32, wav_duration_seconds

# --- Logging ----------------------------------------------------------------
logger = logging.getLogger("voicedaemon")


def _configure_logging() -> None:
    """Send logs to both the configured log file and stderr."""
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s")

    stream = logging.StreamHandler(sys.stderr)
    stream.setFormatter(fmt)
    logger.addHandler(stream)

    with contextlib.suppress(OSError):
        os.makedirs(os.path.dirname(config.LOG_PATH), exist_ok=True)
        file_handler = logging.FileHandler(config.LOG_PATH)
        file_handler.setFormatter(fmt)
        logger.addHandler(file_handler)


# --- Transcription engine ---------------------------------------------------
class Transcriber(Protocol):
    """Anything that turns an audio file into text."""

    def transcribe(self, audio_path: str) -> str: ...


class MlxWhisperTranscriber:
    """Default transcriber backed by mlx-whisper (Apple Silicon)."""

    def __init__(self, model: str = config.MODEL) -> None:
        self._model = model
        self._initial_prompt = config.read_vocabulary()
        # Import lazily so the module is importable (and testable) on machines
        # without mlx installed.
        import mlx_whisper  # noqa: F401  (validated at construction time)

        self._mlx_whisper = sys.modules["mlx_whisper"]

    def transcribe(self, audio_path: str) -> str:
        # Decode the WAV ourselves (handles 32-bit extensible from sox -d) and
        # pass a float32 array so mlx-whisper does not shell out to ffmpeg.
        audio = load_wav_float32(audio_path)
        result = self._mlx_whisper.transcribe(
            audio,
            path_or_hf_repo=self._model,
            language=config.LANGUAGE,
            initial_prompt=self._initial_prompt or None,
            temperature=config.TEMPERATURE,
        )
        return str(result.get("text", "")).strip()


# --- Request handling -------------------------------------------------------
class WhisperDaemon:
    """Owns the transcriber and turns raw socket commands into JSON responses."""

    def __init__(self, transcriber: Transcriber) -> None:
        self._transcriber = transcriber

    def handle_command(self, raw: str) -> dict:
        """Map a raw command line to a response dict. No socket I/O here."""
        command = (raw or "").strip()
        if not command:
            return {"ok": False, "type": "error", "error": "empty_command"}

        if command == "ping":
            return {"ok": True, "type": "pong"}

        if command == "transcribe" or command.startswith("transcribe "):
            audio_path = command[len("transcribe "):].strip() or config.AUDIO_PATH
            return self._handle_transcribe(audio_path)

        return {"ok": False, "type": "error", "error": f"unknown_command:{command}"}

    def _handle_transcribe(self, audio_path: str) -> dict:
        if not os.path.isfile(audio_path):
            logger.warning("audio file missing: %s", audio_path)
            return {"ok": False, "type": "error", "error": "audio_not_found"}

        duration = wav_duration_seconds(audio_path)
        if duration < config.MIN_AUDIO_SECONDS:
            logger.info("discarding short recording: %.3fs", duration)
            return {"ok": True, "type": "discarded", "reason": "too_short",
                    "duration": round(duration, 3)}

        try:
            transcript = self._transcriber.transcribe(audio_path)
        except Exception as exc:  # transcription must never crash the daemon
            logger.exception("transcription failed")
            return {"ok": False, "type": "error", "error": f"transcribe_failed:{exc}"}

        logger.info("transcript: %s", transcript)
        return {"ok": True, "type": "transcribed", "transcript": transcript}


# --- Socket server ----------------------------------------------------------
def _remove_stale_socket(path: str) -> None:
    with contextlib.suppress(FileNotFoundError):
        os.unlink(path)


def serve(daemon: WhisperDaemon, socket_path: str = config.SOCKET_PATH) -> None:
    """Run the blocking accept loop until interrupted."""
    _remove_stale_socket(socket_path)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(socket_path)
    server.listen(1)
    os.chmod(socket_path, 0o600)
    logger.info("listening on %s", socket_path)

    stop = {"requested": False}

    def _shutdown(*_args: object) -> None:
        stop["requested"] = True
        # Unblock accept() by connecting to ourselves.
        with contextlib.suppress(OSError):
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as wake:
                wake.connect(socket_path)

    # Signal handlers can only be registered from the main thread; skip them
    # when serve() runs in a worker thread (e.g. tests).
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _shutdown)
        signal.signal(signal.SIGINT, _shutdown)

    try:
        while not stop["requested"]:
            try:
                conn, _ = server.accept()
            except OSError:
                break
            with conn:
                if stop["requested"]:
                    break
                _serve_one(daemon, conn)
    finally:
        server.close()
        _remove_stale_socket(socket_path)
        logger.info("daemon stopped")


def _serve_one(daemon: WhisperDaemon, conn: socket.socket) -> None:
    """Read one command from a connection and write a JSON response."""
    try:
        conn.settimeout(120)
        raw = _recv_line(conn)
        response = daemon.handle_command(raw)
    except Exception as exc:  # never let one bad request kill the loop
        logger.exception("request handling failed")
        response = {"ok": False, "type": "error", "error": str(exc)}
    with contextlib.suppress(OSError):
        conn.sendall((json.dumps(response) + "\n").encode("utf-8"))


def _recv_line(conn: socket.socket) -> str:
    """Read until newline or EOF; return the decoded command string."""
    chunks: list[bytes] = []
    while True:
        data = conn.recv(4096)
        if not data:
            break
        chunks.append(data)
        if b"\n" in data:
            break
    return b"".join(chunks).decode("utf-8", errors="replace").split("\n", 1)[0]


def main() -> int:
    _configure_logging()
    logger.info("loading model %s ...", config.MODEL)
    try:
        transcriber: Transcriber = MlxWhisperTranscriber()
    except Exception as exc:
        logger.error("failed to initialise transcriber: %s", exc)
        return 1
    logger.info("model ready")
    serve(WhisperDaemon(transcriber))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
