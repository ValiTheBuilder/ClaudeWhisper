# Security Policy

## Local-first by design

ClaudeWhisper runs entirely on your machine. Audio is recorded to a local temp
file, transcribed locally by Whisper (mlx-whisper), and the text is typed into
the focused app. **No audio, transcript, or telemetry is sent anywhere.**

## Permissions it requires

- **Microphone** (Hammerspoon) — to record your voice.
- **Accessibility** (Hammerspoon) — to type the transcribed text at the cursor.

These are granted by you in macOS System Settings and can be revoked at any time.

## Reporting a vulnerability

If you find a security issue, please **do not open a public issue**. Email the
maintainer or open a private security advisory on GitHub. You can expect an
initial response within a few days.

## Scope notes

- The daemon listens only on a local Unix domain socket (`/tmp/whisper.sock`,
  mode `0600`) — not on any network port.
- The daemon never executes transcript content; it only returns text.
