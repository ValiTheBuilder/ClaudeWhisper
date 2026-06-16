"""Robust WAV reading for the daemon.

Python's stdlib ``wave`` module rejects WAVE_FORMAT_EXTENSIBLE (tag 0xFFFE),
which is exactly what ``sox -d`` writes when the macOS input device delivers
32-bit samples. This module parses the RIFF chunks directly and supports PCM
(8/16/24/32-bit), IEEE float (32/64-bit), and the extensible wrapper, then
returns a mono float32 array resampled to Whisper's 16 kHz.
"""

from __future__ import annotations

import struct

WHISPER_SAMPLE_RATE = 16000

_FORMAT_PCM = 0x0001
_FORMAT_FLOAT = 0x0003
_FORMAT_EXTENSIBLE = 0xFFFE


def _parse_wav(path: str) -> tuple[tuple[int, int, int, int], bytes]:
    """Return ``((tag, channels, rate, bits), pcm_bytes)`` for a WAV file.

    Tolerant of an unfinalized ``data`` chunk size (falls back to the actual
    remaining bytes), which can happen if the recorder is killed mid-write.
    """
    with open(path, "rb") as handle:
        raw = handle.read()

    if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("not a RIFF/WAVE file")

    fmt: tuple[int, int, int, int] | None = None
    data: bytes | None = None
    pos, total = 12, len(raw)

    while pos + 8 <= total:
        chunk_id = raw[pos:pos + 4]
        chunk_size = struct.unpack_from("<I", raw, pos + 4)[0]
        body = pos + 8

        if chunk_id == b"fmt ":
            tag, channels, rate, _byte_rate, _block, bits = struct.unpack_from(
                "<HHIIHH", raw, body
            )
            if tag == _FORMAT_EXTENSIBLE and chunk_size >= 40:
                # The real format tag lives in the first 2 bytes of the
                # SubFormat GUID, 24 bytes into the fmt body.
                tag = struct.unpack_from("<H", raw, body + 24)[0]
            fmt = (tag, channels, rate, bits)
        elif chunk_id == b"data":
            available = total - body
            size = chunk_size if 0 < chunk_size <= available else available
            data = raw[body:body + size]
            break

        step = chunk_size + (chunk_size & 1)  # chunks are word-aligned
        if step <= 0:
            break
        pos = body + step

    if fmt is None or data is None:
        raise ValueError("missing fmt or data chunk")
    return fmt, data


def _decode_samples(tag: int, bits: int, data: bytes):
    """Decode raw PCM/float bytes into a float32 numpy array in [-1, 1]."""
    import numpy as np

    if tag == _FORMAT_FLOAT:
        if bits == 32:
            return np.frombuffer(data, dtype="<f4").astype(np.float32)
        if bits == 64:
            return np.frombuffer(data, dtype="<f8").astype(np.float32)
        raise ValueError(f"unsupported float bit depth: {bits}")

    if tag == _FORMAT_PCM:
        if bits == 16:
            return np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
        if bits == 32:
            return np.frombuffer(data, dtype="<i4").astype(np.float32) / 2147483648.0
        if bits == 8:
            return (np.frombuffer(data, dtype=np.uint8).astype(np.float32) - 128) / 128.0
        if bits == 24:
            raw = np.frombuffer(data, dtype=np.uint8)
            usable = (raw.size // 3) * 3
            triples = raw[:usable].reshape(-1, 3).astype(np.int32)
            vals = triples[:, 0] | (triples[:, 1] << 8) | (triples[:, 2] << 16)
            vals = np.where(vals & 0x800000, vals - (1 << 24), vals)
            return vals.astype(np.float32) / 8388608.0
        raise ValueError(f"unsupported PCM bit depth: {bits}")

    raise ValueError(f"unsupported WAV format tag: {tag}")


def load_wav_float32(path: str):
    """Load any common WAV as a mono float32 array at 16 kHz."""
    import numpy as np

    (tag, channels, rate, bits), data = _parse_wav(path)
    samples = _decode_samples(tag, bits, data)

    if channels > 1 and samples.size:
        usable = (samples.size // channels) * channels
        samples = samples[:usable].reshape(-1, channels).mean(axis=1)

    if rate != WHISPER_SAMPLE_RATE and samples.size > 0:
        target_len = int(round(samples.size * WHISPER_SAMPLE_RATE / rate))
        old_idx = np.linspace(0.0, 1.0, num=samples.size, endpoint=False)
        new_idx = np.linspace(0.0, 1.0, num=target_len, endpoint=False)
        samples = np.interp(new_idx, old_idx, samples)

    return samples.astype(np.float32)


def wav_duration_seconds(path: str) -> float:
    """Return the duration of a WAV file in seconds (0.0 if unreadable)."""
    try:
        (_tag, channels, rate, bits), data = _parse_wav(path)
    except (ValueError, OSError):
        return 0.0
    bytes_per_sample = channels * max(1, bits // 8)
    if rate <= 0 or bytes_per_sample <= 0:
        return 0.0
    return (len(data) / bytes_per_sample) / float(rate)
