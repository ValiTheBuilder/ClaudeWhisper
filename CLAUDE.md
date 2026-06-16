# CLAUDE.md

Guidance for Claude Code (and humans) working in this repository.

## What this is

ClaudeWhisper is a local push-to-talk **voice dictation** tool for macOS on
Apple Silicon. Hold ⌘⇧Space, speak, release → the transcribed text is typed in
wherever the cursor currently is. Transcription is fully local (Whisper Large
V3 via mlx-whisper); nothing leaves the machine.

## Architecture

```
Hammerspoon (hotkey + sox recording + types result at cursor)
      │  echo transcribe | nc -U /tmp/whisper.sock
      ▼
whisper_daemon.py (launchd agent, holds Whisper Large V3 in RAM)
      │  reads /tmp/voice_input.wav → transcript
      ▼
returns {"ok": true, "type": "transcribed", "transcript": "..."}
```

- `daemon/whisper_daemon.py` — Unix-socket server; one JSON line per request.
  Protocol: `ping` → `pong`; `transcribe [path]` → transcript.
- `daemon/audio.py` — **robust RIFF/WAV parser**. Do not replace with stdlib
  `wave`: `sox -d` writes 32-bit `WAVE_FORMAT_EXTENSIBLE` (tag 0xFFFE) that
  `wave` rejects. This module handles PCM/float/extensible, any bit depth,
  stereo→mono, and resamples to 16 kHz.
- `daemon/config.py` — single source of truth (paths, model, language).
- `daemon/tech_vocabulary.txt` — Whisper `initial_prompt` for tech terms.
- `hammerspoon/init.lua` — hotkey, `sox` recording, types result via
  `hs.eventtap.keyStrokes`.
- `scripts/` — `install.sh`, `start_daemon.sh`, LaunchAgent plist.

## Common commands

```bash
.venv/bin/python -m pytest        # run tests
bash scripts/start_daemon.sh      # run the daemon in the foreground
bash scripts/install.sh           # full install (Homebrew + venv + autostart)
tail -f ~/Library/Logs/voicedaemon.log
printf 'ping\n' | nc -U /tmp/whisper.sock
```

## Conventions

- Python 3.11, standard library first; only hard dep is `mlx-whisper` + `numpy`.
- Immutable data, small focused modules, explicit error handling — the daemon
  must never crash on a bad request or bad audio.
- Tests must not touch the real model: inject a fake transcriber.
- Keep it simple — this is dictation, not an agent. No intent routing, no app
  launching.

## Gotchas

- The daemon decodes WAVs itself to avoid mlx-whisper's ffmpeg dependency.
- Hammerspoon needs **Microphone** + **Accessibility** permissions (macOS,
  user-granted only). Without them: silent recordings / no typing.
- Newly granted Accessibility may require restarting Hammerspoon.
