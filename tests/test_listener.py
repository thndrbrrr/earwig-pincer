"""The listener, with a stand-in detector."""

import json
import math
import wave

from earwig_pincer.listener import BLOCK_BYTES, Listener, seconds_to_bytes


class FakeDetector:
    """Gives the scores queued for the coming blocks, then 0."""

    def __init__(self):
        self.scores = []
        self.resets = 0

    def score(self, block):
        return {"zelda": self.scores.pop(0) if self.scores else 0.0}

    def reset(self):
        self.resets += 1


def block(n):
    """Return a block whose bytes say which block it is."""
    return bytes([n % 256]) * BLOCK_BYTES


def make(**kwargs):
    events = []
    detector = FakeDetector()
    return Listener(detector, events.append, **kwargs), detector, events


def kinds(events):
    return [event["event"] for event in events]


def test_flowing_once_and_positions():
    listener, _, events = make()
    for n in range(3):
        listener.audio(block(n))
    assert events == [{"event": "flowing", "position": 0}]
    assert listener.position == 3 * BLOCK_BYTES


def test_buffer_keeps_the_last_seconds():
    listener, _, _ = make(buffer_seconds=0.2)  # 6400 bytes: 2.5 blocks
    for n in range(10):
        listener.audio(block(n))
    assert len(listener.ring) == seconds_to_bytes(0.2)
    assert listener.buffer_start == 10 * BLOCK_BYTES - 6400
    assert bytes(listener.ring[-BLOCK_BYTES:]) == block(9)


def test_recording_from_the_past(tmp_path):
    listener, _, events = make()
    for n in range(5):
        listener.audio(block(n))
    path = str(tmp_path / "rec.raw")
    listener.start(path, 2 * BLOCK_BYTES)
    for n in range(5, 7):
        listener.audio(block(n))
    listener.stop()
    with open(path, "rb") as f:
        assert f.read() == b"".join(block(n) for n in range(2, 7))
    started, stopped = events[1], events[2]
    assert started == {"event": "started", "path": path, "from": 2 * BLOCK_BYTES,
                       "position": 5 * BLOCK_BYTES}
    assert stopped == {"event": "stopped", "path": path, "from": 2 * BLOCK_BYTES,
                       "bytes": 5 * BLOCK_BYTES}


def test_recording_from_now_and_clamped(tmp_path):
    listener, _, events = make(buffer_seconds=0.16)  # 2 blocks
    for n in range(5):
        listener.audio(block(n))
    path = str(tmp_path / "rec.raw")
    # From now
    listener.start(path)
    assert events[-1]["from"] == 5 * BLOCK_BYTES
    # Too far back: from the oldest audio kept; odd: a whole sample
    listener.start(path, 1)
    assert events[-2]["event"] == "stopped"
    assert events[-1]["from"] == 3 * BLOCK_BYTES
    listener.start(path, 4 * BLOCK_BYTES + 3)
    assert events[-1]["from"] == 4 * BLOCK_BYTES + 2
    # In the future: from now
    listener.start(path, 99 * BLOCK_BYTES)
    assert events[-1]["from"] == 5 * BLOCK_BYTES
    listener.close()
    assert events[-1]["event"] == "stopped"


def test_wake_word_and_refractory():
    listener, detector, events = make(threshold=0.5, refractory_seconds=0.3)
    detector.scores = [0.1, 0.9, 0.95, 0.9, 0.9, 0.9, 0.9]
    for n in range(7):
        listener.audio(block(n))
    wakes = [event for event in events if event["event"] == "wake"]
    # Once, at the end of the block that scored; then quiet for 0.3 s (3.75 blocks)
    assert wakes[0] == {"event": "wake", "model": "zelda", "score": 0.9,
                        "position": 2 * BLOCK_BYTES}
    assert [wake["position"] for wake in wakes] == [2 * BLOCK_BYTES, 6 * BLOCK_BYTES]
    assert detector.resets == 2


