"""Exercise UI transitions with an offscreen Qt platform and a simulated input surface."""

import threading
from unittest.mock import patch

import desktop
from core import Button, Window


def test(app, p, phrases=None):
    w = Window(42, 7, "ChawDive · 练习窗口")
    b = Button("保存", (1, 2), (300, 200, 400, 250))
    rect = (0, 0, 800, 600)
    with (
        patch.object(p.live.speaker, "neural_voice"),
        patch.object(desktop, "windows", return_value=[w]),
        patch.object(desktop, "bounds", return_value=rect),
        patch.object(desktop, "buttons", return_value=[(b, None)]) as lookup,
        patch.object(desktop, "capture") as capture,
        patch.object(desktop, "worker", side_effect=lambda fn: fn()),
        patch.object(desktop, "invoke") as invoke,
    ):
        p.refresh()
        p.pick.setCurrentIndex(1)
        p.show()
        app.processEvents()
        p.submit("保存按钮在哪？")
        app.processEvents()
        assert p.marker.point == (350, 225) and p.act.isVisible()
        p.grab().save("panel-test.png")
        p.submit("那它在左边还是右边？")
        assert "保存" in p.answer.text() and "上方" in p.answer.text()
        capture.assert_not_called()
        p.submit("帮我点")
        assert p.session.pending == b and not invoke.called
        p.submit("先停一下，不要发送。")
        assert not p.act.isVisible() and not p.marker.isVisible()
        p.submit("保存在哪里")
        p.submit("点它")
        p.act.click()
        assert invoke.call_count == 1
        stale = p.session.begin(w)
        p.request = (stale, w, rect)
        p.halt()
        p.receive(("reply", stale, '{"reply":"旧结果","point":[100,100]}'))
        assert not p.marker.isVisible() and p.session.last is None
        p.submit("保存在哪里")
        p.ask_confirm()
        p.mic_cancel = threading.Event()
        p.receive(("audio", p.mic_cancel, "start", ""))
        p.halt()
        p.receive(("audio", p.mic_cancel, "text", "保存在哪"))
        assert not p.session.last
        p.submit("保存在哪")
        p.ask_confirm()
        left = Button("查看", (7,), (120, 100, 220, 150))
        right = Button("查看", (8,), (400, 100, 500, 150))
        lookup.return_value = [(right, None), (left, None)]
        if phrases:
            for index, phrase in enumerate(phrases):
                p.receive(("audio", p.mic_cancel, "start", ""))
                assert p.session.pending is None
                p.receive(("audio", p.mic_cancel, "text", phrase))
                app.processEvents()
                if index == 7:
                    assert p.session.last is None and p.session.pending is None
                    break
                hint = p.session.last
                assert hint is not None and hint.choices == (left, right)
                if index in (1, 4):
                    expected = right if index == 1 else left
                    assert hint.button in (None, expected)
                    print(
                        "Direction",
                        phrase,
                        "selected" if hint.button else "asked for number",
                    )
                if index in (2, 3, 5, 6):
                    assert hint.button == (right if index in (2, 3) else left)
                assert (p.session.pending is not None) == (index in (3, 6))
            assert invoke.call_count == 1
            print("Voice correction and stop PASS")
        p.submit("查看在哪")
        app.processEvents()
        assert p.choice_bar.isVisible() and not p.act.isVisible()
        assert [badge.point for badge in p.badges] == [(170, 125), (450, 125)]
        p.submit("帮我点")
        assert p.session.pending is None
        p.numbers[1].click()
        p.submit("帮我点")
        assert p.session.pending == right
        p.receive(("audio", p.mic_cancel, "start", ""))
        assert not p.session.pending and not p.act.isVisible()
        p.receive(("audio", p.mic_cancel, "text", "不对，换左边的"))
        assert p.session.last.button == left and not p.session.pending
        p.submit("帮我点")
        p.act.click()
        assert invoke.call_count == 2 and invoke.call_args.args[1] == left
        still_valid = invoke.call_args.args[2]
        assert still_valid()
        p.halt()
        assert not still_valid()
        assert not p.choice_bar.isVisible() and not any(
            badge.isVisible() for badge in p.badges
        )
        p.submit("查看在哪")
        p.submit("2")
        p.submit("帮我点")
        p.submit("换左侧那个")
        assert p.session.pending is None and p.session.last.button == left
        p.submit("帮我点")
        p.pick.setCurrentIndex(0)
        assert p.session.last is None and not p.choice_bar.isVisible()
        p.pick.setCurrentIndex(1)
        p.submit("查看在哪")
        lookup.return_value = [(right, None)]
        p.submit("右边那个")
        assert p.session.last is None and not p.act.isVisible()
        capture.assert_not_called()
        p.pick.setCurrentIndex(0)
        assert not p.session.pending and not p.act.isVisible()
        p.pick.setCurrentIndex(1)
        test_live(app, p, w, rect, invoke)
        test_duplex(app, p, invoke)
        test_dialogue(p, w, rect, invoke)
        print(
            "UI OK: guide, follow, stop, explicit confirm, delayed reply, window change",
            flush=True,
        )
        p.close()
    return 0


