# Pincer

Records the microphone all the time, listens for a wake word with
[openWakeWord](https://github.com/dscripka/openWakeWord), tells where speech starts and ends
with [Silero VAD](https://github.com/snakers4/silero-vad), and hands the audio over to
[Earwig](https://github.com/thndrbrrr/earwig) from any point in the last few seconds. Earwig
runs it as a subprocess and talks to it in JSON lines.

Earwig uses it (earwig-pincer.el) for commands after the wake word, with `earwig-listen-mode`,
and as a recorder in place of sox, with `earwig-recorder` set to `pincer`.

## Why not sox or FFmpeg

sox and FFmpeg record from the moment they're started, and take a moment to open the
microphone first. Pincer keeps the microphone open and the last few seconds of audio, so:

- **A recording can start in the past.** The wake word is detected only once it's been said,
  and a recorder started then would miss the words right after it. Pincer starts the recording
  from just before the wake word, so nothing is lost and no pause is needed after it.
- **Starting a recording costs nothing.** It's opening a file; the audio is already there, so
  the first syllable isn't clipped as when a recorder opens the device.
- **Wake word and recording are the same audio.** Both count positions on one stream, so a
  wake word's position is an exact byte offset in the recording, and a wake word said during
  dictation can cut it there. A wake-word listener beside sox would have two streams, with no
  common clock.
- **It's controlled while running.** Recordings are started and stopped by commands on stdin,
  without starting a process each time, and events say where each one starts and how many
  bytes it holds.

## Installing

With [uv](https://docs.astral.sh/uv/), in this directory:

```sh
uv sync
```

The models it needs are downloaded the first time it runs, to `~/.local/share/earwig-pincer/models`
(see [Models](#models)). To download them ahead of time, as for a machine that will be offline:

```sh
uv run earwig-pincer --download-models          # hey_jarvis, the feature models, Silero VAD
uv run earwig-pincer --download-models zelda    # others: alexa, hey_mycroft, hey_rhasspy, …
```

On Intel Macs, onnxruntime is held below 1.24, the last version built for them.

## Trying it

```sh
uv run earwig-pincer --list-devices
uv run earwig-pincer                            # say "hey Jarvis"
```

Each line it prints is an event; type a command as a line to give it one, e.g.

```json
{"command": "start", "path": "/tmp/test.raw", "from": 96000}
{"command": "stop"}
```

and play the recording with `play -t raw -r 16000 -b 16 -e signed -c 1 /tmp/test.raw`.

`--model zelda` runs the newest version of `zelda` that Pincer knows; `--model zelda_v4` runs
that version. A model of your own goes in with `--model path/to/mine.onnx`.

## Models

Pincer runs [openWakeWord](https://github.com/dscripka/openWakeWord) ONNX models. A wake-word
model needs openWakeWord's two feature models, which turn audio into what it scores; speech is
followed with Silero VAD. Each model's file is looked for in the models directory, then where
openWakeWord downloads its own (`openwakeword/resources/models` in the virtual environment).
One that's missing is downloaded to the models directory, and a `downloading` event says which,
from where, and its license. A download is kept only if its SHA-256 is the one Pincer has for
it, so a model is the same file wherever it's downloaded. With `--no-download`, a missing model is an error instead, naming
the URL to download it from.

The models directory is `$XDG_DATA_HOME/earwig-pincer/models`, `$XDG_DATA_HOME` being
`~/.local/share` if it isn't set, or the directory given with `--models-dir`.

| Name | File | License |
|------|------|---------|
| `zelda`, `zelda_v5` | [zelda_v5.onnx](https://github.com/thndrbrrr/oww-models/raw/main/models/zelda_v5.onnx) | CC BY-NC-SA 4.0 |
| `zelda_v4` | [zelda_v4.onnx](https://github.com/thndrbrrr/oww-models/raw/main/models/zelda_v4.onnx) | CC BY-NC-SA 4.0 |
| `hey_jarvis`, `hey_jarvis_v0.1` | [hey_jarvis_v0.1.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/hey_jarvis_v0.1.onnx) | CC BY-NC-SA 4.0 |
| `alexa`, `alexa_v0.1` | [alexa_v0.1.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/alexa_v0.1.onnx) | CC BY-NC-SA 4.0 |
| `hey_mycroft`, `hey_mycroft_v0.1` | [hey_mycroft_v0.1.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/hey_mycroft_v0.1.onnx) | CC BY-NC-SA 4.0 |
| `hey_rhasspy`, `hey_rhasspy_v0.1` | [hey_rhasspy_v0.1.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/hey_rhasspy_v0.1.onnx) | CC BY-NC-SA 4.0 |
| `timer`, `timer_v0.1` | [timer_v0.1.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/timer_v0.1.onnx) | CC BY-NC-SA 4.0 |
| `weather`, `weather_v0.1` | [weather_v0.1.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/weather_v0.1.onnx) | CC BY-NC-SA 4.0 |
| Feature model | [melspectrogram.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/melspectrogram.onnx) | not stated |
| Feature model | [embedding_model.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/embedding_model.onnx) | not stated |
| Silero VAD v4 | [silero_vad.onnx](https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/silero_vad.onnx) | MIT |

A wake word's name is its newest version's; a version's name is its file's, without `.onnx`.
A version is always the same file, but a name can come to mean a newer version with a newer
Pincer, which may score differently: name a version to keep to it, as when you've chosen
`--threshold` for it. The model's name in events is its version's, as `zelda_v5`.

`zelda` is kept in [thndrbrrr/oww-models](https://github.com/thndrbrrr/oww-models); the others
are openWakeWord's, from its v0.5.1 release.

### Offline, or with models of your own

Download the files above into the models directory, keeping their names, and run Pincer with
`--no-download`. Or put them in a directory of your choosing and give it with `--models-dir`:

```sh
mkdir -p ~/.local/share/earwig-pincer/models
cd ~/.local/share/earwig-pincer/models
for f in melspectrogram embedding_model silero_vad hey_jarvis_v0.1; do
  curl -fLO https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/$f.onnx
done
curl -fLO https://github.com/thndrbrrr/oww-models/raw/main/models/zelda_v5.onnx
```

and check them against their SHA-256s, saved as `SHA256SUMS`, with
`shasum -a 256 -c --ignore-missing SHA256SUMS` (`sha256sum` on Linux):

```
1732c3df310d74f2be56c8c4026fc5befe064844af03e805bbd7ffea92627763  zelda_v5.onnx
f5ba99a437db9e6809fafaa3dade7c82239c49231d156e9dd6ec371e99157a18  zelda_v4.onnx
6ff566a01d12670e8d9e3c59da32651db1575d17272a601b7f8a39283dfbae3e  alexa_v0.1.onnx
94a13cfe60075b132f6a472e7e462e8123ee70861bc3fb58434a73712ee0d2cb  hey_jarvis_v0.1.onnx
c2a311e8fa1338de89c31b3b46dc4dffd4af2f9a8d6ddead48893c2d301b1f18  hey_mycroft_v0.1.onnx
5a9b3ed3be2910e35780e097905aa9f35a9c10038df47914cf2b3ec4d670f6ea  hey_rhasspy_v0.1.onnx
371e44535470a29248b3b8f1bbbbaf2525c86417fd8f75c67fcf02ae0b9626df  timer_v0.1.onnx
8441da8e746899e8d969528d5bad5651cdd563079c05962788f77753041f60e7  weather_v0.1.onnx
ba2b0e0f8b7b875369a2c89cb13360ff53bac436f2895cced9f479fa65eb176f  melspectrogram.onnx
70d164290c1d095d1d4ee149bc5e00543250a7316b59f31d056cff7bd3075c1f  embedding_model.onnx
a35ebf52fd3ce5f1469b2a36158dba761bc47b973ea3382b3186ca15b1f5af28  silero_vad.onnx
```

A wake-word model of your own needn't be in the models directory: give its path with `--model`.
It still needs the feature models, and Silero VAD unless `--no-vad`.

### Licenses

The models aren't part of Pincer, and Pincer's GPL doesn't cover them. openWakeWord's wake-word
models are licensed CC BY-NC-SA 4.0, for non-commercial use only, as some of the data they were
trained on is; `zelda`, trained the same way, is too. openWakeWord doesn't state a license for
its feature models; the embedding model is its port of Google's
[speech_embedding](https://www.kaggle.com/models/google/speech-embedding), released under
Apache-2.0. Silero VAD is MIT-licensed.

## Options

| Option | Default | |
|--------|---------|-|
| `--model NAME_OR_PATH` | `hey_jarvis` | A model's name or a version's, as in [Models](#models), or an `.onnx` file; repeatable |
| `--threshold SCORE` | 0.5 | Score from 0 to 1 that counts as the wake word |
| `--refractory SECONDS` | 1.0 | After a wake word, none is reported for this long |
| `--debug [SCORE]` | | Report the peak score of each wake word as a `peak` event, to choose `--threshold`; with SCORE, also of each rise to SCORE or above that didn't reach the threshold. With the VAD, also its scores, as `vad` events |
| `--scores` | | Report every 80 ms block's wake-word scores as `scores` events, to see how a score rises and falls about the wake word. Implies `--debug`, and the detector is never reset, so the scores are the model's on the audio as it is |
| `--no-vad` | | Don't follow speech: no speech events, and `vad` is `null` in `ready` |
| `--vad-threshold SCORE` | 0.5 | VAD score from 0 to 1 at which speech starts |
| `--vad-end-threshold SCORE` | 0.15 less | VAD score below which speech can end; at most `--vad-threshold` |
| `--vad-onset SECONDS` | 0.12 | Speech lasts this long before it counts, which leaves out clicks and knocks |
| `--vad-hangover SECONDS` | 0.3 | Speech ends once this long has passed without it |
| `--wake-vad SCORE` | | Report a wake word only if the VAD scored SCORE or more in the second before it |
| `--buffer SECONDS` | 3.0 | Audio kept: how far back a recording can start |
| `--device NAME` | `default` | Input device, as in the system's sound settings, as `earwig-input-device`; a unique part of the name will do |
| `--input WAV` | | Read a 16 kHz, 16-bit mono WAV file instead of the microphone, for testing |
| `--realtime` | | With `--input`, read it at the pace it would be recorded |
| `--list-devices` | | List the input devices and exit |
| `--models-dir DIR` | see [Models](#models) | Where model files are kept, and downloaded to |
| `--no-download` | | Don't download a missing model; fail instead |
| `--download-models [NAME…]` | `hey_jarvis` | Download the named models, the feature models and Silero VAD (not with `--no-vad`) unless there already, print their files, and exit |

## Protocol

Audio is 16 kHz, signed 16-bit, mono, little-endian, as Earwig records it. A **position** is a
count of bytes of audio since Pincer started. A recording started at position FROM holds
the audio from FROM on: position P is at byte P − FROM of its file.

Events, on stdout, one JSON object a line:

| Event | Fields | When |
|-------|--------|------|
| `downloading` | `model`, `url`, `license` | Before `ready`: the model file `model` is missing and is being downloaded from `url`. `license` is its license, or `null` if its source doesn't state one |
| `ready` | `device`, `models`, `rate`, `buffer` (bytes kept), `vad` | The model is loaded and the input opened. `vad` is `null` with `--no-vad`, else the VAD's `model`, `threshold`, `end_threshold`, `onset` and `hangover` (bytes), and `frame` (bytes scored at a time) |
| `flowing` | `position` | The first audio has come in (Earwig shows REC from here) |
| `wake` | `model`, `score`, `position`, and with the VAD `speech`, `vad` | A wake word was heard, ending about at `position`. `speech` is where the speech it's in started, or `null`; `vad` is the VAD's highest score in the second before |
| `peak` | `model`, `score`, `position`, `from`, `to`, `wake`, and with the VAD `vad` | With `--debug`: a score has fallen below the threshold, or below SCORE, again. `score` is its highest, at `position`; it was up from `from` to `to`; `wake` says whether it was reported as a wake word; `vad` is as in `wake`, at `position` |
| `speech-start` | `from`, `position`, `score` | Speech started at `from`; it has lasted the onset, up to `position` now. `score` is the VAD's mean over the onset |
| `speech-end` | `from`, `to`, `position`, `peak`, `mean` | The speech from `from` ended at `to`, and the hangover has passed, up to `position` now. `peak` and `mean` are the VAD's scores from `from` to `to` |
| `scores` | `position`, `scores` | With `--scores`: each model's score, to 4 significant figures, for the block of audio up to `position` |
| `vad` | `position`, `scores` | With `--debug` and the VAD: the scores of the frames up to `position`, one per `frame` bytes |
| `started` | `path`, `from`, `position`, and with the VAD `speech` | Recording to `path` from position `from`, written up to `position` already. `speech` is a list of `[from, to]`, the speech since the recording's `from`, `to` `null` for speech going on |
| `stopped` | `path`, `from`, `bytes` | Recording stopped; `bytes` written in all |
| `end` | `position` | The `--input` file is all read; Pincer exits |
| `error` | `message` | A command failed; at startup, Pincer then exits with status 1 |

Commands, on stdin, one JSON object a line:

| Command | Fields | |
|---------|--------|-|
| `start` | `path`, optionally `from` or `back`, and `format` | Record to `path` (overwritten) from position `from`, or from `back` bytes before now, or from now. Either may be as far back as the audio kept; further back is taken as the oldest kept. `format` is `raw` (the default) or `wav`: a WAV file's header has the largest length until recording stops, as sox's. A recording going on is stopped first |
| `stop` | | Stop recording; listening goes on |
| `quit` | | Exit; so does closing stdin, SIGINT or SIGTERM |

With `--debug`, a wake word's score is followed until it falls again, so its peak can be
reported: the detector is reset then rather than at the wake word, and no second wake word is
reported while the score stays above the threshold. With `--scores` it isn't reset at all.

To see where in its score curve a wake word ends, replay a recording with labels of where it
ends, as the `position` of a block is its end in bytes, 32000 a second:

```sh
uv run earwig-pincer --model zelda --threshold 0.025 --scores --input takes.wav > takes.jsonl
```

Recording writes each 80 ms block as it comes in, before the VAD scores it and the wake word is
listened for. Wake words are reported while recording too, so one said during dictation can cut
it there.

### Speech

The VAD, Silero VAD v4 as openWakeWord ships it, scores each 40 ms frame from 0 to 1. Speech
starts at a frame of `--vad-threshold` or more, once the frames after it have stayed at
`--vad-end-threshold` or more for `--vad-onset`. It ends at its last frame at the end threshold
or more, once `--vad-hangover` has passed without another; a shorter pause is within the speech.
A score between the two thresholds keeps speech going but doesn't start it.

Speech is followed all the time, recording or not, and the events go out as it starts and ends:
`speech-start` an onset after its `from`, `speech-end` a hangover after its `to`. A pause that
matters, as the end of a command, is counted from `to`, so the hangover doesn't make it later; it
should be shorter than the shortest such pause. Speech going on as Pincer stops is ended first.

A recording started in the past says in `started` where the speech in it is, as its events may
have gone out before the recording was asked for; a wake word, which speech it's in. An Earwig
that doesn't know these fields and events ignores them. `ready`'s `vad` is `null` with
`--no-vad`, and missing from a Pincer older than the VAD: either way no speech events come.

Scoring takes about 0.4 ms a frame on an i7-8700B, 1% of one core.

Everything else the program or its libraries print goes to stderr.

## Development

```sh
uv run pytest
```

`tests/test_cli.py` runs the program on speech made by macOS's `say` and needs `say`, `sox`, the
`hey_jarvis` model, the feature models and Silero VAD, already downloaded; it's skipped without
them. `tests/test_vad.py` needs Silero VAD. The tests don't download anything.
