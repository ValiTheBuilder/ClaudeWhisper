"""Tests for the robust WAV reader, incl. the 32-bit extensible regression."""

import struct
import wave

import pytest

from daemon.audio import load_wav_float32, wav_duration_seconds

# PCM SubFormat GUID: {00000001-0000-0010-8000-00AA00389B71}
_PCM_GUID = bytes.fromhex("0100000000001000800000aa00389b71")


def _write_pcm16_wav(path, seconds, rate=16000):
    """Standard 16-bit PCM WAV via stdlib (format tag 1)."""
    frames = int(seconds * rate)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(struct.pack("<" + "h" * frames, *([1000] * frames)))


def _write_extensible_pcm32_wav(path, seconds, rate=16000, channels=1):
    """32-bit WAVE_FORMAT_EXTENSIBLE PCM — what `sox -d` writes from a 32-bit
    input device, and what stdlib ``wave`` cannot read (the original bug)."""
    n = int(seconds * rate) * channels
    pcm = struct.pack("<" + "i" * n, *([100000] * n))
    bits, container = 32, 4
    byte_rate = rate * channels * container
    block_align = channels * container

    fmt_body = struct.pack(
        "<HHIIHH", 0xFFFE, channels, rate, byte_rate, block_align, bits
    )
    fmt_body += struct.pack("<H", 22)          # cbSize
    fmt_body += struct.pack("<H", bits)        # wValidBitsPerSample
    fmt_body += struct.pack("<I", 0)           # dwChannelMask
    fmt_body += _PCM_GUID                       # SubFormat

    fmt_chunk = b"fmt " + struct.pack("<I", len(fmt_body)) + fmt_body
    data_chunk = b"data" + struct.pack("<I", len(pcm)) + pcm
    riff = b"WAVE" + fmt_chunk + data_chunk
    with open(str(path), "wb") as handle:
        handle.write(b"RIFF" + struct.pack("<I", len(riff)) + riff)


def test_reads_standard_pcm16(tmp_path):
    wav = tmp_path / "a.wav"
    _write_pcm16_wav(wav, seconds=1.0)
    audio = load_wav_float32(str(wav))
    assert audio.dtype.name == "float32"
    assert audio.shape[0] == 16000


def test_reads_32bit_extensible_regression(tmp_path):
    # This format made the stdlib wave module raise "unknown format: 65534",
    # which the daemon reported as 0.0s and discarded. It must now read fine.
    wav = tmp_path / "ext.wav"
    _write_extensible_pcm32_wav(wav, seconds=2.0)

    # stdlib wave still rejects it...
    with pytest.raises(wave.Error):
        wave.open(str(wav), "rb")

    # ...but our reader handles it.
    audio = load_wav_float32(str(wav))
    assert audio.dtype.name == "float32"
    assert audio.shape[0] == 32000
    assert wav_duration_seconds(str(wav)) == pytest.approx(2.0, abs=0.01)


def test_duration_nonzero_for_extensible(tmp_path):
    wav = tmp_path / "ext.wav"
    _write_extensible_pcm32_wav(wav, seconds=1.5)
    assert wav_duration_seconds(str(wav)) > 1.0


def test_duration_zero_for_missing_file(tmp_path):
    assert wav_duration_seconds(str(tmp_path / "nope.wav")) == 0.0


def test_resamples_8k_to_16k(tmp_path):
    wav = tmp_path / "b.wav"
    _write_pcm16_wav(wav, seconds=1.0, rate=8000)
    assert load_wav_float32(str(wav)).shape[0] == 16000


def test_stereo_is_downmixed(tmp_path):
    wav = tmp_path / "stereo.wav"
    _write_extensible_pcm32_wav(wav, seconds=1.0, channels=2)
    # 1s stereo -> 1s mono at 16 kHz.
    assert load_wav_float32(str(wav)).shape[0] == 16000
