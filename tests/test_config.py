"""Sanity tests for configuration values."""

from daemon import config


def test_vocabulary_loads_and_mentions_tech_terms():
    vocab = config.read_vocabulary()
    assert "FastAPI" in vocab
    assert "Claude Code" in vocab


def test_socket_and_audio_paths_are_set():
    assert config.SOCKET_PATH.endswith(".sock")
    assert config.AUDIO_PATH.endswith(".wav")


def test_sample_rate_matches_whisper_native():
    assert config.SAMPLE_RATE == 16000
    assert config.CHANNELS == 1
