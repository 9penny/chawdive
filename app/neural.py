"""Optional WSL Kokoro process. No sockets, no audio files, no microphone input."""

import base64
import json
import queue
import subprocess
import threading
from pathlib import Path, PurePosixPath

import numpy as np


def configured_command():
    path = Path(__file__).resolve().parents[1] / "wsl.json"
    if not path.exists():
        return None
    cfg = json.loads(path.read_text(encoding="utf8"))
    if not cfg.get("kokoro"):
        return None
    script = PurePosixPath(cfg["source"]).parent / "tools/kokoro_worker.py"
    return [
        "wsl.exe",
        "-d",
        cfg["distro"],
        "-u",
        cfg["user"],
        "--exec",
        "python3",
        str(script),
    ]


class NeuralVoice:
    """Use SAPI while the model warms up or if the local GPU stalls."""

    def __init__(self, command):
        self.ready = threading.Event()
        self.closed = threading.Event()
        self.responses = queue.Queue()
        self.child = None
        threading.Thread(target=self._read, args=(command,), daemon=True).start()

    def _read(self, command):
        try:
            with subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            ) as child:
                self.child = child
                try:
                    # wsl.exe may wait for input before starting the Linux process.
                    child.stdin.write(b"\n")
                    child.stdin.flush()
                    if (
                        self.closed.is_set()
                        or child.stdout.readline().strip() != b"ready"
                    ):
                        return
                    self.ready.set()
                    for line in child.stdout:
                        self.responses.put(line.strip())
                finally:
                    if child.poll() is None:
                        child.kill()
        except (OSError, ValueError):
            pass
        finally:
            self.closed.set()
            self.responses.put(None)

    def render(self, text, timeout=1.2):
        if not self.ready.is_set() or self.closed.is_set():
            return None
        try:
            self.child.stdin.write(json.dumps(text).encode() + b"\n")
            self.child.stdin.flush()
            line = self.responses.get(timeout=timeout)
            if line:
                data = base64.b64decode(line, validate=True)
                return np.frombuffer(data, dtype="<i2").astype("float32") / 32768
        except (OSError, ValueError, queue.Empty):
            self.close()
        return None

    def close(self):
        self.closed.set()
        if self.child and self.child.poll() is None:
            self.child.kill()
