"""Duplex regression tests. These never open a device."""

import threading
import unittest
from unittest.mock import Mock

import numpy as np
from duplex import AcousticPath
from speaker import Speaker
from vendor.openskydive import echoes, hold


class DuplexTest(unittest.TestCase):
    def test_software_paths(self):
        a = AcousticPath()
        dry = np.linspace(0, 0.2, 512, dtype=np.float32)
        self.assertIs(a.clean(dry)[0], dry)
        self.assertTrue(echoes("请说名字和位置。", "", ["请说名字或位置"]))
        self.assertFalse(echoes("选红色那个", "", ["请说名字或位置"]))
        self.assertTrue(hold("先等一下。"))
        self.assertFalse(hold("停车场在哪里？"))

    def test_overflow_drops_old_reference(self):
        a = AcousticPath()
        block = np.full(512, 0.1, dtype=np.float32)
        a.played(block, 16000)
        a.played(block, 16000)
        a.reset()
        self.assertIs(a.clean(block)[0], block)

    def test_cancel_during_synthesis_does_not_start_playback(self):
        ready = threading.Event()
        resume = threading.Event()

        def synth(msg):
            ready.set()
            resume.wait(2)
            return np.ones(512, dtype=np.float32)

        player = Mock()
        speaker = Speaker(self.fail, render=synth, player=player)
        try:
            speaker.say("测试一条延迟回答")
            self.assertTrue(ready.wait(2))
            speaker.stop()
            resume.set()
        finally:
            resume.set()
            speaker.close()
        player.enqueue.assert_not_called()
        self.assertFalse(speaker.echo("延迟回答"))

    def test_channel_two_does_not_mix_channel_one(self):
        from duplex import Capture

        source = Capture(AcousticPath(), threading.Event(), channel=2)
        samples = np.zeros((512, 2), dtype=np.float32)
        samples[:, 1] = 0.125
        source.mic._on_data(samples, 512, None, None)
        out, overflow = source.read()
        self.assertFalse(overflow)
        np.testing.assert_array_equal(out[0], samples[:, 1])

    def test_queue_overflow_discards_old_mic_samples(self):
        from duplex import Capture

        source = Capture(AcousticPath(), threading.Event())
        for _ in range(12):
            source.push(np.ones(512, np.float32), False)
        source.push(np.zeros(512, np.float32), False)
        self.assertEqual(source.read(), ([], True))
        blocks, overflow = source.read()
        self.assertFalse(overflow)
        self.assertFalse(blocks[0].any())

    def test_reply_is_not_an_echo_until_actually_played(self):
        speaker = Speaker(self.fail)
        speaker._phrase = "请告诉我它的名字或位置。"
        speaker._played(np.zeros(512, np.float32), 16000)
        self.assertFalse(speaker.echo("名字和位置"))
        speaker._played(np.full(512, 0.12, np.float32), 16000)
        reference = speaker.recent()
        self.assertTrue(speaker.echo("名字和位置"))
        speaker._sounded = ("", 0.0)
        self.assertFalse(speaker.echo("名字和位置"))
        self.assertTrue(speaker.echo("名字和位置", reference))
        self.assertFalse(speaker.echo("我要红色那个", reference))

    def test_old_mic_session_cannot_disconnect_new_session(self):
        speaker = Speaker(self.fail)
        old = speaker.attach()
        fresh = speaker.attach()
        speaker.detach(old)
        self.assertIs(speaker._mic, fresh)
        speaker.detach(fresh)
        self.assertIsNone(speaker._mic)
