"""Drive the full local VAD/ASR stream from fixtures without opening a mic."""

import os
import threading
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
import voice


def transcribe(paths):
    cancel = threading.Event()
    samples = []
    for path in paths:
        with wave.open(str(path)) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
                raise ValueError("Use mono 16 kHz 16-bit PCM audio.")
            samples.extend(
                [
                    np.zeros(12000, dtype="float32"),
                    np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(
                        "float32"
                    )
                    / 32768,
                ]
            )
    signal = np.concatenate(samples + [np.zeros(32000, dtype="float32")])
    captured = []
    starts = []

    class Audio:
        i = 0

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def read(self, n):
            if self.i + n > len(signal):
                cancel.set()
                return np.zeros((n, 1), dtype="float32"), False
            self.i += n
            return signal[self.i - n : self.i].reshape(-1, 1), False

    with patch("sounddevice.InputStream", return_value=Audio()):
        voice.listen(cancel, lambda: starts.append(1), captured.append, lambda: None)
    print("ASR/VAD segments:", len(starts), captured)
    assert len(starts) == len(captured)
    return captured


def run():
    root = Path(os.environ.get("CHAWDIVE_AUDIO_FIXTURES", "fixtures"))
    captured = transcribe(root / f"voice{n}.wav" for n in range(3))
    assert len(captured) == 3
    assert all(s in phrase for s, phrase in zip(["保存", "计算器", "停"], captured))


def choice_phrases():
    root = Path(os.environ.get("CHAWDIVE_AUDIO_FIXTURES", "fixtures"))
    phrases = transcribe(root / f"choice{n}.wav" for n in range(8))
    assert len(phrases) == 8
    return phrases
