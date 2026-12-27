"""Local speech only. The app neither records files nor sends audio."""

import ctypes
import sys
import threading
from collections import deque
from pathlib import Path

from duplex import BLOCK, RATE, Capture

ROOT = Path(__file__).resolve().parents[1]
_guard = threading.Lock()
_engine = None


def engine():
    global _engine
    with _guard:
        if _engine is None:
            ctypes.WinDLL(
                str(
                    Path(sys.prefix)
                    / "Lib/site-packages/sherpa_onnx/lib/onnxruntime.dll"
                )
            )
            import sherpa_onnx as sh

            path = ROOT / "models/sensevoice"
            _engine = sh.OfflineRecognizer.from_sense_voice(
                model=str(path / "model.int8.onnx"),
                tokens=str(path / "tokens.txt"),
                language="zh",
                use_itn=True,
                num_threads=3,
            )
        return _engine


_decode_lock = threading.Lock()


def recognize(samples):
    model = engine()
    s = model.create_stream()
    s.accept_waveform(16000, samples)
    with _decode_lock:
        model.decode_stream(s)
    return s.result.text.strip()


class Decoder:
    """Serialize prefix and final recognition without ever blocking the capture loop."""

    def __init__(self, decode, output):
        self.decode = decode
        self.output = output
        self.condition = threading.Condition()
        self.pending = None
        self.serial = 0
        self.closed = False
        self.error = None
        self.thread = threading.Thread(target=self._run, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        with self.condition:
            self.closed = True
            self.pending = None
            self.condition.notify()

    def start(self):
        with self.condition:
            self.serial += 1
            self.pending = None

    def put(self, audio, final=False):
        with self.condition:
            if final:
                self.serial += 1
            self.pending = self.serial, audio, final
            self.condition.notify()

    def _run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.closed or self.pending is not None)
                if self.closed:
                    return
                serial, audio, final = self.pending
                self.pending = None
            try:
                result = self.decode(audio)
            except Exception as exc:  # noqa: BLE001 - propagate errors to the capture loop
                self.error = exc
                return
            with self.condition:
                if not self.closed and self.serial == serial:
                    self.output(final, result)


def listen(
    cancel,
    on_start,
    on_final,
    on_ready,
    on_partial=None,
    *,
    acoustic=None,
    channel=0,
    on_level=None,
):
    engine()
    import numpy as np
    import sherpa_onnx as sh
    import sounddevice as sd

    cfg = sh.VadModelConfig()
    cfg.silero_vad.model = str(ROOT / "models/silero_vad.onnx")
    cfg.silero_vad.min_silence_duration = 0.46
    cfg.silero_vad.min_speech_duration = 0.12
    cfg.silero_vad.max_speech_duration = 10
    cfg.sample_rate = 16000
    vad = sh.VoiceActivityDetector(cfg, buffer_size_in_seconds=16)

    def output(final, s):
        if cancel.is_set():
            return
        if final:
            on_final(s)
        elif s and on_partial:
            on_partial(s)

    if cancel.is_set():
        return
    # 32 ms blocks. Only a final segment can become a task. Partial strings are captions.
    history = deque(maxlen=10)
    segment = []
    meter = 0
    with (
        Decoder(recognize, output) as decoder,
        (
            Capture(acoustic, cancel, channel)
            if acoustic is not None
            else sd.InputStream(
                channels=1, samplerate=RATE, dtype="float32", blocksize=BLOCK
            )
        ) as audio,
    ):
        on_ready()
        while not cancel.is_set():
            if acoustic is None:  # legacy synchronous, unpaced WAV fixtures
                samples, overflow = audio.read(BLOCK)
                chunks = [samples[:, 0].copy()]
            else:
                chunks, overflow = audio.read()
            if cancel.is_set():
                break
            if decoder.error:
                raise decoder.error
            if overflow:
                decoder.start()
                vad.reset()
                history.clear()
                on_final("")
                segment = []
                continue
            # LocalDive can temporarily buffer blocks while learning the echo delay.
            # Feed every returned block in order, including for partial transcripts.
            for chunk in chunks:
                if on_level:
                    meter = (meter + 1) % 4
                    if not meter:
                        on_level(float(np.sqrt(np.mean(chunk**2))))
                if cancel.is_set():
                    return
                history.append(chunk)
                vad.accept_waveform(chunk)
                if vad.is_speech_detected() and not segment:
                    decoder.start()
                    on_start()
                    segment = list(history)
                    next_partial = len(segment) + 7
                elif segment:
                    segment.append(chunk)
                if (
                    on_partial
                    and segment
                    and len(segment) >= next_partial
                    and vad.empty()
                ):
                    decoder.put(np.concatenate(segment))
                    next_partial += 13
                while not vad.empty():
                    # Copy before pop: sherpa owns the segment buffer.
                    final = np.asarray(vad.front.samples, dtype="float32").copy()
                    vad.pop()
                    if not segment:
                        decoder.start()
                        on_start()
                    segment = []
                    history.clear()
                    if on_partial is None:  # unpaced offline file replay
                        output(True, recognize(final))
                    else:
                        decoder.put(final, True)