def test_live(app, p, window, rect, invoke):
    import time

    from live import fingerprint
    from PIL import Image
    from watch import Frame

    black = Image.new("RGB", (320, 180), "black")
    white = Image.new("RGB", (320, 180), "white")
    first = Frame(rect, fingerprint(black), black)
    next_frame = Frame(rect, fingerprint(white), white)
    calls = invoke.call_count
    with (
        patch.object(desktop, "identity", return_value=window),
        patch.object(p, "send_image") as dispatch,
        patch.object(p.live.speaker, "stop") as silence,
    ):
        p.live.start(window)
        watch = p.live.watch
        p.receive(("frame", watch, first))
        watch.scene.changed_at = time.monotonic() - 1
        p.receive(("frame", watch, first))
        assert dispatch.call_count == 1
        key = dispatch.call_args.args[0]
        p.receive(("frame", watch, next_frame))
        p.receive(("reply", key, '{"reply":"旧画面","point":[250,400]}'))
        assert "旧画面" not in p.answer.text() and not p.marker.isVisible()
        watch.scene.next_send = 0
        watch.scene.changed_at = time.monotonic() - 1
        p.receive(("frame", watch, next_frame))
        assert dispatch.call_count == 2
        key = dispatch.call_args.args[0]
        silence.reset_mock()
        p.receive(("audio", p.mic_cancel, "start", ""))
        assert silence.called
        p.receive(("audio", p.mic_cancel, "partial", "帮我点"))
        assert "帮我点" in p.live.caption.text() and not p.session.pending
        p.receive(("reply", key, '{"reply":"被打断的回答"}'))
        assert "被打断" not in p.answer.text()
        p.receive(("audio", p.mic_cancel, "text", "先停一下。"))
        assert watch.closed.is_set() and not p.live.watch
        p.receive(("frame", watch, first))
        assert dispatch.call_count == 2
        p.submit("帮我盯着进度")
        local = p.live.watch
        assert local.local
        p.receive(("progress", local, 27))
        p.submit("现在到多少了？")
        assert "27%" in p.answer.text()
        p.submit("这个界面有什么")
        assert dispatch.call_count == 2
        p.submit("停止跟踪")
        assert local.closed.is_set()
        p.live.start(window)
        watch = p.live.watch
        p.pick.setCurrentIndex(0)
        assert watch.closed.is_set()
        p.receive(("frame", watch, first))
        assert dispatch.call_count == 2 and invoke.call_count == calls
        print(
            "Watch UI PASS: discard stale scenes, speech interruption, stop, switch",
            flush=True,
        )


