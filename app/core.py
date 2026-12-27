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
    choices: tuple[Button, ...] = ()

    def label(self):
        number = f"{self.choices.index(self.button) + 1} 号" if self.choices else ""
        return f"{number}「{self.button.name}」"


_DIGITS = "一二三四五六七八九"
MAX_CHOICES = len(_DIGITS)
_SELECTOR = re.compile(
    r"(?:不对|不是这个是|不是这个|我要的是|我要|请|帮我|换成|换|选|改成|点击|点)*"
    r"(?:(?:第)?([1-9一二三四五六七八九])(?:个|号)?|"
    r"(?:最)?([左右上下])(?:边|面|侧|方)?(?:的)?(?:那个|这个|一个)?|另一个)"
    r"(?:按钮|的)?"
)


def text(s):
    return re.sub(r"[\s，。！？、！?：:,“”‘’「」!]+", "", s).casefold()


def intent(s, *, choosing=False):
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
    if _SELECTOR.fullmatch(s):
        return "choose"
    # Do not send an unclear reference to vision or reuse the old selection.
    if (
        choosing
        and len(s) <= 14
        and (
            s.startswith(("不对", "不是这个", "换成", "改成", "换", "第"))
            or s.endswith(("那个", "那个的", "这个", "这个的"))
        )
    ):
        return "choose"
    return "find"


def _group(q, buttons):
    return tuple(
        sorted(
            (b for b in buttons if q and text(b.name) == q),
            key=lambda b: (b.bounds[1], b.bounds[0], b.runtime_id),
        )
    )


def valid_target(button, choices, buttons):
    expected = choices or (button,)
    return button in expected and _group(text(button.name), buttons) == expected


def direct(s, buttons):
    """Offer same-name candidates without inferring a click from a substring."""
    q = re.sub(
        "^(请帮我|请问|请|帮我|我要|我想|给我|找一下|找到|点击|点一下|点|指一下|指出|打开)+",
        "",
        text(s),
    )
    q = re.sub("(按钮|在哪里|在哪儿|在哪|怎么找|在什么地方|的位置|一下|呢)+$", "", q)
    matches = _group(q, buttons)
    if len(matches) == 1:
        return Hint("找到了「" + matches[0].name + "」", button=matches[0])

    if len(matches) > MAX_CHOICES:
        return Hint("同名按钮太多，请缩小范围或手动选择。")
    if len(matches) > 1 and len({b.runtime_id for b in matches}) == len(matches):
        if len({b.bounds for b in matches}) != len(matches):
            return Hint("同名按钮重叠，请手动选择。")
        return Hint(
            f"有 {len(matches)} 个「{matches[0].name}」，请说编号或方位。",
            choices=matches,
        )


def choose(hint, phrase, buttons):
    """Match against the exact group the user saw, with a fresh UIA snapshot."""
    group = hint.choices
    if not group or _group(text(group[0].name), buttons) != group:
        raise ValueError("按钮已变化，请重新查找。")
    selector = _SELECTOR.fullmatch(text(phrase))
    if not selector:
        return Hint(
            f"没能确定「{phrase[:18]}」指哪个，请说编号或点选下方数字。", choices=group
        )
    number, side = selector.groups()
    pick = None
    if number:
        i = _DIGITS.index(number) if number in _DIGITS else int(number) - 1
        if i < len(group):
            pick = group[i]
    elif side:
        axis = 0 if side in "左右" else 1
        ordered = sorted(group, key=lambda b: b.bounds[axis], reverse=side in "右下")
        # Require separation from every other candidate along the requested axis.
        first = ordered[0]
        if side in "左上":
            separate = all(
                first.bounds[axis + 2] <= b.bounds[axis] for b in ordered[1:]
            )
        else:
            separate = all(
                first.bounds[axis] >= b.bounds[axis + 2] for b in ordered[1:]
            )
        if separate:
            pick = first
    elif len(group) == 2 and hint.button in group:
        pick = group[1 - group.index(hint.button)]
    if not pick:
        return Hint(
            f"不能确定是哪一个，请说 1 到 {len(group)} 之间的编号。", choices=group
        )
    return Hint(
        f"已选 {group.index(pick) + 1} 号「{pick.name}」，可以改选。",
        button=pick,
        choices=group,
    )


def location(hint, buttons, rect):
    """Resolve a local follow-up from fresh UIA data. Never promote a visual point."""
    b = hint.button
    if b is None or not valid_target(b, hint.choices, buttons):
        return Hint("按钮已变化，请重新定位。")
    left, top, right, bottom = rect
    x, y, r, d = b.bounds
    horizontal = (
        "左"
        if x + r < 2 * left + 0.8 * (right - left)
        else "右"
        if x + r > 2 * left + 1.2 * (right - left)
        else ""
    )
    vertical = (
        "上"
        if y + d < 2 * top + 0.8 * (bottom - top)
        else "下"
        if y + d > 2 * top + 1.2 * (bottom - top)
        else ""
    )
    side = horizontal + vertical
    where = side + "方" if side else "中间"
    return Hint(f"{hint.label()}在窗口{where}。", button=b, choices=hint.choices)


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

    def context(self, window):
        if self.last and self.window == window and time.monotonic() < self.expires:
            return self.last
        return None

    def follow(self, window):
        if not self.context(window):
            self.stop()
            return "请先告诉我目标在哪个位置。"
        if self.last.choices and not self.last.button:
            return "请先说按钮编号，例如「第二个」。"
        if not self.last.button:
            return "这是视觉标注，请手动点击。"
        self.pending = self.last.button
        return f"即将点击 {self.last.label()}，请按确认。"

    def take(self, window):
        target = self.pending
        valid = target and self.window == window and time.monotonic() < self.expires
        self.stop()
        return target if valid else None
