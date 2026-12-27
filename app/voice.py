"""Local speech only. The app neither records files nor sends audio."""

import ctypes
import sys
import threading
from pathlib import Path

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


def recognize(samples):
    model = engine()
    s = model.create_stream()
    s.accept_waveform(16000, samples)
    model.decode_stream(s)
    return s.result.text.strip()


def listen(cancel, on_start, on_final, on_ready):
    engine()
    import sherpa_onnx as sh
    import sounddevice as sd

    cfg = sh.VadModelConfig()
    cfg.silero_vad.model = str(ROOT / "models/silero_vad.onnx")
    cfg.silero_vad.min_silence_duration = 0.46
    cfg.silero_vad.min_speech_duration = 0.12
    cfg.silero_vad.max_speech_duration = 10
    cfg.sample_rate = 16000
    vad = sh.VoiceActivityDetector(cfg, buffer_size_in_seconds=16)
    speaking = False
    if cancel.is_set():
        return
    with sd.InputStream(
        channels=1, samplerate=16000, dtype="float32", blocksize=512
    ) as audio:
        on_ready()
        while not cancel.is_set():
            samples, overflow = audio.read(512)
            if overflow:
                vad.reset()
                speaking = False
                continue
            vad.accept_waveform(samples[:, 0].copy())
            if vad.is_speech_detected() and not speaking:
                speaking = True
                on_start()
            while not vad.empty():
                result = recognize(vad.front.samples)
                vad.pop()
                speaking = False
                if result and not cancel.is_set():
                    on_final(result)
