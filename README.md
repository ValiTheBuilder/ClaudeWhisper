<div align="center">

# 🎙️ ClaudeWhisper

**Hold a hotkey, speak, release — the text types itself wherever your cursor is.**

Fully local push-to-talk dictation with Whisper Large V3 on Apple Silicon.
No cloud, no accounts — audio never leaves your Mac.

![macOS](https://img.shields.io/badge/macOS-Apple_Silicon-000000?style=for-the-badge&logo=apple&logoColor=white)
![Python](https://img.shields.io/badge/python-3.11-3670A0?style=for-the-badge&logo=python&logoColor=ffdd54)
![Lua](https://img.shields.io/badge/Hammerspoon-Lua-2C2D72?style=for-the-badge&logo=lua&logoColor=white)
![Whisper](https://img.shields.io/badge/Whisper-Large_V3-412991?style=for-the-badge&logo=openai&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-3da639?style=for-the-badge)
![Tests](https://img.shields.io/badge/tests-passing-2ea44f?style=for-the-badge&logo=pytest&logoColor=white)

</div>

## Table of Contents

- [How it works](#how-it-works)
- [Requirements](#requirements)
- [Install](#install)
- [Usage](#usage)
- [Configuration](#configuration)
- [Daemon protocol](#daemon-protocol)
- [Development](#development)
- [Project layout](#project-layout)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)

```
⌘⇧Space halten → sprechen → loslassen
        │
        ▼
  sox → /tmp/voice_input.wav (16 kHz mono)
        │
        ▼
  Whisper Daemon (mlx-whisper, Modell permanent im RAM)
        │
        ▼
  Hammerspoon tippt den Text dort ein, wo der Cursor steht
```

No intent routing, no folders, no app launching — just dictation into whatever
text field is focused (browser, editor, terminal, chat, …).

## How it works

| Layer | Tech | Role |
|-------|------|------|
| Hotkey + recording + typing | Hammerspoon (Lua) | Push-to-talk, types result at cursor |
| Audio | `sox` | 16 kHz mono WAV |
| Transcription daemon | Python + `mlx-whisper` | Holds Whisper Large V3 in RAM |
| IPC | Unix domain socket (`/tmp/whisper.sock`) | Hammerspoon ↔ daemon |
| Autostart | `launchd` LaunchAgent | Daemon starts at login |

## Requirements

- macOS on Apple Silicon
- [Homebrew](https://brew.sh)
- Python 3.11 (`brew install python@3.11`)

## Install

```bash
cd ~/coding/ClaudeWhisper
bash scripts/install.sh
```

The installer installs `sox`, `terminal-notifier`, and Hammerspoon; creates the
venv; symlinks `hammerspoon/init.lua`; and loads the autostart LaunchAgent.

### Grant two permissions (required)

Hammerspoon needs these — without them nothing happens:

1. **Microphone** — to record your voice
   System Settings → Privacy & Security → **Microphone** → enable **Hammerspoon**
2. **Accessibility** — to type the text into the focused field
   System Settings → Privacy & Security → **Accessibility** → enable **Hammerspoon**

Then reload Hammerspoon (menu bar → Reload Config). The first transcription
downloads Whisper Large V3 (~3 GB), cached afterwards.

## Usage

1. Click into any text field.
2. Hold **⌘⇧Space**, speak, release.
3. The transcribed text is typed in at the cursor.

Recordings shorter than `0.5 s` are ignored (avoids Whisper hallucinating from
silence).

## Configuration

Daemon settings live in [`daemon/config.py`](daemon/config.py), overridable via
environment variables:

| Variable | Default | Purpose |
|----------|---------|---------|
| `VOICE_MODEL` | `mlx-community/whisper-large-v3-mlx` | Whisper model |
| `VOICE_LANGUAGE` | `de` | Transcription language |
| `VOICE_MIN_AUDIO_SECONDS` | `0.5` | Discard shorter recordings |

Hotkey, sounds, and paths live at the top of
[`hammerspoon/init.lua`](hammerspoon/init.lua).

## Daemon protocol

```bash
printf 'ping\n'       | nc -U /tmp/whisper.sock   # {"ok": true, "type": "pong"}
echo  transcribe      | nc -U /tmp/whisper.sock   # {"ok": true, "type": "transcribed", "transcript": "..."}
```

## Development

```bash
.venv/bin/python -m pytest        # run the test suite
bash scripts/start_daemon.sh      # run the daemon in the foreground
tail -f ~/Library/Logs/voicedaemon.log
```

## Project layout

```
daemon/
  config.py            # paths, model settings (single source of truth)
  audio.py             # robust RIFF/WAV reader (handles sox's 32-bit extensible)
  whisper_daemon.py    # socket server + transcription
  tech_vocabulary.txt  # Whisper initial_prompt (improves tech-term accuracy)
hammerspoon/init.lua   # hotkey + sox recording + types result at cursor
scripts/               # install.sh, start_daemon.sh, LaunchAgent plist
tests/                 # pytest suite
```

## Troubleshooting

- **Nothing happens** → Grant **Microphone** + **Accessibility** to Hammerspoon,
  then reload Hammerspoon.
- **Hotkey conflict** → Change `hotkeyKey` / `hotkeyMods` at the top of `init.lua`.
- **"Voice Daemon nicht erreichbar"** → `launchctl list | grep voicedaemon`;
  check `~/Library/Logs/voicedaemon.log`.
- **Short recordings ignored** → adjust `VOICE_MIN_AUDIO_SECONDS`.

## Contributing

Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). The guiding
principle is **keep it simple and local-first**: no cloud calls, no scope creep.

## License

Distributed under the MIT License. See [LICENSE](LICENSE) for details.
