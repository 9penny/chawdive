import unittest
from dataclasses import replace

from core import Button, Session, Window, choose, direct, intent, valid_target


class Choices(unittest.TestCase):
    def setUp(self):
        self.left = Button("查看", (11,), (-300, 100, -200, 140))
        self.right = Button("查看", (12,), (-180, 100, -80, 140))
        self.buttons = [self.right, self.left]
        self.hint = direct("查看按钮在哪？", self.buttons)
        self.w = Window(1, 1, "窗口")

    def test_ordinal_is_spatial_not_enumeration_order(self):
        self.assertEqual(self.hint.choices, (self.left, self.right))
        self.assertIsNone(self.hint.button)
        for phrase in ("右边那个", "选第二个", "点第2个", "二号", "2"):
            self.assertEqual(intent(phrase), "choose")
            self.assertEqual(
                choose(self.hint, phrase, self.buttons[::-1]).button, self.right
            )
        self.assertEqual(intent("关闭第二个标签页"), "find")
        self.assertEqual(intent("不要点第二个"), "stop")

    def test_correction_cancels_previous_confirmation(self):
        s = Session()
        selected = choose(self.hint, "右边那个", self.buttons)
        s.accept(s.begin(self.w), self.w, selected)
        self.assertIn("2 号", s.follow(self.w))
        previous = s.context(self.w)
        version = s.begin(self.w)
        corrected = choose(previous, "不对，换左边的", self.buttons)
        self.assertTrue(s.accept(version, self.w, corrected))
        self.assertIsNone(s.pending)
        self.assertIn("1 号", s.follow(self.w))
        self.assertEqual(s.take(self.w), self.left)
        self.assertIsNone(s.take(self.w))

    def test_selection_does_not_guess(self):
        self.assertIsNone(choose(self.hint, "上面那个", self.buttons).button)
        self.assertIsNone(choose(self.hint, "第三个", self.buttons).button)
        self.assertIsNone(choose(self.hint, "另一个", self.buttons).button)
        s = Session()
        s.accept(s.begin(self.w), self.w, self.hint)
        self.assertIn("编号", s.follow(self.w))
        self.assertIsNone(s.pending)
        s.expires = 0
        self.assertIsNone(s.context(self.w))

    def test_vertical_layout_and_another(self):
        lower = replace(self.right, bounds=(-300, 160, -200, 205))
        buttons = [lower, self.left]
        h = direct("查看", buttons)
        sel = choose(h, "下面的", buttons)
        self.assertEqual(sel.button, lower)
        self.assertEqual(choose(sel, "另一个", buttons).button, self.left)
        self.assertIsNone(choose(sel, "左边那个", buttons).button)

    def test_disappeared_replaced_or_moved_controls_invalidate_group(self):
        self.assertTrue(valid_target(self.right, self.hint.choices, self.buttons))
        for changed in (
            [self.right],
            [self.right, replace(self.left, runtime_id=(2,))],
            [self.right, replace(self.left, bounds=(0, 10, 30, 50))],
            [self.left, self.right, self.right],
        ):
            self.assertFalse(valid_target(self.right, self.hint.choices, changed))
            with self.assertRaises(ValueError):
                choose(self.hint, "右边那个", changed)
        self.assertFalse(valid_target(self.right, (), self.buttons))

    def test_unrelated_and_expired_requests_cannot_invoke(self):
        s = Session()
        s.accept(s.begin(self.w), self.w, self.hint)
        self.assertIsNone(s.context(replace(self.w, pid=5)))
        s.stop()
        self.assertIsNone(s.context(self.w))
        self.assertIsNone(direct("查看详情", self.buttons))

    def test_unclear_correction_keeps_numbers_without_keeping_old_target(self):
        right = choose(self.hint, "右边那个", self.buttons)
        for phrase in ("又干那个。", "不对，换左干的。", "不对", "不是这个", "第十个"):
            self.assertEqual(intent(phrase, choosing=True), "choose")
            retry = choose(right, phrase, self.buttons)
            self.assertIsNone(retry.button)
            self.assertEqual(retry.choices, right.choices)
        self.assertEqual(intent("保存按钮在哪", choosing=True), "find")
        self.assertEqual(intent("不对，先停一下", choosing=True), "stop")

    def test_overlapping_and_too_many_cannot_be_selected(self):
        overlap = replace(self.right, bounds=self.left.bounds)
        self.assertFalse(direct("查看", [overlap, self.left]).choices)
        many = [Button("查看", (i,), (10 * i, 0, 10 * i + 9, 10)) for i in range(10)]
        self.assertFalse(direct("查看", many).choices)
