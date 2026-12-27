"""Explicit validation against the child practice process, using only its controls."""

import os

import desktop
from PySide6.QtCore import QTimer


def exercise(app, p, w):
    attempts = 0

    def duplicates(window, step=0):
        if (
            not p.practice
            or p.practice.poll() is not None
            or window.pid != p.practice_pid
            or p.pick.currentData() != window
        ):
            app.exit(10)
            return
        if step == 0:
            p.submit("查看按钮在哪？")
        elif step in (1, 2, 3):
            hint = p.session.last
            if not hint:
                QTimer.singleShot(200, lambda: duplicates(window, step))
                return
            if len(hint.choices) != 2:
                app.exit(11)
                return
            left, right = hint.choices
            if step == 1:
                if hint.button or p.act.isVisible():
                    app.exit(12)
                    return
                p.grab().save("panel-choices.png")
                print("numbered", [b.point for b in p.badges], flush=True)
                p.submit("右边那个")
            elif step == 2:
                p.submit("帮我点")
                if p.session.pending != right:
                    app.exit(13)
                    return
                p.submit("不对，换左边的")
                if p.session.pending:
                    app.exit(14)
                    return
            else:
                if hint.button != left or p.session.pending:
                    app.exit(15)
                    return
                p.submit("帮我点")
                if (
                    p.session.pending != left
                    or desktop.identity(window.handle) != window
                ):
                    app.exit(16)
                    return
                print("correction", p.answer.text(), flush=True)
                p.act.click()
        else:
            current = desktop.identity(window.handle)
            if (
                current
                and current.pid == window.pid
                and current.title == "练习回调 · 左侧查看"
            ):
                print("practice integration PASS", current.title, flush=True)
                app.exit(0)
                return
            if step > 10 or current != window:
                print("unexpected callback", p.answer.text(), flush=True)
                app.exit(17)
                return
        QTimer.singleShot(450, lambda: duplicates(window, step + 1))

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
                p.refresh()
                for index in range(1, p.pick.count()):
                    if p.pick.itemData(index) == current:
                        p.pick.setCurrentIndex(index)
                        duplicates(current)
                        return
                app.exit(8)
                return
            if step > 6:
                app.exit(5)
                return
        QTimer.singleShot(700, lambda: drive(step + 1))

    QTimer.singleShot(
        650, lambda: drive(-2 if os.environ.get("CHAWDIVE_VISION") == "1" else 0)
    )
