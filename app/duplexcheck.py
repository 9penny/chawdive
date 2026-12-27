"""Windows acoustic replay with actual SAPI and ASR, no device access."""

import threading
import time
from unittest.mock import patch

import numpy as np
import voice
from duplex import BLOCK, RATE
from speaker import SapiPCM, Speaker
from vendor.openskydive import hold


def run():
    synth = SapiPCM()
    user = synth("先停一下。")
    follow = synth("保存按钮在哪里？")
    assert len(user) > RATE // 2 and np.max(np.abs(user)) > 0.02
    voice.engine()
    state = Loopback(user, follow)
    results = []
    cancel = threading.Event()
    errors = []
    speaker = Speaker(lambda: errors.append("TTS"))
    path = speaker.attach()
    state.cancel = cancel

    def begin():
        speaker.say(
            "今天我们一起学习如何整理电脑里的照片和视频，请先打开资源管理器，找到左边的图片文件夹，然后选择其中的一个文件。"
        )
        if not state.ready.wait(6):
            raise RuntimeError("SAPI playback did not start.")
        state.t0 = time.monotonic()
        state.go.set()

    def barge():
        state.interruptions.append(state.i)
        speaker.stop()

    def done(phrase):
        results.append(phrase)
        if len(results) == 2:
            cancel.set()

    with (
        patch("sounddevice.OutputStream", state.output),
        patch("sounddevice.InputStream", state.input),
    ):
        try:
            voice.listen(cancel, barge, done, begin, lambda _: None, acoustic=path)
        finally:
            speaker.detach(path)
            speaker.close()
    print("Recognized:", results, "voice onsets:", len(state.interruptions), flush=True)
    if state.failed:
        raise state.failed
    assert not errors and state.at and state.overlap > 0
    assert (
        len(state.interruptions) == 2
        and state.at
        <= state.interruptions[0]
        < state.follow_at
        <= state.interruptions[1]
    )
    assert len(results) == 2 and hold(results[0]) and "保存" in results[1]
    assert state.quiet_after_cut
    print(
        f"Duplex replay PASS: onset-to-cut {(state.interruptions[0] - state.at) * 1000 / RATE:.0f} ms, overlap {state.overlap * 1000 / RATE:.0f} ms",
        flush=True,
    )


class Loopback:
    """Fake the hardware only. Never open a real microphone or render device."""

    def __init__(self, user, follow):
        self.follow = follow
        self.follow_at = 0
        self.user = user
        self.i = self.at = self.overlap = 0
        self.interruptions = []
        self.ready = threading.Event()
        self.go = threading.Event()
        self.failed = None
        self.quiet_after_cut = False
        self.room = np.zeros(16 * RATE, dtype=np.float32)

    def output(self, **kwargs):
        assert kwargs["samplerate"] == RATE and kwargs["channels"] == 1
        self.callback = kwargs["callback"]
        return type(
            "Output",
            (),
            {
                "active": True,
                "latency": 0.0,
                "start": self.ready.set,
                "close": lambda self: None,
            },
        )()

    def input(self, **kwargs):
        self.receive = kwargs["callback"]
        return self

    def start(self):
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()

    def close(self):
        self.cancel.set()
        self.go.set()
        self.thread.join(1)

    def _pump(self):
        self.go.wait()
        try:
            while not self.cancel.is_set():
                block, overflow = self.read(BLOCK)
                self.receive(block, BLOCK, None, overflow)
        except Exception as error:  # noqa: BLE001 - report failures to the main test
            self.failed = error
            self.cancel.set()

    def read(self, n):
        assert n == BLOCK
        time.sleep(max(0, self.t0 + (self.i + n) / RATE - time.monotonic()))
        if self.i > 12 * RATE:
            self.cancel.set()
            return np.zeros((n, 1), np.float32), False
        data = np.zeros((n, 1), np.float32)
        self.callback(data, n, None, None)
        pcm = data[:, 0]
        # An 80 ms acoustic delay and a second path 23 ms later.
        for delay, gain in ((1280, 0.50), (1648, 0.15)):
            self.room[self.i + delay : self.i + delay + n] += pcm * gain
        if not self.at and self.i >= 2.5 * RATE and np.max(np.abs(pcm)) > 0.02:
            self.at = self.i
            self.room[self.at : self.at + len(self.user)] += self.user
            self.follow_at = self.at + len(self.user) + RATE
            self.room[self.follow_at : self.follow_at + len(self.follow)] += self.follow
        if self.at and np.any(pcm):
            self.overlap += n
        if self.interruptions:
            assert not np.any(pcm), "render queue was not cut"
            self.quiet_after_cut = True
        block = self.room[self.i : self.i + n, None]
        self.i += n
        return block, False
