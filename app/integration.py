"""Explicit validation against the child practice process, using only its controls."""

import os

import desktop
from PySide6.QtCore import QTimer


def exercise(app, p, w):
    attempts = 0

    def drive(step=0):
        nonlocal attempts
        if not p.practice or p.practice_pid != w.pid or p.practice.poll() is not None:
            app.exit(4)
            return
        if p.pick.currentData() != w and step < 3:
            app.exit(7)
            return
        if step == -2:
            p.submit("中间那个写着保存的按钮在画面什么位置？")
        elif step == -1:
            if not p.session.last:
                attempts += 1
                if attempts % 3 == 1:
                    print("Vision waiting", p.answer.text(), flush=True)
                if attempts >= 25:
                    app.exit(9)
                    return
                QTimer.singleShot(400, lambda: drive(-1))
                return
            print(
                "Vision on own visible practice:",
                p.answer.text(),
                p.session.last.point,
                flush=True,
            )
        elif step == 0:
            print("practice attached", w, flush=True)
            p.submit("保存按钮在哪？")
        elif step == 1:
            print("hint", p.answer.text(), p.marker.point, flush=True)
            if not p.session.last or not p.session.last.button:
                QTimer.singleShot(750, lambda: drive(1))
                return
            p.grab().save("panel-windows.png")
            p.submit("帮我点")
            p.submit("停")
            assert not p.session.pending and p.pick.currentData() == w
            p.submit("保存在哪？")
        elif step == 2:
            if not p.session.last:
                QTimer.singleShot(500, lambda: drive(2))
                return
            xy = desktop.midpoint(p.session.last.button)
            print(
                "window",
                desktop.bounds(w),
                "display",
                desktop.u.GetSystemMetrics(0),
                desktop.u.GetSystemMetrics(1),
                "center",
                xy,
                "root matches",
                desktop.u.GetAncestor(
                    desktop.u.WindowFromPoint(desktop.wt.POINT(*xy)), 2
                )
                == w.handle,
                flush=True,
            )
            p.submit("点它")
            assert (
                p.session.pending
                and p.session.pending.name == "保存"
                and p.pick.currentData() == w
            )
            print("confirm", p.answer.text(), flush=True)
            p.act.click()
        else:
            current = desktop.identity(w.handle)
            print("observed", current, p.answer.text(), flush=True)
            if current and current.title == "练习回调 · 保存" and current.pid == w.pid:
                print("practice integration PASS", flush=True)
                app.exit(0)
                return
            if step > 6:
                app.exit(5)
                return
        QTimer.singleShot(700, lambda: drive(step + 1))

    QTimer.singleShot(
        650, lambda: drive(-2 if os.environ.get("CHAWDIVE_VISION") == "1" else 0)
    )
