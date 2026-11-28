# Pincer

Records the microphone all the time, listens for a wake word with
[openWakeWord](https://github.com/dscripka/openWakeWord), and hands the audio over to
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
uv run earwig-pincer --download-models          # hey_jarvis, and the feature models
uv run earwig-pincer --download-models alexa    # others: hey_mycroft, hey_rhasspy, …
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

A model of your own goes in with `--model path/to/zelda.onnx`.

## Options

| Option | Default | |
|--------|---------|-|
| `--model NAME_OR_PATH` | `hey_jarvis` | A pre-trained model's name or an `.onnx` file; repeatable |
| `--threshold SCORE` | 0.5 | Score from 0 to 1 that counts as the wake word |
| `--refractory SECONDS` | 1.0 | After a wake word, none is reported for this long |
| `--debug [SCORE]` | | Report the peak score of each wake word as a `peak` event, to choose `--threshold`; with SCORE, also of each rise to SCORE or above that didn't reach the threshold |
| `--buffer SECONDS` | 3.0 | Audio kept: how far back a recording can start |
| `--device NAME` | `default` | Input device, as in the system's sound settings, as `earwig-input-device`; a unique part of the name will do |
| `--input WAV` | | Read a 16 kHz, 16-bit mono WAV file instead of the microphone, for testing |
| `--realtime` | | With `--input`, read it at the pace it would be recorded |
| `--list-devices` | | List the input devices and exit |
| `--download-models [NAME…]` | | Download models and exit |

## Protocol

Audio is 16 kHz, signed 16-bit, mono, little-endian, as Earwig records it. A **position** is a
count of bytes of audio since Pincer started. A recording started at position FROM holds
the audio from FROM on: position P is at byte P − FROM of its file.

Events, on stdout, one JSON object a line:

| Event | Fields | When |
|-------|--------|------|
| `ready` | `device`, `models`, `rate`, `buffer` (bytes kept) | The model is loaded and the input opened |
| `flowing` | `position` | The first audio has come in (Earwig shows REC from here) |
| `wake` | `model`, `score`, `position` | A wake word was heard, ending about at `position` |
| `peak` | `model`, `score`, `position`, `from`, `to`, `wake` | With `--debug`: a score has fallen below the threshold, or below SCORE, again. `score` is its highest, at `position`; it was up from `from` to `to`; `wake` says whether it was reported as a wake word |
| `started` | `path`, `from`, `position` | Recording to `path` from position `from`, written up to `position` already |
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
reported while the score stays above the threshold.

Recording writes each 80 ms block as it comes in, before the wake word is listened for. Wake
words are reported while recording too, so one said during dictation can cut it there.

Everything else the program or its libraries print goes to stderr.

## Development

```sh
uv run pytest
```

`tests/test_cli.py` runs the program on speech made by macOS's `say` and needs `say`, `sox` and
the `hey_jarvis` model; it's skipped without them.
