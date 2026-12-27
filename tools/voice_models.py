"""Optional local ASR assets published by k2-fsa/sherpa-onnx."""

import hashlib
import shutil
import tarfile
import tempfile
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / "models"
URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"
VOICE = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
ASSETS = {
    "silero_vad.onnx": "9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6",
    VOICE
    + ".tar.bz2": "7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e",
}


def install():
    ROOT.mkdir(exist_ok=True)
    dest = ROOT / "sensevoice"
    dest.mkdir(exist_ok=True)
    if all(
        p.is_file()
        for p in (
            ROOT / "silero_vad.onnx",
            dest / "model.int8.onnx",
            dest / "tokens.txt",
        )
    ):
        print("Voice models already present.")
        return
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        path = Path(tmp)
        for name, digest in ASSETS.items():
            print("Downloading", name, flush=True)
            with (
                urlopen(URL + name, timeout=120) as response,
                (path / name).open("wb") as f,
            ):
                shutil.copyfileobj(response, f)
            with (path / name).open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError(f"Checksum mismatch for {name}")
        files = ["model.int8.onnx", "tokens.txt"]
        with tarfile.open(path / (VOICE + ".tar.bz2")) as tar:
            for name in files:
                member = tar.getmember(VOICE + "/" + name)
                if not member.isfile():
                    raise ValueError(name)
                with tar.extractfile(member) as src, (path / name).open("wb") as out:
                    shutil.copyfileobj(src, out)
        for name in files:
            (path / name).replace(dest / name)
        (path / "silero_vad.onnx").replace(ROOT / "silero_vad.onnx")


if __name__ == "__main__":
    install()
