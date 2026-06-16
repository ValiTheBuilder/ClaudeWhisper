"""Tests for the daemon command handling, WAV checks, and socket protocol."""

import json
import socket
import struct
import threading
import wave

from daemon.whisper_daemon import WhisperDaemon, serve

# WAV decoding/duration is covered in test_audio.py.


class FakeTranscriber:
    """Deterministic transcriber so tests never touch the real model."""

    def __init__(self, text: str):
        self._text = text
        self.calls = 0

    def transcribe(self, audio_path: str) -> str:
        self.calls += 1
        return self._text


def _write_wav(path, seconds: float, rate: int = 16000) -> None:
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(struct.pack("<" + "h" * frames, *([0] * frames)))


# --- Command handling -------------------------------------------------------
def test_ping_returns_pong():
    daemon = WhisperDaemon(FakeTranscriber("ignored"))
    assert daemon.handle_command("ping") == {"ok": True, "type": "pong"}


def test_empty_command_is_error():
    daemon = WhisperDaemon(FakeTranscriber("ignored"))
    assert daemon.handle_command("")["error"] == "empty_command"


def test_unknown_command_is_error():
    daemon = WhisperDaemon(FakeTranscriber("ignored"))
    resp = daemon.handle_command("frobnicate")
    assert resp["ok"] is False
    assert resp["error"].startswith("unknown_command")


def test_transcribe_missing_audio():
    daemon = WhisperDaemon(FakeTranscriber("ignored"))
    resp = daemon.handle_command("transcribe /does/not/exist.wav")
    assert resp["error"] == "audio_not_found"


def test_short_recording_is_discarded(tmp_path):
    wav_path = tmp_path / "short.wav"
    _write_wav(wav_path, seconds=0.2)
    daemon = WhisperDaemon(FakeTranscriber("egal"))
    resp = daemon.handle_command(f"transcribe {wav_path}")
    assert resp["type"] == "discarded"
    assert resp["reason"] == "too_short"


def test_transcribe_returns_plain_text(tmp_path):
    wav_path = tmp_path / "ok.wav"
    _write_wav(wav_path, seconds=1.0)

    daemon = WhisperDaemon(FakeTranscriber("Hallo Welt das ist ein Test"))
    resp = daemon.handle_command(f"transcribe {wav_path}")

    assert resp["ok"] is True
    assert resp["type"] == "transcribed"
    assert resp["transcript"] == "Hallo Welt das ist ein Test"
    # The simplified daemon only transcribes — no intent/action keys.
    assert "intent" not in resp
    assert "action" not in resp


def test_transcribe_empty_audio_returns_empty_transcript(tmp_path):
    wav_path = tmp_path / "ok.wav"
    _write_wav(wav_path, seconds=1.0)

    daemon = WhisperDaemon(FakeTranscriber(""))
    resp = daemon.handle_command(f"transcribe {wav_path}")

    assert resp["ok"] is True
    assert resp["transcript"] == ""


def test_transcription_failure_does_not_crash(tmp_path):
    wav_path = tmp_path / "ok.wav"
    _write_wav(wav_path, seconds=1.0)

    class Boom:
        def transcribe(self, _path):
            raise RuntimeError("model exploded")

    daemon = WhisperDaemon(Boom())
    resp = daemon.handle_command(f"transcribe {wav_path}")
    assert resp["ok"] is False
    assert resp["error"].startswith("transcribe_failed")


# --- Socket round-trip ------------------------------------------------------
def test_socket_ping_roundtrip():
    # Use a short /tmp path: macOS AF_UNIX paths are capped at ~104 chars,
    # and pytest's tmp_path is too deep.
    import os
    sock_path = f"/tmp/whisper_test_{os.getpid()}.sock"
    daemon = WhisperDaemon(FakeTranscriber("ignored"))

    server_thread = threading.Thread(
        target=serve, args=(daemon, sock_path), daemon=True
    )
    server_thread.start()

    # Wait for the socket file to appear.
    import time
    for _ in range(50):
        try:
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.connect(sock_path)
            break
        except OSError:
            time.sleep(0.05)
    else:
        pytest.fail("daemon socket never came up")

    with client:
        client.sendall(b"ping\n")
        data = client.recv(4096)

    assert json.loads(data.decode())["type"] == "pong"
