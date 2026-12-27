"""End-to-end window observation test. Only the practice child is eligible."""

import base64
import io
import json
import os
import sys
import time

from PIL import Image
from PySide6.QtCore import QTimer


def exercise(app, p, w):
    if "--progress-check" in sys.argv:
        progress_test(app, p, w)
        return
    real = os.environ.get("CHAWDIVE_VISION") == "1" and "--live-model-check" in sys.argv
    if "--live-model-check" in sys.argv and not real:
        print(
            "No vision model configured. Use --live-check for an offline check.",
            flush=True,
        )
        app.exit(38)
        return
    started = time.monotonic()
    requests = []
    areas = []
    orig = p.send_image

    def send(key, question, image):
        if not p.practice or p.practice_pid != w.pid or p.pick.currentData() != w:
            app.exit(30)
            return
        requests.append(key)
        # Inspect actual bar pixels in the captured window, not the progress timer.
        im = Image.open(io.BytesIO(base64.b64decode(image))).convert("RGB")
        pixels = sum(
            1 for r, g, b in im.get_flattened_data() if r > 170 and g < 120 and b < 100
        )
        areas.append(pixels)
        print("watch request", len(requests), key, "orange pixels", pixels, flush=True)
        if real:
            orig(key, question, image)
        else:
            QTimer.singleShot(
                140,
                lambda: p.receive(
                    ("reply", key, json.dumps({"reply": f"测试画面 {len(requests)}"}))
                ),
            )

    p.send_image = send
    p.live.start(w)
    watch = p.live.watch
    watch.prompt = "只回答当前的导出进度百分比，例如 50%。"
    last = 0

    def advance(step=0):
        nonlocal last
        if (
            not p.practice
            or p.practice_pid != w.pid
            or p.pick.currentData() != w
            or p.practice.poll() is not None
        ):
            app.exit(31)
            return
        if step < 3 and p.live.watch != watch:
            print("watch stopped early", p.answer.text(), flush=True)
            app.exit(32)
            return
        now = time.monotonic()
        if step == 0 and watch.last_message:
            print("initial reply", watch.last_message, flush=True)
            if real and "20" not in watch.last_message:
                app.exit(33)
                return
            last = now
            step = 1
        elif step == 1 and now - last > 3.3:
            if len(requests) != 1:
                app.exit(34)
                return
            p.grab().save("panel-live.png")
            p.practice.stdin.write(b"+")
            p.practice.stdin.flush()
            step = 2
        elif step == 2 and len(requests) >= 2 and watch.last_message:
            print("updated reply", watch.last_message, flush=True)
            if real and "80" not in watch.last_message:
                app.exit(35)
                return
            p.halt()
            p.practice.stdin.write(b"+")
            p.practice.stdin.flush()
            last = now
            step = 3
        elif step == 3 and now - last > 3.5:
            if (
                watch.closed.is_set()
                and not p.live.watch
                and len(requests) == 2
                and areas[1] > areas[0] * 2 > 0
            ):
                print(
                    "LIVE PASS: stable, changed, stopped",
                    round(now - started, 2),
                    flush=True,
                )
                app.exit(0)
            else:
                app.exit(36)
            return
        QTimer.singleShot(120, lambda: advance(step))

    advance()


def progress_test(app, p, w):
    def forbidden(*args):
        app.exit(51)

    p.send_image = forbidden
    p.live.progress.click()
    watch = p.live.watch

    def poll(second=False):
        if (
            not watch
            or watch != p.live.watch
            or p.pick.currentData() != w
            or not watch.local
        ):
            app.exit(52)
            return
        if watch.percent != (80 if second else 20):
            QTimer.singleShot(100, lambda: poll(second))
            return
        p.submit("现在到多少了？")
        print("UIA", p.answer.text(), flush=True)
        if second:
            p.live.progress.click()
            if p.live.watch or not watch.closed.is_set():
                app.exit(53)
                return
            print("Local progress PASS", flush=True)
            app.exit(0)
        else:
            p.practice.stdin.write(b"+")
            p.practice.stdin.flush()
            QTimer.singleShot(250, lambda: poll(True))

    poll()
