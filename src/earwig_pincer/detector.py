"""The wake-word detector, openWakeWord."""

import numpy as np


class SetupError(Exception):
    """Something to install or set up before listening."""


class OpenWakeWord:
    """Scores audio for the wake-word models in the files PATHS.

    MELSPECTROGRAM and EMBEDDING are the files of the feature models they all need.
    """

    def __init__(self, paths: list, melspectrogram: str, embedding: str):
        from openwakeword.model import Model

        self.model = Model(wakeword_models=paths, inference_framework="onnx",
                           melspec_model_path=melspectrogram, embedding_model_path=embedding)
        self.names = list(self.model.models)

    def score(self, block: bytes) -> dict:
        return self.model.predict(np.frombuffer(block, dtype=np.int16))

    def reset(self) -> None:
        self.model.reset()
