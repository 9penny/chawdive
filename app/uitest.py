"""Exercise UI transitions with an offscreen Qt platform and a simulated input surface."""

from unittest.mock import patch

import desktop
from core import Button, Window


def test(app, p):
    w = Window(42, 7, "ChawDive · 练习窗口")
    b = Button("保存", (1, 2), (300, 200, 400, 250))
    rect = (0, 0, 800, 600)
    with (
        patch.object(desktop, "windows", return_value=[w]),
        patch.object(desktop, "bounds", return_value=rect),
        patch.object(desktop, "buttons", return_value=[(b, None)]),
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
        p.mic_cancel = __import__("threading").Event()
        p.receive(("audio", p.mic_cancel, "start", ""))
        p.halt()
        p.receive(("audio", p.mic_cancel, "text", "保存在哪"))
        assert not p.session.last
        p.submit("保存在哪")
        p.ask_confirm()
        p.pick.setCurrentIndex(0)
        assert not p.session.pending and not p.act.isVisible()
        print(
            "UI OK: guide, follow, stop, explicit confirm, delayed reply, window change",
            flush=True,
        )
        p.close()
    return 0