def test_duplex(app, p, invoke):
    """Exercise the real mode switch without opening a microphone or a speaker."""
    ready = threading.Event()

    def fake_listen(
        cancel, start, final, on_ready, partial, *, acoustic, channel, on_level
    ):
        on_ready()
        on_level(0.08)
        ready.set()
        cancel.wait(3)

    p.pick.setCurrentIndex(1)
    count = invoke.call_count
    with (
        patch("voice.listen", fake_listen),
        patch.object(p.live.speaker, "say"),
        patch.object(p, "submit", wraps=p.submit) as submit,
    ):
        p.live.duplex.click()
        assert ready.wait(2)
        app.processEvents()
        assert (
            p.mic.isChecked()
            and p.live.narrate.isChecked()
            and p.live.duplex.isChecked()
        )
        assert p.live.mic_ready and p.live.meter.value() > 0
        cancel = p.mic_cancel
        p.receive(("audio", cancel, "start", "你想点哪一个按钮？请告诉我名字或位置。"))
        p.receive(("audio", cancel, "text", "请告诉我名字和位置。"))
        submit.assert_not_called()
        p.receive(("audio", cancel, "start", "我找到一个保存按钮。"))
        p.receive(("audio", cancel, "text", "查看在哪"))
        submit.assert_called_once_with("查看在哪")
        p.receive(("audio", cancel, "start", "请等一下。"))
        p.receive(("audio", cancel, "text", "等一下"))
        assert p.session.last is None
        assert p.live.duplex.isChecked() and not cancel.is_set()
        p.receive(("audio", cancel, "start", ""))
        p.receive(("audio", cancel, "partial", "帮我点"))
        app.processEvents()
        p.grab().save("panel-duplex.png")
        p.receive(("audio", cancel, "text", "结束双工"))
        assert (
            cancel.is_set() and not p.mic.isChecked() and not p.live.narrate.isChecked()
        )
        assert not p.live.duplex.isChecked() and not p.live.meter.isVisible()
        assert invoke.call_count == count
    print("Local duplex UI PASS: opt-in, residual echo, interruption, mute", flush=True)


def test_dialogue(p, w, rect, invoke):
    import json
    import os
    import time

    from live import fingerprint
    from PIL import Image
    from watch import Frame

    image = Image.new("RGB", (320, 180), "black")
    frame = Frame(rect, fingerprint(image), image)
    calls = invoke.call_count
    with (
        patch.dict(os.environ, {"CHAWDIVE_VISION": "1"}),
        patch.object(desktop, "window_image", return_value=(rect, image)),
        patch.object(desktop, "identity", return_value=w),
        patch.object(p.live.speaker, "say") as say,
        patch.object(p.live.speaker, "stop") as stop,
        patch("builtins.print") as out,
    ):
        p.live.start(w)
        watch = p.live.watch
        p.live.narrate.setChecked(True)
        p.submit("画面是什么")
        req = json.loads(out.call_args.args[0][5:])
        assert not req["history"]
        p.receive(("part", req["id"], "正在导出。请"))
        assert p.answer.text().startswith("正在导出。请") and not p.act.isVisible()
        say.assert_called_once_with("正在导出。", append=True)
        p.receive(("reply", req["id"], '{"reply":"正在导出。请等待。"}'))
        say.assert_called_with("请等待。", append=True)
        p.submit("等一下")
        assert p.live.watch is watch and watch.dialogue.context()
        p.submit("它到多少了")
        req = json.loads(out.call_args.args[0][5:])
        assert req["history"] == [["画面是什么", "正在导出。请等待。"]]
        p.receive(("part", req["id"], "进度是"))
        stop.reset_mock()
        p.interrupt()
        assert stop.called and json.loads(out.call_args.args[0][5:]) == {
            "cancel": req["id"]
        }
        p.receive(("part", req["id"], "不应读出。"))
        p.receive(("reply", req["id"], '{"reply":"旧消息"}'))
        assert say.call_count == 2 and len(watch.dialogue.context()) == 1
        p.submit("再看看")
        req = json.loads(out.call_args.args[0][5:])
        p.receive(("busy", req["id"], "busy"))
        assert p.live.watch is watch and watch.scene.failures == 1
        watch.scene.next_send = 0
        watch.scene.changed_at = time.monotonic() - 1
        p.receive(("frame", watch, frame))
        req = json.loads(out.call_args.args[0][5:])
        assert req["automatic"]
        p.receive(("reply", req["id"], '{"reply":"80%"}'))
        assert watch.dialogue.observation == "80%" and not watch.scene.failures
        p.submit("清空对话")
        assert not watch.dialogue.context() and watch.prompt == ""
        watch.dialogue.remember("测试", "答案")
        p.pick.setCurrentIndex(0)
        assert not watch.dialogue.context() and not p.live.watch
        p.live.narrate.setChecked(False)
        assert invoke.call_count == calls
    print(
        "Watch chat PASS: context, streaming, cancel, retry, clear, switch", flush=True
    )
