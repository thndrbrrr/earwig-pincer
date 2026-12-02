"""Silero VAD itself, if it's downloaded."""

import pytest


def _vad():
    from earwig_pincer import models
    from earwig_pincer.vad import SileroVAD

    path = models.Models().find(models.SILERO_VAD)
    if not path:
        pytest.skip("Silero VAD isn't downloaded")
    try:
        return SileroVAD(path)
    except ImportError as err:
        pytest.skip(str(err))


def test_silence_is_not_speech():
    vad = _vad()
    silence = bytes(vad.frame_samples * 2)
    assert max(vad.score(silence) for _ in range(25)) < 0.1