def test_wake_word_while_recording(tmp_path):
    listener, detector, events = make()
    path = str(tmp_path / "rec.raw")
    listener.audio(block(0))
    listener.start(path)
    detector.scores = [0.0, 0.0, 0.8]
    for n in range(1, 4):
        listener.audio(block(n))
    wake = events[-1]
    assert wake["event"] == "wake"
    # Where it is in the file
    assert wake["position"] - events[1]["from"] == 3 * BLOCK_BYTES


def test_commands(tmp_path):
    listener, _, events = make()
    listener.audio(block(0))
    path = str(tmp_path / "rec.raw")
    assert listener.command(json.dumps({"command": "start", "path": path, "from": 0}))
    assert events[-1]["event"] == "started"
    assert listener.command('{"command": "stop"}')
    assert events[-1]["event"] == "stopped"
    for bad in ["not json", "[1]", '{"command": "fly"}', '{"command": "start"}',
                '{"command": "start", "path": "x", "from": "now"}',
                json.dumps({"command": "start", "path": str(tmp_path / "no" / "such.raw")})]:
        assert listener.command(bad)
        assert events[-1]["event"] == "error", bad
    assert not listener.command('{"command": "quit"}')
    assert "started" not in kinds(events[3:])


def test_recording_wav(tmp_path):
    listener, _, events = make()
    for n in range(3):
        listener.audio(block(n))
    path = str(tmp_path / "rec.wav")
    assert listener.command(json.dumps({"command": "start", "path": path, "from": BLOCK_BYTES,
                                        "format": "wav"}))
    # Readable while recording, from the data chunk on, as Earwig reads it
    with open(path, "rb") as f:
        data = f.read()
    assert data.index(b"data") == 36
    assert data[44:] == block(1) + block(2)
    listener.audio(block(3))
    listener.stop()
    with wave.open(path, "rb") as f:
        assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (16000, 1, 2)
        assert f.readframes(f.getnframes()) == block(1) + block(2) + block(3)
    assert listener.command('{"command": "start", "path": "x", "format": "mp3"}')
    assert events[-1]["event"] == "error"


def test_recording_back(tmp_path):
    """back: from that many bytes before now, as far back as the audio kept."""
    listener, _, events = make()
    for n in range(4):
        listener.audio(block(n))
    path = str(tmp_path / "rec.raw")
    assert listener.command(json.dumps({"command": "start", "path": path, "back": BLOCK_BYTES}))
    assert events[-1]["from"] == 3 * BLOCK_BYTES
    assert listener.command(json.dumps({"command": "start", "path": path, "back": 10**9}))
    assert events[-1]["from"] == 0
    for bad in ({"back": -1}, {"back": "a"}, {"back": 0, "from": 0}):
        assert listener.command(json.dumps({"command": "start", "path": path, **bad}))
        assert events[-1]["event"] == "error"


def peaks(events):
    return [{k: v for k, v in event.items() if k != "event"}
            for event in events if event["event"] == "peak"]


def test_no_peaks_without_debug():
    listener, detector, events = make()
    detector.scores = [0.9, 0.95, 0.2]
    for n in range(3):
        listener.audio(block(n))
    listener.close()
    assert "peak" not in kinds(events)


def test_debug_peak_of_a_wake_word():
    """The wake word is reported as it crosses; its peak once the score falls."""
    listener, detector, events = make(threshold=0.5, refractory_seconds=0.1, debug_floor=math.inf)
    detector.scores = [0.3, 0.6, 0.97, 0.8, 0.4, 0.0]
    for n in range(6):
        listener.audio(block(n))
    assert kinds(events)[1:] == ["wake", "peak"]
    assert events[1]["score"] == 0.6
    # No second wake word while the first one's score stays high, past the refractory
    assert peaks(events) == [{"model": "zelda", "score": 0.97, "position": 3 * BLOCK_BYTES,
                              "from": BLOCK_BYTES, "to": 5 * BLOCK_BYTES, "wake": True}]
    # Reset as the score falls, not at the wake word
    assert detector.resets == 1


