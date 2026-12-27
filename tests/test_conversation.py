import json
import unittest
from unittest.mock import patch

from conversation import Dialogue, Speech
from live import Scene
from vendor.chat_wire import preview, read_stream

import launch


class Conversation(unittest.TestCase):
    def test_recent_complete_turns_and_one_observation(self):
        d = Dialogue()
        for i in range(6):
            d.remember(str(i), f"答{i}")
        d.observation = "导出完成"
        self.assertEqual(d.context()[0], ["2", "答2"])
        self.assertEqual(len(d.context()), 5)
        d.remember("接下来呢", "保存")
        self.assertEqual(len(d.context()), 4)
        d.clear()
        self.assertEqual(d.context(), [])

    def test_stream_frames(self):
        text = '{"reply":"进度 20%。你说的是\\"保存\\"吗？","point":[10,9]}'
        events = [b": heartbeat\r\n", b'data: {"choices":[]}\n']
        for chunk in (text[:15], text[15:]):
            events.append(
                b"data: "
                + json.dumps({"choices": [{"delta": {"content": chunk}}]}).encode()
                + b"\r\n"
            )
        seen = []
        self.assertEqual(read_stream(events + [b"data: [DONE]\n"], seen.append), text)
        self.assertEqual(seen[-1], json.loads(text)["reply"])
        self.assertNotIn("point", seen[-1])
        with self.assertRaises(ValueError):
            read_stream(events, seen.append)

    def test_partial_json(self):
        self.assertEqual(preview('  ```json\n{"reply" : "说明\\u4e2d\\u6'), "说明中")
        self.assertEqual(preview('{"point":[1,2],"reply":"hi"}'), "")
        self.assertEqual(preview('{"reply":"你好\\'), "你好")

    def test_speech_never_repeats_prefix(self):
        s = Speech()
        self.assertEqual(s.take("先保存"), "")
        self.assertEqual(s.take("先保存。接"), "先保存。")
        self.assertEqual(s.take("先保存。接着选格式。"), "接着选格式。")
        self.assertEqual(s.take("先保存。接着选格式。好了", final=True), "好了")
        self.assertEqual(s.take("先保存。接着选格式。好了", final=True), "")

    def test_retry_only_latest_frame_and_stop(self):
        s = Scene()
        s.sample((0, 0, 5, 5), bytes(96 * 54 * 3), 0)
        for i in range(3):
            t = 10 * i + 1
            self.assertTrue(s.ready(t))
            s.send(i, t)
            self.assertTrue(s.finish(i))
            self.assertEqual(s.retry(t), i < 2)
            self.assertFalse(s.ready(t + 1))
        self.assertFalse(s.ready(100))
        s.sample((0, 0, 10, 10), bytes(96 * 54 * 3), 101)
        self.assertTrue(s.ready(102))
        s.send("new", 102)
        self.assertTrue(s.finish("new"))
        self.assertTrue(s.retry(102))
        s.interrupt()
        self.assertFalse(s.ready(200))

    def test_history_is_text_only_and_bounded(self):
        cfg = {"model": "demo", "base_url": "http://localhost/v1"}
        with (
            patch.object(launch, "settings", return_value=cfg),
            patch.object(launch, "via_wsl", return_value=False),
            patch("http.client.HTTPConnection") as http,
        ):
            conn = http.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.getheader.return_value = "application/json"
            response.read.return_value = b'{"choices":[{"message":{"content":"ok"}}]}'
            seen = []
            self.assertEqual(
                launch.ask("然后呢", "FRAME", [["问题", "答案"]] * 8, seen.append), "ok"
            )
            body = json.loads(conn.request.call_args.args[2])
            self.assertEqual(len(body["messages"]), 12)
            self.assertEqual(
                body["messages"][-2], {"role": "assistant", "content": "答案"}
            )
            self.assertEqual(json.dumps(body).count('image_url":'), 1)
            self.assertTrue(body["stream"])


class LocalFollowUp(unittest.TestCase):
    def test_location_revalidates_same_buttons(self):
        from core import Button, Hint, location

        rect = (-100, 0, 500, 600)
        a = Button("查看", (1,), (-70, 50, 0, 100))
        b = Button("查看", (2,), (400, 500, 480, 590))
        hint = Hint("选了第二个", button=b, choices=(a, b))
        self.assertIn("右下", location(hint, [b, a], rect).message)
        self.assertIsNone(location(hint, [b], rect).button)
        self.assertIsNone(location(hint, [a], rect).button)
        self.assertIsNone(location(Hint("指引", point=(200, 300)), [a, b], rect).button)


class Workers(unittest.TestCase):
    def test_cancel_during_rpc_read(self):
        import sys
        import threading

        first = threading.Event()
        messages = []

        def respond(_, msg):
            messages.append(msg)
            first.set()

        fake = """import json,sys,time
json.loads(sys.stdin.buffer.readline())
print(json.dumps({"part":"started"}),flush=True)
time.sleep(8)
print(json.dumps({"reply":"late"}),flush=True)
"""
        job = launch.Job({"question": "test", "image": "fake"}, respond)
        with patch.object(
            launch, "rpc_command", return_value=[sys.executable, "-c", fake]
        ):
            t = threading.Thread(target=job.run)
            t.start()
            try:
                self.assertTrue(first.wait(4))
            finally:
                job.cancel()
                t.join(4)
            self.assertFalse(t.is_alive())
            self.assertEqual(messages, [{"part": "started"}])

    def test_neural_pipe_and_timeout(self):
        import sys

        from neural import NeuralVoice

        fake = """import sys,time
sys.stdin.buffer.readline()
print('ready',flush=True)
sys.stdin.buffer.readline()
print('AEAAQA==',flush=True)
sys.stdin.buffer.readline()
time.sleep(5)
"""
        worker = NeuralVoice([sys.executable, "-c", fake])
        try:
            self.assertTrue(worker.ready.wait(4))
            self.assertEqual(worker.render("one").tolist(), [0.5, 0.5])
            self.assertIsNone(worker.render("two", timeout=0.05))
            self.assertTrue(worker.closed.is_set())
        finally:
            worker.close()
