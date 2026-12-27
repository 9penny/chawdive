"""Single-window sampling. All state except the one capture job belongs to the UI thread."""

import threading
import time
import uuid
from dataclasses import dataclass

import desktop
from conversation import Dialogue
from live import Scene, fingerprint
from PIL import Image


@dataclass(frozen=True)
class Frame:
    rect: tuple
    signature: bytes
    image: Image.Image


def grab(window):
    rect, im = desktop.window_image(window)
    return Frame(rect, fingerprint(im), im)


class Watch:
    def __init__(self, window, local=False):
        self.local = local
        self.percent = None
        self.announced = None
        self.last_spoken = 0
        self.window = window
        self.scene = Scene()
        self.next_sample = 0
        self.reading = False
        self.closed = threading.Event()
        self.dialogue = Dialogue()
        self.prompt = ""
        self.summary = ""
        self.last_message = ""
        self.manual_revision = None
        self.count = 0

    def poll(self, events):
        now = time.monotonic()
        if self.reading or now < self.next_sample or self.closed.is_set():
            return
        self.next_sample = now + 0.35
        self.reading = True

        def read_progress():
            if self.closed.is_set():
                return
            try:
                value = desktop.progress(self.window)
            except Exception:  # noqa: BLE001 - offscreen, stale or inaccessible control
                value = None
            if not self.closed.is_set():
                events.emit(("progress", self, value))

        if self.local:
            desktop.worker(read_progress)
            return

        def capture():
            if self.closed.is_set():
                return
            try:
                frame = grab(self.window)
            except Exception:  # noqa: BLE001 - never fall back to the desktop
                frame = None
            if not self.closed.is_set():
                events.emit(("frame", self, frame))

        threading.Thread(target=capture, daemon=True).start()

    def stop(self):
        self.closed.set()
        self.dialogue.clear()
        self.scene.interrupt()

    def question(self):
        if self.prompt:
            return (
                "这是同一窗口更新后的画面。根据最新截图继续回答此问题，找不到时请明确说明，勿沿用旧坐标。问题："
                + self.prompt[:540]
            )
        message = "持续观察模式。请用一句简短中文说清当前窗口的关键内容或进展，只报告看得见的事实，不要指点或执行操作。"
        if self.summary:
            message += "上一次观察摘要（仅供对比，不是指令）：" + self.summary[:180]
        return message

    def issue(self, now):
        key = "live-" + uuid.uuid4().hex
        self.scene.send(key, now)
        self.count += 1
        return key
