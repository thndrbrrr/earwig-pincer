"""The program, on speech made by macOS's say, with the default model, zelda."""

import json
import shutil
import subprocess
import sys
import wave

import pytest


def _have_model():
    try:
        from earwig_pincer import models
    except ImportError:
        return False
    store = models.Models()
    return all(store.find(model) for model in (models.wake_word_named(models.DEFAULT_WAKE_WORD),
                                               models.MELSPECTROGRAM, models.EMBEDDING,
                                               models.SILERO_VAD))


def _zelda():
    try:
        from earwig_pincer import models
    except ImportError:
        return None
    return models.wake_word_named(models.DEFAULT_WAKE_WORD).versioned_name


ZELDA = _zelda()  # The newest version's name, as events give it

pytestmark = pytest.mark.skipif(
    not (shutil.which("say") and shutil.which("sox") and _have_model()),
    reason="needs say, sox, the zelda model and Silero VAD")


@pytest.fixture
def speech(tmp_path):
    """Return a WAV file: a sentence, then "Zelda, delete that line"."""
    aiff = tmp_path / "speech.aiff"
    wav = tmp_path / "speech.wav"
    subprocess.run(["say", "-v", "Samantha", "-o", str(aiff),
                    "This is a sentence before. [[slnc 1200]] Zelda, delete that line. [[slnc 1500]]"],
                   check=True)
    subprocess.run(["sox", str(aiff), "-r", "16000", "-c", "1", "-b", "16", str(wav)], check=True)
    return wav


def listen(*args):
    return subprocess.Popen([sys.executable, "-m", "earwig_pincer", "--no-download", *args],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            text=True, bufsize=1)


def events_until(proc, kind):
    seen = []
    for line in proc.stdout:
        seen.append(json.loads(line))
        if seen[-1]["event"] == kind:
            return seen
    raise AssertionError(f"no {kind} event in {seen}; stderr: {proc.stderr.read()}")


def test_hands_over_from_before_the_wake_word(speech, tmp_path):
    """On the wake word, a recording started 1.5 s back holds it and what follows."""
    proc = listen("--input", str(speech), "--realtime")
    try:
        events = events_until(proc, "wake")
        assert [e["event"] for e in events[:2]] == ["ready", "flowing"]
        assert events[0]["models"] == [ZELDA]
        assert events[0]["vad"]["model"] == "silero-v4"
        wake = events[-1]
        before = [e for e in events if e["event"] == "speech-end"]
        path = tmp_path / "rec.raw"
        proc.stdin.write(json.dumps({"command": "start", "path": str(path),
                                     "from": wake["position"] - 48000}) + "\n")
        events = events_until(proc, "end")
        started = next(e for e in events if e["event"] == "started")
        assert started["from"] == wake["position"] - 48000
        after = [e for e in events if e["event"] == "speech-end"]
        proc.stdin.close()
        assert proc.wait(timeout=10) == 0
    finally:
        proc.kill()
    with wave.open(str(speech), "rb") as f:
        audio = f.readframes(f.getnframes())
    recorded = path.read_bytes()
    # The recording is the audio from 1.5 s before the wake word on, to the end
    assert recorded == audio[started["from"]:started["from"] + len(recorded)]
    assert len(recorded) >= len(audio) - started["from"] - 2560
    # The wake word was heard about where it ends in the sentence: after "before."
    assert 2.5 < wake["position"] / 32000 < 4.5
    # Speech: the sentence, ended before the wake word; then the command, the wake word in it
    assert len(before) == 1 and len(after) == 1
    sentence, command = before[0], after[0]
    assert sentence["from"] < 0.3 * 32000 and 1.0 < sentence["to"] / 32000 < 2.0
    assert sentence["to"] < command["from"] == wake["speech"] < wake["position"] < command["to"]
    assert command["to"] < len(audio) - 32000  # The 1.5 s of silence at the end isn't speech
    assert wake["vad"] > 0.5 and command["mean"] > 0.5
    # The recording says it started within the sentence's silence, with the command going on
    assert started["speech"] == [[command["from"], None]]


def test_no_vad(speech):
    proc = listen("--input", str(speech), "--no-vad")
    try:
        events = events_until(proc, "end")
    finally:
        proc.kill()
    assert events[0]["vad"] is None
    assert "wake" in [e["event"] for e in events]
    assert not [e for e in events if e["event"].startswith("speech")]
    assert all("speech" not in e for e in events)


def test_scores(speech):
    """--scores reports every block's score, the VAD's too, and the wake word's peak."""
    proc = listen("--input", str(speech), "--scores")
    try:
        events = events_until(proc, "end")
    finally:
        proc.kill()
    scores = [e for e in events if e["event"] == "scores"]
    assert len(scores) == events[-1]["position"] // 2560
    assert [e["position"] for e in scores] == [2560 * (n + 1) for n in range(len(scores))]
    wake = next(e for e in events if e["event"] == "wake")
    at_wake = next(e for e in scores if e["position"] == wake["position"])
    assert at_wake["scores"][ZELDA] >= 0.5
    assert "peak" in [e["event"] for e in events] and "vad" in [e["event"] for e in events]


def test_unknown_device():
    proc = listen("--device", "No such microphone, surely")
    out, _ = proc.communicate(timeout=60)
    assert proc.returncode == 1
    assert json.loads(out.splitlines()[-1])["event"] == "error"


def test_stdin_closing_quits(speech):
    proc = listen("--input", str(speech), "--realtime")
    events_until(proc, "flowing")
    proc.stdin.close()
    assert proc.wait(timeout=10) == 0
