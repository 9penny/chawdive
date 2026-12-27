# SPDX-License-Identifier: Apache-2.0
# build_tts adapted from LocalDive src/localdive/voice/tts.py
# https://github.com/EschatiaLabs/localdive/tree/f885202d41086291237247573fabf5897fb53dd9
# ChawDive contributors: standalone bilingual Kokoro worker, CUDA and in-memory PCM.
"""Optional WSL synthesizer. Reads local text over stdin, writes only framed PCM."""

import base64
import json
import os
import sys
from pathlib import Path


def build_tts(model_dir, provider):
    import sherpa_onnx

    model_config = sherpa_onnx.OfflineTtsModelConfig(
        kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=str(model_dir / "model.onnx"),
            voices=str(model_dir / "voices.bin"),
            tokens=str(model_dir / "tokens.txt"),
            lexicon=",".join(
                str(model_dir / name)
                for name in ("lexicon-zh.txt", "lexicon-us-en.txt")
            ),
        ),
        num_threads=2,
        provider=provider,
        debug=False,
    )
    config = sherpa_onnx.OfflineTtsConfig(
        model=model_config,
        rule_fsts=",".join(
            str(model_dir / f"{name}-zh.fst") for name in ("phone", "date", "number")
        ),
    )
    if not config.validate():
        raise ValueError("Check the Kokoro model directory")
    return sherpa_onnx.OfflineTts(config)


def main():
    cfg = json.loads((Path.home() / ".config/chawdive/speech.json").read_text())
    if "--run" not in sys.argv:
        # Isolate optional CUDA packages from the product and other WSL applications.
        python = str(Path(cfg["python"]).expanduser())
        libs = [str(Path(d).expanduser()) for d in cfg.get("libraries", [])]
        if libs:
            os.environ["LD_LIBRARY_PATH"] = os.pathsep.join(libs)
        os.execv(python, [python, "-I", "-u", __file__, "--run"])
    import numpy as np
    from scipy.signal import resample_poly

    provider = cfg.get("provider", "cuda")
    engine = build_tts(Path(cfg["model_dir"]).expanduser(), provider)

    def render(text):
        audio = engine.generate(
            text, sid=int(cfg.get("voice", 47)), speed=float(cfg.get("speed", 1.0))
        )
        if audio.sample_rate != 24000:
            raise ValueError("Expected 24 kHz Kokoro audio")
        pcm = resample_poly(np.asarray(audio.samples, dtype=np.float32), 2, 3)
        return (np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes()

    render("你好。")
    if (
        provider == "cuda"
        and "libonnxruntime_providers_cuda" not in Path("/proc/self/maps").read_text()
    ):
        raise RuntimeError("No CUDA provider loaded")
    print("ready", flush=True)
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        text = json.loads(line)
        if not isinstance(text, str) or not 0 < len(text) <= 320:
            raise ValueError("Expected a short text")
        print(base64.b64encode(render(text)).decode("ascii"), flush=True)


if __name__ == "__main__":
    main()