def test_debug_near_misses():
    listener, detector, events = make(threshold=0.5, debug_floor=0.2)
    detector.scores = [0.1, 0.3, 0.45, 0.1, 0.25]
    for n in range(5):
        listener.audio(block(n))
    listener.close()  # Reports the peak still rising
    assert "wake" not in kinds(events)
    assert [(p["score"], p["position"], p["wake"]) for p in peaks(events)] == [
        (0.45, 3 * BLOCK_BYTES, False), (0.25, 5 * BLOCK_BYTES, False)]
    assert detector.resets == 0


def test_scores_of_every_block():
    """Each block's score, to 4 significant figures; the detector never reset."""
    listener, detector, events = make(threshold=0.025, refractory_seconds=0.1, scores=True)
    detector.scores = [0.0012345, 0.03, 0.06, 0.01, 0.0, 0.04]
    for n in range(6):
        listener.audio(block(n))
    assert [(e["position"], e["scores"]) for e in events if e["event"] == "scores"] == [
        ((n + 1) * BLOCK_BYTES, {"zelda": score})
        for n, score in enumerate([0.001234, 0.03, 0.06, 0.01, 0.0, 0.04])]
    # Followed as with --debug: one wake word per rise, its peak reported
    assert [e["position"] for e in events if e["event"] == "wake"] == [
        2 * BLOCK_BYTES, 6 * BLOCK_BYTES]
    assert [(p["score"], p["wake"]) for p in peaks(events)] == [(0.06, True)]
    assert detector.resets == 0


def test_no_scores_without_the_option():
    listener, detector, events = make(debug_floor=0.1)
    detector.scores = [0.3]
    listener.audio(block(0))
    assert "scores" not in kinds(events)


# Speech, with a stand-in VAD

FRAME = BLOCK_BYTES // 2  # Two frames to a block, as Silero's


class FakeVAD:
    """Gives the scores queued for the coming frames, then 0."""

    name = "fake"
    frame_samples = 640

    def __init__(self):
        self.scores = []

    def score(self, frame):
        assert len(frame) == FRAME
        return self.scores.pop(0) if self.scores else 0.0


def make_speech(scores=(), wake_vad=None, debug=False, **kwargs):
    from earwig_pincer.speech import Speech

    events = []
    detector, vad = FakeDetector(), FakeVAD()
    vad.scores = list(scores)
    speech = Speech(vad, events.append, keep_bytes=seconds_to_bytes(3.0), debug=debug, **kwargs)
    listener = Listener(detector, events.append, speech=speech, wake_vad=wake_vad,
                        debug_floor=math.inf if debug else None)
    return listener, detector, vad, events


