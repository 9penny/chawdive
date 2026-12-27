"""ChawDive interaction state. Only the local UI can authorize an invocation."""

import json
import re
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Window:
    handle: int
    pid: int
    title: str


@dataclass(frozen=True)
class Button:
    name: str
    runtime_id: tuple
    bounds: tuple


@dataclass(frozen=True)
class Hint:
    message: str
    point: tuple | None = None
    button: Button | None = None


def text(s):
    return re.sub(r"[\s，。！？、！?：:,“”‘’「」!]+", "", s).casefold()


def intent(s):
    s = text(s)
    if any(
        t in s
        for t in (
            "停一下",
            "暂停",
            "停止",
            "停下",
            "取消操作",
            "别点",
            "不要点",
            "不要发送",
            "撤销操作",
            "算了",
        )
    ) or s in {"停", "stop", "取消", "先停"}:
        return "stop"
    if s in {
        "帮我点",
        "帮我点它",
        "点它",
        "帮我点一下",
        "点这个",
        "就是这个",
        "点击它",
        "帮我点击",
        "点一下",
        "打开它",
        "帮我打开",
    }:
        return "follow"
    return "find"


def direct(s, buttons):
    """Resolve an unambiguous named button. Do not infer from a substring."""
    q = re.sub(
        "^(请帮我|请问|请|帮我|我要|我想|给我|找一下|找到|点击|点一下|点|指一下|指出|打开)+",
        "",
        text(s),
    )
    q = re.sub("(按钮|在哪里|在哪儿|在哪|怎么找|在什么地方|的位置|一下|呢)+$", "", q)
    matches = [b for b in buttons if q and text(b.name) == q]
    if len(matches) == 1:
        return Hint("找到了「" + matches[0].name + "」", button=matches[0])


def visual(raw, width, height):
    """A model is allowed to give advice, never executable input."""
    fence = re.fullmatch(
        r"```(?:json)?\s*\n(.*?)\n```", raw.strip(), re.DOTALL | re.IGNORECASE
    )
    obj = json.loads(fence[1] if fence else raw)
    if not isinstance(obj, dict) or set(obj) not in ({"reply"}, {"reply", "point"}):
        raise ValueError("无法核对模型建议")
    msg = obj["reply"]
    if not isinstance(msg, str) or not 0 < len(msg.strip()) <= 320:
        raise ValueError("缺少提示")
    pair = obj.get("point")
    if pair is None:
        return Hint(msg)
    if (
        not isinstance(pair, list)
        or len(pair) != 2
        or any(type(x) is not int or x < 0 or x > 1000 for x in pair)
    ):
        raise ValueError("坐标无效")
    return Hint(
        msg, tuple(round(x * (n - 1) / 1000) for x, n in zip(pair, (width, height)))
    )


class Session:
    def __init__(self):
        self.version = 0
        self.stop()

    def stop(self):
        self.version += 1
        self.last = None
        self.pending = None

    def begin(self, window):
        self.stop()
        self.window = window
        return self.version

    def accept(self, version, window, hint):
        if version != self.version or window != self.window:
            return False
        self.last = hint
        self.expires = time.monotonic() + 30
        return True

    def follow(self, window):
        if not self.last or self.window != window or time.monotonic() >= self.expires:
            self.stop()
            return "请先告诉我目标在哪个位置。"
        if not self.last.button:
            return "这是视觉标注，请手动点击。"
        self.pending = self.last.button
        return "即将点击「" + self.pending.name + "」，请按确认。"

    def take(self, window):
        target = self.pending
        valid = target and self.window == window and time.monotonic() < self.expires
        self.stop()
        return target if valid else None
