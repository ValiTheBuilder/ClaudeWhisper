# Contributing

Thanks for your interest in ClaudeWhisper! It's a small, focused macOS dictation
tool — contributions that keep it simple and local-first are very welcome.

## Development setup

```bash
git clone https://github.com/vali12345323/ClaudeWhisper.git
cd ClaudeWhisper
/opt/homebrew/bin/python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest        # should be green
```

You'll need macOS on Apple Silicon and `brew install sox` to run the full
pipeline.

## Guidelines

- **Keep it simple.** This is dictation, not an agent framework. New features
  should not add intent routing, app launching, or cloud calls.
- **Stay local.** Audio and transcripts must never leave the machine.
- **Tests first.** Add or update tests under `tests/`; the daemon must never
  crash on a bad request or malformed audio. Don't let tests touch the real
  model — inject a fake transcriber (see `tests/test_daemon.py`).
- **Small, focused modules** with explicit error handling and immutable data.
- Match the existing style (PEP 8, descriptive names, early returns).

## Pull requests

1. Branch off `main`.
2. Make your change with tests; run `pytest` (keep it green).
3. Use clear, conventional commit messages (`feat:`, `fix:`, `docs:`, …).
4. Open a PR describing the change and how you verified it.

## Reporting bugs

Open an issue using the bug report template. For audio/transcription problems,
please include the relevant lines from `~/Library/Logs/voicedaemon.log`.
