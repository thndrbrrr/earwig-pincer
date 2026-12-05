"""The model files Pincer runs: where they're kept, and where they come from.

A model is looked for in the models directory, then where openWakeWord
downloads its own.  One that's missing is downloaded to the models
directory, unless downloading is turned off, and kept only if its SHA-256
is the one here.  A new model, or version of one, is a new file name, URL
and SHA-256 here; oww-models' checksums.sh gives the SHA-256 of its own.

A wake word is named by its name, as zelda, for its newest version here,
or by its file's name without .onnx, as zelda_v4, for that version.
"""

import hashlib
import os
from dataclasses import dataclass
from typing import Callable, Optional

from .detector import SetupError

OPENWAKEWORD = "https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/"
OWW_MODELS = "https://github.com/thndrbrrr/oww-models/raw/main/models/"


@dataclass(frozen=True)
class ModelFile:
    file: str
    url: str
    license: Optional[str]  # None: its source doesn't say
    sha256: str

    @property
    def versioned_name(self) -> str:
        """The name of this version of the model: its file's, without .onnx."""
        return self.file.removesuffix(".onnx")


def _openwakeword(file: str, license: Optional[str], sha256: str) -> ModelFile:
    return ModelFile(file, OPENWAKEWORD + file, license, sha256)


def _oww_models(file: str, sha256: str) -> ModelFile:
    return ModelFile(file, OWW_MODELS + file, "CC BY-NC-SA 4.0", sha256)


# Each wake word's versions, newest first
WAKE_WORDS = {
    "zelda": [
        _oww_models(
            "zelda_v5.onnx", "1732c3df310d74f2be56c8c4026fc5befe064844af03e805bbd7ffea92627763"),
        _oww_models(
            "zelda_v4.onnx", "f5ba99a437db9e6809fafaa3dade7c82239c49231d156e9dd6ec371e99157a18"),
    ],
    "alexa": [_openwakeword(
        "alexa_v0.1.onnx", "CC BY-NC-SA 4.0",
        "6ff566a01d12670e8d9e3c59da32651db1575d17272a601b7f8a39283dfbae3e")],
    "hey_jarvis": [_openwakeword(
        "hey_jarvis_v0.1.onnx", "CC BY-NC-SA 4.0",
        "94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb")],
    "hey_mycroft": [_openwakeword(
        "hey_mycroft_v0.1.onnx", "CC BY-NC-SA 4.0",
        "c2a311e8fa1338de89c31b3b46dc4dffd4af2f9a8d6ddead48893c2d301b1f18")],
    "hey_rhasspy": [_openwakeword(
        "hey_rhasspy_v0.1.onnx", "CC BY-NC-SA 4.0",
        "5a9b3ed3be2910e35780e097905aa9f35a9c10038df47914cf2b3ec4d670f6ea")],
    "timer": [_openwakeword(
        "timer_v0.1.onnx", "CC BY-NC-SA 4.0",
        "371e44535470a29248b3b8f1bbbbaf2525c86417fd8f75c67fcf02ae0b9626df")],
    "weather": [_openwakeword(
        "weather_v0.1.onnx", "CC BY-NC-SA 4.0",
        "8441da8e746899e8d969528d5bad5651cdd563079c05962788f77753041f60e7")],
}

DEFAULT_WAKE_WORD = "zelda"

VERSIONS = {model.versioned_name: model
            for versions in WAKE_WORDS.values() for model in versions}


def wake_word_named(name: str) -> Optional[ModelFile]:
    """Return the wake-word model NAME: a wake word's newest version, or a version."""
    if name in WAKE_WORDS:
        return WAKE_WORDS[name][0]
    return VERSIONS.get(name)


def wake_word_names() -> str:
    """The names a wake-word model can be given by, for a message."""
    return ", ".join(f"{name} ({', '.join(m.versioned_name for m in versions)})"
                     for name, versions in sorted(WAKE_WORDS.items()))


MELSPECTROGRAM = _openwakeword(
    "melspectrogram.onnx", None, "ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f")
EMBEDDING = _openwakeword(
    "embedding_model.onnx", None, "70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f")
SILERO_VAD = _openwakeword(
    "silero_vad.onnx", "MIT", "a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28")

ALL = [*VERSIONS.values(), MELSPECTROGRAM, EMBEDDING, SILERO_VAD]


def default_dir() -> str:
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(data, "earwig-pincer", "models")


def _openwakeword_dir() -> Optional[str]:
    try:
        import openwakeword
    except ImportError:
        return None
    return os.path.join(os.path.dirname(openwakeword.__file__), "resources", "models")


class Models:
    """Finds the model files in DIRECTORY, and if DOWNLOAD, downloads those missing.

    NOTIFY is called with each ModelFile before it's downloaded.
    """

    def __init__(self, directory: Optional[str] = None, download: bool = True,
                 notify: Optional[Callable[[ModelFile], None]] = None):
        self.directory = directory or default_dir()
        self.download = download
        self.notify = notify or (lambda model: None)

    def find(self, model: ModelFile) -> Optional[str]:
        """Return MODEL's file if it's there, else None."""
        for directory in (self.directory, _openwakeword_dir()):
            if directory and os.path.exists(path := os.path.join(directory, model.file)):
                return path
        return None

    def path(self, model: ModelFile) -> str:
        """Return MODEL's file, downloading it if it's missing and downloading is on."""
        if path := self.find(model):
            return path
        if not self.download:
            raise SetupError(f"{model.file} isn't in {self.directory}; download it there from "
                             f"{model.url}, or run: earwig-pincer --download-models")
        return self.fetch(model)

    def fetch(self, model: ModelFile) -> str:
        """Download MODEL to the models directory, and return its file."""
        import requests

        self.notify(model)
        os.makedirs(self.directory, exist_ok=True)
        path = os.path.join(self.directory, model.file)
        part = path + ".part"
        digest = hashlib.sha256()
        try:
            with requests.get(model.url, stream=True, timeout=30) as response:
                response.raise_for_status()
                with open(part, "wb") as f:
                    for chunk in response.iter_content(chunk_size=1 << 16):
                        digest.update(chunk)
                        f.write(chunk)
            # As for a missing file, which GitHub can answer with a web page
            if digest.hexdigest() != model.sha256:
                raise SetupError(f"what {model.url} serves isn't {model.file}: its SHA-256 is "
                                 f"{digest.hexdigest()}, not {model.sha256}")
            os.replace(part, path)
        except (requests.RequestException, OSError, SetupError) as err:
            if os.path.exists(part):
                os.remove(part)
            if isinstance(err, SetupError):
                raise
            raise SetupError(f"couldn't download {model.url}: {err}") from err
        return path

    def wake_word(self, spec: str) -> str:
        """Return the file of the wake-word model SPEC: a path, or a model's name.

        SPEC is a path if there's a file there, or it has a / or ends in .onnx.
        """
        if os.path.exists(spec):
            return spec
        if os.sep in spec or "/" in spec or spec.endswith(".onnx"):
            raise SetupError(f"no model file {spec!r}")
        model = wake_word_named(spec)
        if model is None:
            raise SetupError(f"no model file {spec!r}, nor a model of that name "
                             f"(they are: {wake_word_names()})")
        return self.path(model)
