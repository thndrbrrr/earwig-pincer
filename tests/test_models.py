"""Finding and downloading model files, without the network."""

import hashlib
import json
import re
import subprocess
import sys

import pytest
import requests

from earwig_pincer import models
from earwig_pincer.detector import SetupError

BYTES = b"\x08onnxbytes"
MODEL = models.ModelFile("test_v1.onnx", "https://example.invalid/test_v1.onnx", "MIT",
                         hashlib.sha256(BYTES).hexdigest())


class FakeResponse:
    def __init__(self, chunks, status=200):
        self.chunks = chunks
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def raise_for_status(self):
        if self.status != 200:
            raise requests.HTTPError(f"{self.status} for url")

    def iter_content(self, chunk_size):
        for chunk in self.chunks:
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk


@pytest.fixture
def get(monkeypatch):
    """Stands in for requests.get: answers with get.response, and keeps the URLs in get.calls."""

    def fake(url, **_):
        fake.calls.append(url)
        return fake.response

    fake.calls = []
    fake.response = FakeResponse([b"\x08onnx", b"bytes"])
    monkeypatch.setattr(requests, "get", fake)
    return fake


def test_finds_a_file_in_the_models_directory(tmp_path, get):
    (tmp_path / MODEL.file).write_bytes(b"here")
    assert models.Models(str(tmp_path)).path(MODEL) == str(tmp_path / MODEL.file)
    assert get.calls == []


def test_downloads_a_missing_file_and_says_so(tmp_path, get):
    told = []
    path = models.Models(str(tmp_path / "new"), notify=told.append).path(MODEL)
    assert path == str(tmp_path / "new" / MODEL.file)
    assert open(path, "rb").read() == BYTES
    assert told == [MODEL] and get.calls == [MODEL.url]


def test_without_downloading_names_the_url(tmp_path, get):
    with pytest.raises(SetupError, match=MODEL.url):
        models.Models(str(tmp_path), download=False).path(MODEL)
    assert get.calls == []


@pytest.mark.parametrize("response", [FakeResponse([], status=404),
                                      FakeResponse([b"\x08half", requests.ConnectionError("cut")]),
                                      FakeResponse([b"<!DOCTYPE html>"]),
                                      FakeResponse([b"\x08onnxbytez"])])
def test_a_failed_download_leaves_no_file(tmp_path, get, response):
    get.response = response
    with pytest.raises(SetupError, match=MODEL.url):
        models.Models(str(tmp_path)).path(MODEL)
    assert list(tmp_path.iterdir()) == []


def test_wake_word_takes_a_path_or_a_name(tmp_path, get):
    store = models.Models(str(tmp_path), download=False)
    own = tmp_path / "mine.onnx"
    own.write_bytes(b"")
    assert store.wake_word(str(own)) == str(own)
    with pytest.raises(SetupError, match="zelda_v5.onnx"):
        store.wake_word("zelda")
    with pytest.raises(SetupError, match="zelda_v4.onnx"):
        store.wake_word("zelda_v4")
    with pytest.raises(SetupError, match="nor a model of that name"):
        store.wake_word("nonesuch")
    with pytest.raises(SetupError, match="^no model file 'gone.onnx'$"):
        store.wake_word("gone.onnx")


def test_a_name_is_its_newest_version():
    assert models.wake_word_named("zelda").file == "zelda_v5.onnx"
    assert models.wake_word_named("zelda_v4").file == "zelda_v4.onnx"
    assert models.wake_word_named("hey_jarvis_v0.1") is models.wake_word_named("hey_jarvis")
    assert models.wake_word_named("zelda_v3") is None


def test_versions_are_listed_newest_first():
    for name, versions in models.WAKE_WORDS.items():
        numbers = [tuple(int(n) for n in m.versioned_name.removeprefix(name + "_v").split("."))
                   for m in versions]
        assert numbers == sorted(numbers, reverse=True), name


def test_every_model_has_a_url_ending_in_its_file_and_a_sha256():
    for model in models.ALL:
        assert model.url.startswith("https://") and model.url.endswith("/" + model.file)
        assert re.fullmatch("[0-9a-f]{64}", model.sha256)


def test_the_readme_lists_the_models_sha256s():
    """The README's list for checking files downloaded by hand is the models'."""
    readme = open(__file__.rsplit("/tests/", 1)[0] + "/README.md").read()
    listed = re.search(r"```\n((?:[0-9a-f]{64}  \S+\n)+)```", readme).group(1)
    assert listed == "".join(f"{m.sha256}  {m.file}\n" for m in models.ALL)


def test_a_missing_model_is_an_error_event(tmp_path):
    proc = subprocess.run([sys.executable, "-m", "earwig_pincer", "--no-download",
                           "--models-dir", str(tmp_path), "--model", "zelda"],
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 1
    event = json.loads(proc.stdout)
    assert event["event"] == "error" and models.wake_word_named("zelda").url in event["message"]
