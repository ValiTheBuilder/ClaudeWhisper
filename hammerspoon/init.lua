-- ClaudeWhisper — Hammerspoon hotkey + push-to-talk dictation.
--
-- Hold ⌘⇧Space to record, release to transcribe. Audio is captured with `sox`
-- to /tmp/voice_input.wav (16 kHz mono), the Whisper daemon transcribes it, and
-- the resulting text is typed in wherever the cursor currently is — like
-- dictation. No intent routing, no folders, no app launching.
--
-- Install: symlink or copy this file to ~/.hammerspoon/init.lua, then reload
-- Hammerspoon (menu bar → Reload Config).

local M = {}

-- ---------------------------------------------------------------------------
-- Configuration (keep paths in sync with daemon/config.py)
-- ---------------------------------------------------------------------------
local CONFIG = {
  hotkeyMods = { "cmd", "shift" },
  hotkeyKey = "space",
  audioPath = "/tmp/voice_input.wav",
  socketPath = "/tmp/whisper.sock",
  sampleRate = 16000,
  channels = 1,
  debounceSeconds = 0.2,
  flushDelay = 0.3, -- let sox finish writing the WAV header after terminate
  soxPath = "/opt/homebrew/bin/sox",
  ncPath = "/usr/bin/nc",
  startSound = "/System/Library/Sounds/Tink.aiff",
  stopSound = "/System/Library/Sounds/Pop.aiff",
  errorSound = "/System/Library/Sounds/Basso.aiff",
  enableSounds = true,
}

-- ---------------------------------------------------------------------------
-- Internal state
-- ---------------------------------------------------------------------------
local state = {
  recording = false,
  recordTask = nil,
  lastTrigger = 0,
}

-- ---------------------------------------------------------------------------
-- Helpers
-- ---------------------------------------------------------------------------
local function playSound(path)
  if not CONFIG.enableSounds then return end
  local sound = hs.sound.getByFile(path)
  if sound then sound:play() end
end

local function notify(title, text)
  hs.notify.new({ title = title, informativeText = text }):send()
end

-- Type the given text wherever the cursor currently is. Requires Accessibility
-- permission for Hammerspoon (System Settings → Privacy & Security).
local function typeAtCursor(text)
  if text == nil then return end
  -- Whisper occasionally returns leading/trailing whitespace; trim it.
  text = text:gsub("^%s+", ""):gsub("%s+$", "")
  if text == "" then return end
  hs.eventtap.keyStrokes(text)
end

-- Ask the daemon to transcribe the recorded WAV, then type the result.
local function transcribeAndInsert()
  local shellCmd = "echo transcribe | " .. CONFIG.ncPath .. " -U " .. CONFIG.socketPath
  local task = hs.task.new("/bin/sh", function(exitCode, stdout, _stderr)
    if exitCode ~= 0 or stdout == nil or stdout == "" then
      playSound(CONFIG.errorSound)
      notify("Voice Daemon nicht erreichbar", "Läuft der whisper_daemon?")
      return
    end
    local ok, decoded = pcall(hs.json.decode, stdout)
    if not ok or type(decoded) ~= "table" then
      playSound(CONFIG.errorSound)
      notify("Unerwartete Antwort", tostring(stdout))
      return
    end
    if decoded.type == "transcribed" then
      typeAtCursor(decoded.transcript)
    elseif decoded.type == "discarded" then
      -- Recording too short; stay silent (no text to insert).
    elseif decoded.type == "error" then
      playSound(CONFIG.errorSound)
      notify("Fehler bei Transkription", decoded.error or "unbekannt")
    end
  end, { "-c", shellCmd })
  task:start()
end

-- ---------------------------------------------------------------------------
-- Recording lifecycle (push-to-talk)
-- ---------------------------------------------------------------------------
local function startRecording()
  if state.recording then return end
  local now = hs.timer.secondsSinceEpoch()
  if (now - state.lastTrigger) < CONFIG.debounceSeconds then return end
  state.lastTrigger = now

  state.recording = true
  playSound(CONFIG.startSound)

  state.recordTask = hs.task.new(CONFIG.soxPath, nil, {
    "-d",
    "-r", tostring(CONFIG.sampleRate),
    "-c", tostring(CONFIG.channels),
    CONFIG.audioPath,
  })
  state.recordTask:start()
end

local function stopRecording()
  if not state.recording then return end
  state.recording = false
  playSound(CONFIG.stopSound)

  if state.recordTask then
    state.recordTask:terminate()
    state.recordTask = nil
  end

  hs.timer.doAfter(CONFIG.flushDelay, transcribeAndInsert)
end

-- ---------------------------------------------------------------------------
-- Permission check + hotkey binding
-- ---------------------------------------------------------------------------
local function ensureAccessibility()
  -- Typing into the focused app needs Accessibility. The `true` argument pops
  -- the system prompt the first time so the user can grant it.
  if not hs.accessibilityState() then
    hs.accessibilityState(true)
    notify("Bedienungshilfen aktivieren",
      "Aktiviere Hammerspoon unter Systemeinstellungen → Datenschutz → Bedienungshilfen")
  end
end

function M.bind()
  ensureAccessibility()
  hs.hotkey.bind(CONFIG.hotkeyMods, CONFIG.hotkeyKey, startRecording, stopRecording)
  notify("ClaudeWhisper", "Hotkey aktiv: ⌘⇧Space halten zum Diktieren")
end

M.CONFIG = CONFIG
M.bind()

return M
