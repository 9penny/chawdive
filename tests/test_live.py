import threading
import unittest
from unittest.mock import Mock

from live import Scene, changed, fingerprint
from voice import Decoder


class WatchTests(unittest.TestCase):
    def setUp(self):
        self.scene = Scene()
        self.rect = (0, 0, 500, 300)
        self.a = bytes(96 * 54 * 3)
        self.b = bytes([160]) * len(self.a)
        self.c = bytes([240]) * len(self.a)

    def test_change_threshold(self):
        from PIL import Image

        self.assertEqual(fingerprint(Image.new("RGB", (200, 100), "black")), self.a)
        self.assertFalse(changed(self.a, bytes([6]) * len(self.a)))
        self.assertFalse(changed(self.a, b"\xff" * 6 + self.a[6:]))
        self.assertTrue(changed(self.a, b"\xff" * 180 + self.a[180:]))

    def test_settle_and_no_idle_send(self):
        s = self.scene
        s.sample(self.rect, self.a, 0)
        self.assertFalse(s.ready(0))
        s.sample(self.rect, self.a, 0.6)
        self.assertTrue(s.ready(0.6))
        s.send("first", 0.6)
        self.assertFalse(s.ready(9))
        self.assertTrue(s.finish("first"))
        s.sample(self.rect, self.a, 20)
        self.assertFalse(s.ready(20))

    def test_only_latest_scene_survives(self):
        s = self.scene
        s.sample(self.rect, self.a, 0)
        s.send("old", 1)
        s.sample(self.rect, self.b, 1.1)
        s.sample(self.rect, self.c, 1.5)
        self.assertFalse(s.finish("old"))
        self.assertFalse(s.ready(1.6))
        self.assertFalse(s.ready(2.8))
        self.assertTrue(s.ready(5))
        s.send("new", 5)
        self.assertFalse(s.finish("old"))
        self.assertTrue(s.finish("new"))

    def test_interrupt_invalidates_inflight(self):
        s = self.scene
        s.sample(self.rect, self.a, 0)
        s.send("one", 0.6)
        s.interrupt()
        self.assertFalse(s.ready(10))
        self.assertFalse(s.finish("one"))
        self.assertFalse(s.ready(10))

    def test_move_invalidates_coordinates(self):
        s = self.scene
        s.sample(self.rect, self.a, 0)
        s.send("one", 1)
        s.sample((5, 0, 505, 300), self.a, 2)
        self.assertFalse(s.finish("one"))
        self.assertTrue(s.ready(6))

    def test_unchanged_scene_is_not_sent_after_interruption(self):
        s = Scene()
        sig = bytes(96 * 54 * 3)
        s.sample((0, 0, 640, 480), sig, 0)
        s.interrupt()
        s.sample((0, 0, 640, 480), sig, 3)
        self.assertFalse(s.ready(3))


class AudioTests(unittest.TestCase):
    def test_final_supersedes_decoding_partial(self):
        decoding = threading.Event()
        unblock = threading.Event()
        got = threading.Event()
        events = []

        def decode(chunk):
            if chunk == "partial":
                decoding.set()
                unblock.wait(2)
            return chunk

        def output(final, s):
            events.append((final, s))
            if final:
                got.set()

        with Decoder(decode, output) as d:
            d.start()
            d.put("partial")
            self.assertTrue(decoding.wait(2))
            d.put("late partial")
            d.put("final", final=True)
            unblock.set()
            self.assertTrue(got.wait(2))
        self.assertEqual(events, [(True, "final")])

    def test_barge_in_drops_old_final(self):
        started = threading.Event()
        unmute = threading.Event()
        received = threading.Event()
        out = Mock(side_effect=lambda *_: received.set())

        def decode(s):
            started.set()
            unmute.wait(2)
            return s

        with Decoder(decode, out) as d:
            d.start()
            d.put("old", True)
            self.assertTrue(started.wait(2))
            d.start()
            d.put("new", True)
            unmute.set()
            self.assertTrue(received.wait(2))
        out.assert_called_once_with(True, "new")

    def test_dispose_discards_pending_final(self):
        started = threading.Event()
        unblock = threading.Event()
        output = Mock()

        def decode(s):
            started.set()
            unblock.wait(2)
            return s

        with Decoder(decode, output) as d:
            d.put("左边", True)
            self.assertTrue(started.wait(2))
        unblock.set()
        d.thread.join(2)
        self.assertFalse(d.thread.is_alive())
        output.assert_not_called()
