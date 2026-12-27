"""Narrow Windows boundary. No mouse injection or keyboard input."""

import ctypes as ct
import os
import threading
from ctypes import wintypes as wt

import uiautomation as auto
from core import Button, Window, valid_target

u = ct.windll.user32
u.GetWindowLongW.restype = ct.c_long
u.GetAncestor.restype = wt.HWND
u.WindowFromPoint.restype = wt.HWND
u.WindowFromPoint.argtypes = [wt.POINT]
u.GetForegroundWindow.restype = wt.HWND


def identity(h):
    if not u.IsWindowVisible(h) or u.IsIconic(h):
        return None
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(h, ct.byref(pid))
    if pid.value == os.getpid():
        return None
    title = ct.create_unicode_buffer(1024)
    u.GetWindowTextW(h, title, len(title))
    if not title.value or title.value == "Program Manager":
        return None
    return Window(int(h), pid.value, title.value)


def windows():
    items = []

    @ct.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def add(h, _):
        item = identity(h)
        if item and not u.GetWindowLongW(h, -20) & 0x80:
            items.append(item)
        return True

    u.EnumWindows(add, 0)
    return items


def bounds(w):
    rect = wt.RECT()
    if identity(w.handle) != w or not u.GetWindowRect(w.handle, ct.byref(rect)):
        raise ValueError("窗口已变化，请重新选择。")
    return rect.left, rect.top, rect.right, rect.bottom


def buttons(w):
    left, top, right, bottom = bounds(w)
    root = auto.ControlFromHandle(w.handle)
    if not root or root.ProcessId != w.pid:
        return
    api = auto.uiautomation._AutomationClient.instance().IUIAutomation
    condition = api.CreatePropertyCondition(30003, 50000)
    items = root.Element.FindAll(4, condition)
    if not items:
        return
    if items.Length > 180:
        raise ValueError("窗口按钮太多，无法排除重名。")
    for i in range(items.Length):
        try:
            el = auto.Control.CreateControlFromElement(items.GetElement(i))
            if (
                el.ProcessId != w.pid
                or el.IsOffscreen
                or not el.IsEnabled
                or el.IsPassword
            ):
                continue
            label = el.Name.strip()
            if not label or len(label) > 100:
                continue
            r = el.BoundingRectangle
            if not (
                left <= r.left < r.right <= right and top <= r.top < r.bottom <= bottom
            ):
                continue
            uid = tuple(el.GetRuntimeId())
            if uid:
                yield Button(label, uid, (r.left, r.top, r.right, r.bottom)), el
        except (OSError, AttributeError, TypeError):
            continue


def midpoint(b):
    l, t, r, d = b.bounds
    return ((l + r) // 2, (t + d) // 2)


def invoke(w, button, valid, choices=()):
    # Reacquire the control from the same root. Never substitute a coordinate click.
    current = list(buttons(w))
    if not valid_target(button, choices, [b for b, _ in current]):
        raise ValueError("目标已改变，请重新定位。")
    x, y = midpoint(button)
    hit = u.WindowFromPoint(wt.POINT(x, y))
    if not hit or u.GetAncestor(hit, 2) != w.handle:
        raise ValueError("按钮被遮挡，请先移开遮挡。")
    pattern = next(el for b, el in current if b == button).GetInvokePattern()
    if not pattern or identity(w.handle) != w or not valid():
        raise ValueError("操作已取消或该按钮不支持调用。")
    if not pattern.Invoke(waitTime=0):
        raise ValueError("应用没有接受按钮调用。")


def window_image(w):
    from PIL import ImageGrab

    rect = bounds(w)
    im = ImageGrab.grab(window=w.handle)
    if rect != bounds(w) or im.width < 30 or im.height < 30:
        raise ValueError("窗口变化，请再试。")
    im.thumbnail((1280, 1280))
    return rect, im.convert("RGB")


def jpeg(im):
    import base64
    import io

    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=75)
    return base64.b64encode(buf.getvalue()).decode("ascii")


def capture(w):
    rect, im = window_image(w)
    return rect, jpeg(im)


def worker(fn):
    def run():
        with auto.UIAutomationInitializerInThread():
            fn()

    threading.Thread(target=run, daemon=True).start()


def progress(w):
    """Read exactly one visible progress bar. No capture or OCR fallback."""
    bounds(w)
    root = auto.ControlFromHandle(w.handle)
    if not root or root.ProcessId != w.pid:
        raise ValueError("窗口已变化")
    api = auto.uiautomation._AutomationClient.instance().IUIAutomation
    cond = api.CreatePropertyCondition(30003, auto.ControlType.ProgressBarControl)
    found = root.Element.FindAll(4, cond)
    if not found:
        return None
    bars = []
    for index in range(found.Length):
        c = auto.Control.CreateControlFromElement(found.GetElement(index))
        if c.ProcessId == w.pid and not c.IsOffscreen and not c.IsPassword:
            bars.append(c)
    if len(bars) != 1:
        return None
    pattern = bars[0].GetRangeValuePattern()
    if not pattern:
        return None
    a, b, v = pattern.Minimum, pattern.Maximum, pattern.Value
    if b <= a or not a <= v <= b:
        return None
    # Never round incomplete work up to 100%.
    return 100 if v == b else min(99, int(100 * (v - a) / (b - a)))
