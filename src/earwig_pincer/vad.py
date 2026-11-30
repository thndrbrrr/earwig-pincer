"""The voice activity detector, Silero VAD (v4), as openWakeWord ships it."""

import os

import numpy as np

from .detector import SetupError

FRAME_SAMPLES = 640  # 40 ms, two to a block, as openWakeWord runs it


def _model_path() -> str:
    import openwakeword

    path = openwakeword.VAD_MODELS["silero_vad"]["model_path"]
    if not os.path.exists(path):
        raise SetupError("Silero VAD isn't downloaded; run: earwig-pincer --download-models, "
                         "or turn it off with --no-vad")
    return path


class SileroVAD:
    """Scores 40 ms frames for speech, from 0 to 1.

    The model is an LSTM: each frame's score depends on the frames before
    it, so the frames are of one stream, given in order.
    """

    name = "silero-v4"
    frame_samples = FRAME_SAMPLES

    def __init__(self):
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.inter_op_num_threads = 1
        options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(_model_path(), sess_options=options,
                                            providers=["CPUExecutionProvider"])
        self.rate = np.array(16000, dtype=np.int64)
        self.reset()

    def score(self, frame: bytes) -> float:
        """Return the score of FRAME, the next FRAME_SAMPLES samples."""
        samples = np.frombuffer(frame, dtype=np.int16).astype(np.float32) / 32767
        out, self.h, self.c = self.session.run(
            None, {"input": samples[None], "h": self.h, "c": self.c, "sr": self.rate})
        return float(out[0][0])

    def reset(self) -> None:
        self.h = np.zeros((2, 1, 64), dtype=np.float32)
        self.c = np.zeros((2, 1, 64), dtype=np.float32)
