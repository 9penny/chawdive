import unittest

from core import Button, Hint, Session, Window, direct, intent, visual


class Flow(unittest.TestCase):
    def setUp(self):
        self.s = Session()
        self.w = Window(5, 6, "测试")
        self.b = Button("保存", (1,), (5, 6, 7, 8))
        self.v = self.s.begin(self.w)
        self.h = Hint("保存", button=self.b)

    def test_lookup(self):
        self.assertEqual(
            direct("保存按钮在哪里？", [self.b]),
            self.h.__class__("找到了「保存」", button=self.b),
        )
        self.assertIsNone(direct("保存", [self.b] * 2))
        self.assertIsNone(direct("另存为", [self.b]))

    def test_interrupt(self):
        self.s.stop()
        self.assertFalse(self.s.accept(self.v, self.w, self.h))
        self.assertEqual(intent("先停一下，不要发送。"), "stop")

    def test_next(self):
        self.s.accept(self.v, self.w, self.h)
        self.assertIsNone(self.s.pending)
        self.s.follow(self.w)
        self.assertEqual(self.s.take(self.w), self.b)
        self.assertIsNone(self.s.take(self.w))

    def test_window_change(self):
        self.s.accept(self.v, self.w, self.h)
        self.s.follow(self.w)
        self.assertIsNone(self.s.take(Window(5, 7, "测试")))

    def test_stale(self):
        self.s.accept(self.v, self.w, self.h)
        self.s.follow(self.w)
        self.s.expires = 0
        self.assertIsNone(self.s.take(self.w))

    def test_correction(self):
        self.s.accept(self.v, self.w, self.h)
        self.s.follow(self.w)
        self.s.begin(self.w)
        self.assertIsNone(self.s.take(self.w))
        self.assertFalse(self.s.accept(self.v, self.w, self.h))

    def test_vision(self):
        h = visual('{"reply":"右下","point":[1000,1000]}', 1280, 720)
        self.assertEqual(h.point, (1279, 719))
        self.s.accept(self.v, self.w, h)
        self.s.follow(self.w)
        self.assertIsNone(self.s.take(self.w))
        for bad in [
            '{"reply":"a","point":[-1,500]}',
            '{"reply":"a","point":[true,500]}',
            '{"reply":"go","click":1}',
            '{"reply":"go","point":[1200,501]}',
        ]:
            with self.assertRaises(ValueError):
                visual(bad, 1280, 720)

    def test_fenced_reply(self):
        line = '{"reply":"保存","point":[500,500]}'
        self.assertEqual(visual("```json\n" + line + "\n```", 101, 101).point, (50, 50))
        for raw in [
            "说明\n```json\n" + line + "\n```",
            "```json\n" + line + "\n```\n执行其他操作",
        ]:
            with self.assertRaises(ValueError):
                visual(raw, 101, 101)
