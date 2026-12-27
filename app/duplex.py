"""One acoustic path per active microphone. PortAudio feeds the reference."""

import queue
import time

import numpy as np
from vendor.local_echo import EchoFilter
from vendor.local_player import Microphone

RATE = 16000
BLOCK = 512


class AcousticPath:
    """The mic owns clean/reset. Only the render callback calls played."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.filter = EchoFilter()

    def played(self, samples: np.ndarray, rate: int):
        self.filter.played(samples, rate)

    def pair(self, heard):
        if heard.shape != (BLOCK,):
            raise ValueError("Expected one mono microphone block")
        echo = self.filter
        return echo, heard, echo.reference(BLOCK)

    def clean(self, heard: np.ndarray):
        echo, data, reference = self.pair(heard)
        return echo.clean(data, reference)


class Capture:
    """Pair the reference on arrival; run DSP on the consumer, never on PortAudio."""

    def __init__(self, path, cancel, channel=0):
        self.path = path
        self.cancel = cancel
        self.blocks = queue.Queue(maxsize=12)
        self.mic = Microphone(
            self.push, channels=2 if channel else 1, index=max(channel - 1, 0)
        )

    def push(self, block, overflow):
        if self.cancel.is_set():
            return
        if overflow or self.blocks.full():
            # Don't replay old commands after an overrun. Reset timing and VAD.
            while True:
                try:
                    self.blocks.get_nowait()
                except queue.Empty:
                    break
            self.path.reset()
            self.blocks.put_nowait(None)
        self.blocks.put_nowait(self.path.pair(block))

    def __enter__(self):
        self.mic.open()
        return self

    def __exit__(self, *args):
        self.mic.close()

    def read(self):
        deadline = time.monotonic() + 3
        while not self.cancel.is_set():
            try:
                pair = self.blocks.get(timeout=0.05)
            except queue.Empty:
                if time.monotonic() >= deadline:
                    raise TimeoutError("No audio from microphone")
                continue
            if pair is None:
                return [], True
            echo, block, ref = pair
            return echo.clean(block, ref), False
        return [], False
