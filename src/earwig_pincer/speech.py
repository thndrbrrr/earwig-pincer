"""Where speech starts and ends, from a voice activity detector's scores.

The detector scores each frame of the stream from 0 to 1.  Speech starts
where a frame scores the threshold or more and the frames after it stay at
the end threshold or more for the onset time; it ends at the last frame at
the end threshold or more, once the hangover time has passed without one.
Two thresholds keep a score hovering about one from starting and ending
speech over and over.  Positions are bytes on the listener's stream.
"""

from collections import deque
from collections.abc import Callable
from typing import Protocol

from .listener import RATE, SAMPLE_BYTES, seconds_to_bytes

WAKE_SLACK = seconds_to_bytes(0.5)  # A wake word is heard a little after its speech ends
RECENT_SECONDS = 1.0  # The scores looked at for a wake word


class Vad(Protocol):
    name: str
    frame_samples: int

    def score(self, frame: bytes) -> float:
        """Return the score from 0 to 1 of FRAME, the next frame_samples samples."""


def end_threshold_for(threshold: float) -> float:
    """The end threshold that goes with THRESHOLD, as Silero's own code takes it."""
    return max(threshold - 0.15, 0.01)


class Speech:
    """Scores the audio with VAD and emits speech-start and speech-end events.

    EMIT is called with each event, as the listener's.  The spans that
    ended in the last KEEP_BYTES of audio are kept, for a recording
    started in the past.  With DEBUG, the scores are emitted too.
    """

    def __init__(self, vad: Vad, emit: Callable[[dict], None], *, threshold: float = 0.5,
                 end_threshold: float | None = None, onset_seconds: float = 0.12,
                 hangover_seconds: float = 0.3, keep_bytes: int = 0, debug: bool = False):
        self.vad = vad
        self.emit = emit
        self.threshold = threshold
        self.end_threshold = end_threshold_for(threshold) if end_threshold is None else end_threshold
        self.onset = seconds_to_bytes(onset_seconds)
        self.hangover = seconds_to_bytes(hangover_seconds)
        self.keep = keep_bytes
        self.debug = debug
        self.frame_bytes = vad.frame_samples * SAMPLE_BYTES
        self.pending = bytearray()
        self.scored = 0  # The position up to which frames are scored
        # The speech being followed: its from, to, and scores; "started"
        # once it has lasted the onset time
        self.span: dict | None = None
        self.quiet: list = []  # Scores since its last speech, while started
        self.ended: deque = deque()  # (from, to) of the spans ended lately
        self.recent: deque = deque(maxlen=max(1, round(RECENT_SECONDS * RATE / vad.frame_samples)))

    def settings(self) -> dict:
        """What the ready event says of the detector."""
        return {"model": self.vad.name, "threshold": self.threshold,
                "end_threshold": round(self.end_threshold, 3), "onset": self.onset,
                "hangover": self.hangover, "frame": self.frame_bytes}

    @property
    def speaking(self) -> bool:
        return bool(self.span and self.span["started"])

    def audio(self, block: bytes, position: int) -> None:
        """Score BLOCK, the audio up to POSITION, frame by frame."""
        self.pending += block
        scores = []
        while len(self.pending) >= self.frame_bytes:
            frame = bytes(self.pending[:self.frame_bytes])
            del self.pending[:self.frame_bytes]
            score = self.vad.score(frame)
            scores.append(round(score, 3))
            self.recent.append(score)
            self.scored += self.frame_bytes
            self._frame(score, position)
        if self.debug and scores:
            self.emit({"event": "vad", "position": self.scored, "scores": scores})
        while self.ended and self.ended[0][1] < self.scored - self.keep:
            self.ended.popleft()

    def _frame(self, score: float, position: int) -> None:
        end = self.scored
        span = self.span
        if span is None:
            if score >= self.threshold:
                self.span = {"from": end - self.frame_bytes, "to": end, "sum": score,
                             "count": 1, "peak": score, "started": False}
                self._maybe_start(position)
        elif not span["started"]:
            if score >= self.end_threshold:
                self._extend(score, end)
                self._maybe_start(position)
            else:
                self.span = None  # Too short to be speech: a click, a knock
        elif score >= self.end_threshold:
            for quiet in self.quiet:  # A pause within the speech
                self._extend(quiet, end)
            self.quiet = []
            self._extend(score, end)
        else:
            self.quiet.append(score)
            if end - span["to"] >= self.hangover:
                self._end(position)

    def _extend(self, score: float, end: int) -> None:
        span = self.span
        span["to"] = end
        span["sum"] += score
        span["count"] += 1
        span["peak"] = max(span["peak"], score)

    def _maybe_start(self, position: int) -> None:
        span = self.span
        if span["to"] - span["from"] >= self.onset:
            span["started"] = True
            self.emit({"event": "speech-start", "from": span["from"], "position": position,
                       "score": round(span["sum"] / span["count"], 3)})

    def _end(self, position: int) -> None:
        span = self.span
        self.emit({"event": "speech-end", "from": span["from"], "to": span["to"],
                   "position": position, "peak": round(span["peak"], 3),
                   "mean": round(span["sum"] / span["count"], 3)})
        self.ended.append((span["from"], span["to"]))
        self.span = None
        self.quiet = []

    # For the listener

    def spans_since(self, position: int) -> list:
        """Return [from, to] of the speech after POSITION; to is None for speech going on."""
        spans = [[start, end] for start, end in self.ended if end > position]
        if self.speaking:
            spans.append([self.span["from"], None])
        return spans

    def wake_span(self, position: int) -> int | None:
        """Return where the speech a wake word heard at POSITION is in started, if any."""
        if self.speaking:
            return self.span["from"]
        if self.ended and position - self.ended[-1][1] <= WAKE_SLACK:
            return self.ended[-1][0]
        return None

    def recent_peak(self) -> float:
        """Return the highest score over the last second."""
        return round(max(self.recent, default=0.0), 3)

    def close(self, position: int) -> None:
        """End the speech going on, as the listener exits."""
        if self.speaking:
            self._end(position)
        self.span = None