def feed(listener, frames):
    for n in range((frames + 1) // 2):
        listener.audio(block(n))


def speech_events(events):
    return [event for event in events if event["event"] in ("speech-start", "speech-end")]


def test_speech_start_and_end():
    # 0.12 s onset is 3 frames; 0.3 s hangover, 8 frames (7.5 rounded up)
    scores = [0.1, 0.6, 0.4, 0.9, 0.2, 0.36, 0.8] + [0.0] * 9
    listener, _, _, events = make_speech(scores)
    feed(listener, len(scores))
    assert speech_events(events) == [
        # Started at frame 1, once frames 1-3 had lasted the onset; heard in block 1
        {"event": "speech-start", "from": FRAME, "position": 2 * BLOCK_BYTES, "score": 0.633},
        # The pause at frame 4 is within the speech: under the end threshold, not for long
        {"event": "speech-end", "from": FRAME, "to": 7 * FRAME, "position": 8 * BLOCK_BYTES,
         "peak": 0.9, "mean": 0.543}]


def test_short_sounds_are_not_speech():
    scores = [0.9, 0.9, 0.1, 0.0, 0.99, 0.2, 0.0, 0.0]
    listener, _, _, events = make_speech(scores)
    feed(listener, len(scores))
    listener.close()
    assert speech_events(events) == []


def test_end_threshold_and_options():
    # Between the thresholds keeps speech going, but doesn't start it
    scores = [0.45, 0.45, 0.45, 0.45, 0.7, 0.45, 0.45, 0.2, 0.2]
    listener, _, _, events = make_speech(scores, threshold=0.6, end_threshold=0.4,
                                         onset_seconds=0.08, hangover_seconds=0.08)
    feed(listener, len(scores))
    assert [(e["event"], e["from"], e.get("to")) for e in speech_events(events)] == [
        ("speech-start", 4 * FRAME, None), ("speech-end", 4 * FRAME, 7 * FRAME)]
    assert listener.speech.settings() == {"model": "fake", "threshold": 0.6, "end_threshold": 0.4,
                                          "onset": 2560, "hangover": 2560, "frame": FRAME}


def test_default_end_threshold():
    from earwig_pincer.speech import end_threshold_for

    assert end_threshold_for(0.5) == 0.35
    assert end_threshold_for(0.1) == 0.01


def test_speech_going_on_ends_at_close():
    listener, _, _, events = make_speech([0.9] * 6)
    feed(listener, 6)
    listener.close()
    listener.close()
    assert [(e["event"], e["from"], e.get("to")) for e in speech_events(events)] == [
        ("speech-start", 0, None), ("speech-end", 0, 6 * FRAME)]


def test_wake_word_with_speech():
    listener, detector, _, events = make_speech([0.0, 0.0] + [0.9] * 8)
    detector.scores = [0.0, 0.0, 0.0, 0.0, 0.8]
    feed(listener, 10)
    wake = next(event for event in events if event["event"] == "wake")
    assert wake == {"event": "wake", "model": "zelda", "score": 0.8, "position": 5 * BLOCK_BYTES,
                    "speech": 2 * FRAME, "vad": 0.9}


def test_wake_word_just_after_speech_and_in_none():
    # Speech in frames 0-3, ending 0.32 s later; a wake word 0.4 s after it is still in it
    listener, detector, _, events = make_speech([0.9] * 4)
    detector.scores = [0.0] * 6 + [0.8]
    feed(listener, 14)
    wake = next(event for event in events if event["event"] == "wake")
    assert "speech-end" in kinds(events)
    assert wake["speech"] == 0
    # Long after: in no speech
    listener, detector, _, events = make_speech([0.9] * 4)
    detector.scores = [0.0] * 20 + [0.8]
    feed(listener, 42)
    wake = next(event for event in events if event["event"] == "wake")
    assert wake["speech"] is None and wake["vad"] == 0.0


def test_wake_vad_filters_wake_words():
    listener, detector, _, events = make_speech([0.2] * 10, wake_vad=0.5)
    detector.scores = [0.9, 0.9, 0.9]
    feed(listener, 6)
    assert "wake" not in kinds(events)
    assert detector.resets == 0
    # Over speech, it's reported
    listener, detector, _, events = make_speech([0.9] * 10, wake_vad=0.5)
    detector.scores = [0.0, 0.9]
    feed(listener, 4)
    assert "wake" in kinds(events)


def test_debug_vad_scores_and_peaks():
    listener, detector, _, events = make_speech([0.25, 0.5, 0.75, 1.0], debug=True)
    detector.scores = [0.6, 0.0]
    feed(listener, 4)
    assert [e for e in events if e["event"] == "vad"] == [
        {"event": "vad", "position": BLOCK_BYTES, "scores": [0.25, 0.5]},
        {"event": "vad", "position": 2 * BLOCK_BYTES, "scores": [0.75, 1.0]}]
    peak = next(event for event in events if event["event"] == "peak")
    assert peak["vad"] == 0.5


def test_recording_says_where_the_speech_is(tmp_path):
    # Speech in frames 2-9, then from 20 on
    listener, _, _, events = make_speech([0.0] * 2 + [0.9] * 8 + [0.0] * 10 + [0.9] * 4)
    feed(listener, 24)
    path = str(tmp_path / "rec.raw")
    listener.start(path, 0)
    assert events[-1]["speech"] == [[2 * FRAME, 10 * FRAME], [20 * FRAME, None]]
    listener.start(path, 12 * FRAME)
    assert events[-1]["speech"] == [[20 * FRAME, None]]


def test_no_speech_fields_without_vad(tmp_path):
    listener, detector, events = make()
    detector.scores = [0.9]
    listener.audio(block(0))
    listener.start(str(tmp_path / "rec.raw"))
    assert "speech" not in events[1] and "vad" not in events[1]
    assert "speech" not in events[2]
