# SPDX-License-Identifier: Apache-2.0
# Adapted from https://github.com/EschatiaLabs/localdive/blob/f885202d41086291237247573fabf5897fb53dd9/src/localdive/voice/audio.py
# Changes by ChawDive contributors: extract Microphone and AudioPlayer, default devices, fixed low-latency blocks, channel selection and overflow callback.
# See LICENSE and NOTICE at the repository root.

from __future__ import annotations

import threading
import time
from collections import deque
from collections.abc import Callable

import numpy as np

SAMPLE_RATE = 16000
BLOCK = 512
_IDLE_SECONDS = 30
_DEAD_SECONDS = 3
_POLL = 0.2
_devices = threading.RLock()


class AudioError(RuntimeError):
    pass


class Microphone:
    """Hands mono float32 blocks at 16 kHz to ``on_block`` while it is open.

    ``on_block`` runs on the audio thread and must return at once.
    """

    def __init__(
        self,
        on_block: Callable[[np.ndarray, bool], None],
        device: int | str | None = None,
        *,
        rate: int = SAMPLE_RATE,
        channels: int = 1,
        index: int = 0,
    ) -> None:
        self.on_block = on_block
        self.device = device
        self.rate = rate
        self.channels = channels
        self.index = index
        self._stream: object | None = None

    def open(self) -> None:
        with _devices:
            if self._stream is not None:
                return
            try:
                import sounddevice

                self._stream = sounddevice.InputStream(
                    samplerate=self.rate,
                    channels=self.channels,
                    dtype="float32",
                    blocksize=BLOCK,
                    latency="low",
                    device=self.device,
                    callback=self._on_data,
                )
                self._stream.start()
            except Exception as exc:
                self.close()
                raise AudioError(str(exc)) from exc

    def close(self) -> None:
        with _devices:
            stream, self._stream = self._stream, None
            if stream is not None:
                stream.close()

    def _on_data(
        self, indata: np.ndarray, frames: int, time_info: object, status: object
    ) -> None:
        self.on_block(np.array(indata[:, self.index], dtype=np.float32), bool(status))


class AudioPlayer:
    """Plays chunks in order and without gaps on an output device.

    ``stop()`` is heard within one audio block. ``on_play`` gets every block that the device
    takes and its sample rate, also the silent ones. It runs on the audio thread.
    """

    def __init__(
        self,
        device: int | str | None = None,
        on_play: Callable[[np.ndarray, int], None] = lambda block, rate: None,
        *,
        channels: int = 1,
    ) -> None:
        self.device = device
        self.channels = channels
        self._on_play = on_play
        self._chunks: deque[np.ndarray] = deque()
        self._lock = threading.Lock()
        self._ended = False
        self._played = threading.Event()
        self._stopped = threading.Event()
        self._stream: object | None = None
        self._rate = 0
        self._idle = 0
        self._beat = 0.0

    def begin(self) -> None:
        """Prepare a new utterance."""
        with self._lock:
            self._chunks.clear()
            self._ended = False
        self._played.clear()
        self._stopped.clear()

    def enqueue(self, samples: np.ndarray, sample_rate: int) -> None:
        if self._stopped.is_set():
            return
        with self._lock:
            self._chunks.append(np.asarray(samples, dtype=np.float32).reshape(-1))
        self._open(int(sample_rate))

    def end(self) -> None:
        """No more chunks follow, so drain() returns once everything has played."""
        with self._lock:
            self._ended = True
            if not self._chunks:
                self._played.set()

    def stop(self) -> None:
        """Interrupt playback. Safe from any thread."""
        self._stopped.set()
        with self._lock:
            self._chunks.clear()
        self._played.set()

    def drain(self) -> None:
        """Block until the user has heard everything or stop() was called."""
        while not self._played.wait(_POLL):
            if self._stalled(_DEAD_SECONDS):
                self.close()
                raise AudioError("the speaker does not take any sound")
        # The device still holds what was handed over last.
        self._stopped.wait(getattr(self._stream, "latency", 0.0))

    def _stalled(self, timeout: float) -> bool:
        return bool(self._chunks) and time.monotonic() - self._beat > timeout

    def close(self) -> None:
        self.stop()
        self._close_stream()

    def _close_stream(self) -> None:
        with _devices:
            stream, self._stream = self._stream, None
            if stream is not None:
                stream.close()

    def _open(self, sample_rate: int) -> None:
        with _devices:
            if (
                self._stream is not None
                and self._stream.active
                and sample_rate == self._rate
            ):
                return
            self._close_stream()
            self._rate, self._idle, self._beat = sample_rate, 0, time.monotonic()
            try:
                import sounddevice

                self._stream = sounddevice.OutputStream(
                    samplerate=sample_rate,
                    channels=self.channels,
                    dtype="float32",
                    blocksize=512,
                    latency="low",
                    device=self.device,
                    callback=self._fill,
                )
                self._stream.start()
            except Exception as exc:
                self.close()
                raise AudioError(str(exc)) from exc

    def _fill(
        self, outdata: np.ndarray, frames: int, time_info: object, status: object
    ) -> None:
        self._beat = time.monotonic()
        outdata.fill(0)
        filled = 0
        with self._lock:
            while filled < frames and self._chunks:
                chunk = self._chunks[0]
                part = chunk[: frames - filled]
                outdata[filled : filled + part.size, 0] = part
                filled += part.size
                if part.size == chunk.size:
                    self._chunks.popleft()
                else:
                    self._chunks[0] = chunk[part.size :]
            if self._ended and not self._chunks:
                self._played.set()
        self._on_play(outdata[:, 0].copy(), self._rate)
        self._idle = 0 if filled else self._idle + frames
        if self._idle > _IDLE_SECONDS * self._rate:
            import sounddevice

            raise sounddevice.CallbackStop
