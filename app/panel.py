import ctypes
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import desktop
import voice
from conversation import Speech
from core import MAX_CHOICES, Session, choose, direct, intent, location, text, visual
from live import fingerprint
from live_panel import LiveControls
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from vendor.openskydive import hold

PAUSE_WORDS = {"等一下", "等等", "先等等", "等一等", "稍等", "先等一下", "请等一下"}


class Mark(QWidget):
    """A separate pointer. This window never receives input."""

    def __init__(self):
        super().__init__(
            None,
            Qt.Tool
            | Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.WindowTransparentForInput
            | Qt.WindowDoesNotAcceptFocus,
        )
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setFixedSize(58, 58)
        self.point = None
        self.number = None
        self.selected = False

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.number is not None:
            p.setBrush(QColor("#77edca" if self.selected else "#192332"))
            p.setPen(QPen(QColor("#132433" if self.selected else "#77edca"), 2))
            p.drawEllipse(QPointF(29, 29), 15, 15)
            font = p.font()
            font.setBold(True)
            font.setPixelSize(16)
            p.setFont(font)
            p.setPen(QColor("#132433" if self.selected else "#ffffff"))
            p.drawText(self.rect(), Qt.AlignCenter, str(self.number))
            return
        for radius, width, color in [
            (20, 7, "#95314752"),
            (20, 4, "#63fbd2"),
            (16, 1, "#ffffff"),
        ]:
            p.setPen(QPen(QColor(color), width))
            p.drawEllipse(QPointF(29, 29), radius, radius)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#14ad92"))
        p.drawEllipse(QPointF(29, 29), 4, 4)

    def at(self, point):
        self.point = point
        self.show()
        if QApplication.platformName() == "windows":
            # Win32 reports native pixels, including for monitors with negative origins.
            for _ in range(2):
                r = desktop.wt.RECT()
                hwnd = int(self.winId())
                desktop.u.GetWindowRect(hwnd, ctypes.byref(r))
                x, y = point
                desktop.u.SetWindowPos(
                    hwnd,
                    -1,
                    x - (r.right - r.left) // 2,
                    y - (r.bottom - r.top) // 2,
                    0,
                    0,
                    0x11,
                )


class Picker(QComboBox):
    def showPopup(self):
        self.parent().refresh()
        super().showPopup()


class Panel(QWidget):
    events = Signal(object)

    def __init__(self):
        super().__init__(None, Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setWindowTitle("ChawDive")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(
            min(620, QApplication.primaryScreen().availableGeometry().width() - 16)
        )
        self.marker = Mark()
        self.badges = []
        self.numbers = []
        self.session = Session()
        self.audio_version = None
        self.mic_cancel = None
        self.playback_words = ""
        self.request = None
        self.speech = Speech()
        self.waiting = None
        self.esc = False
        self.last_esc = 0
        self.events.connect(self.receive)
        self.practice = None
        self.setStyleSheet("""
          QWidget{color:#edf3fb;font-family:'Microsoft YaHei UI';font-size:14px}
          QLabel#brand{font-family:'Segoe UI';font-weight:bold;font-size:19px;color:#80f6d0}
          QLineEdit,
    QMenu,QComboBox,QPushButton{border:0;border-radius:9px;padding:7px 11px;background:#2b3748}
          QComboBox{color:#d9e3f1} QComboBox QAbstractItemView{color:white;background:#202c3c;selection-background-color:#345666}
          QLineEdit{background:#101824;min-height:23px;font-size:15px}
          QPushButton:hover{background:#445066}
          QPushButton:checked,QPushButton#go{background:#77edca;color:#092f30;font-weight:bold}
          QPushButton#stop{background:#533337;color:#ffb7ab}
          QPushButton#stop:hover{background:#7f393a}
          QLabel#answer{color:#dce6f4;padding:1px 4px}
        """)
        box = QVBoxLayout(self)
        box.setContentsMargins(15, 12, 15, 12)
        box.setSpacing(10)
        bar = QHBoxLayout()
        box.addLayout(bar)
        title = QLabel("ChawDive")
        title.setObjectName("brand")
        title.setToolTip("拖动标题可移动浮窗")
        title.mousePressEvent = lambda ev: self.windowHandle().startSystemMove()
        bar.addWidget(title)
        self.pick = Picker(self)
        self.pick.setMinimumWidth(100)
        self.pick.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        bar.addWidget(self.pick, 1)
        self.pick.currentIndexChanged.connect(self.reset)
        self.mic = QPushButton("开麦")
        self.channel = 0
        self.mic.setCheckable(True)
        self.mic.setToolTip("右键选择声卡输入声道。切换前请先关麦。")
        self.mic.setContextMenuPolicy(Qt.CustomContextMenu)
        self.mic.customContextMenuRequested.connect(self.input_menu)
        self.mic.toggled.connect(self.audio)
        bar.addWidget(self.mic)
        stop = QPushButton("停止")
        stop.setObjectName("stop")
        stop.clicked.connect(self.halt)
        bar.addWidget(stop)
        close = QPushButton("×")
        close.setToolTip("退出并关闭麦克风")
        close.clicked.connect(self.close)
        bar.addWidget(close)
        row = QHBoxLayout()
        box.addLayout(row)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("问「保存在哪？」再说「帮我点」")
        self.edit.returnPressed.connect(self.send)
        self.edit.textEdited.connect(self.interrupt)
        row.addWidget(self.edit, 1)
        go = QPushButton("发送")
        go.setObjectName("go")
        go.clicked.connect(self.send)
        row.addWidget(go)
        self.live = LiveControls(self, box)
        row = QHBoxLayout()
        box.addLayout(row)
        self.answer = QLabel()
        self.answer.setObjectName("answer")
        self.answer.setTextFormat(Qt.PlainText)
        self.answer.setWordWrap(True)
        row.addWidget(self.answer, 1)
        self.act = QPushButton("帮我点")
        self.act.hide()
        self.act.clicked.connect(self.action)
        row.addWidget(self.act)
        self.choice_bar = QWidget()
        buttons = QHBoxLayout(self.choice_bar)
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(6)
        buttons.addWidget(QLabel("选择编号"))
        for i in range(1, MAX_CHOICES + 1):
            key = QPushButton(str(i))
            key.setFixedSize(35, 32)
            key.setCheckable(True)
            key.setAccessibleName(f"选择 {i} 号按钮")
            key.clicked.connect(lambda checked=False, n=i: self.submit(f"第{n}个"))
            buttons.addWidget(key)
            self.numbers.append(key)
        buttons.addStretch()
        self.choice_bar.hide()
        box.addWidget(self.choice_bar)
        self.refresh()
        self.note(
            "先选窗口。需要看图时会向已配置的模型发送该窗口截图。"
            if os.environ.get("CHAWDIVE_VISION") == "1"
            else "先选窗口。当前仅用本机控件定位，未开启截图。"
        )
        self.adjustSize()
        self.move(
            QApplication.primaryScreen().availableGeometry().center().x()
            - self.width() // 2,
            35,
        )
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(40)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setBrush(QColor("#192332"))
        p.setPen(QPen(QColor("#455568"), 1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 19, 19)

    def note(self, s):
        self.answer.setText(s)
        QTimer.singleShot(0, self.adjustSize)

    def refresh(self):
        old = self.pick.currentData()
        self.pick.blockSignals(True)
        self.pick.clear()
        self.pick.addItem("选择共享窗口", None)
        idx = 0
        for window in desktop.windows():
            self.pick.addItem(window.title[:80], window)
            if old == window:
                idx = self.pick.count() - 1
        self.pick.setCurrentIndex(idx)
        self.pick.blockSignals(False)
        if old and not idx:
            self.reset()

    def hide_targets(self):
        self.act.hide()
        self.marker.hide()
        self.choice_bar.hide()
        for badge in self.badges:
            badge.hide()

    def show_group(self, hint):
        while len(self.badges) < len(hint.choices):
            self.badges.append(Mark())
        for i, key in enumerate(self.numbers):
            key.setVisible(i < len(hint.choices))
            if i < len(hint.choices):
                candidate = hint.choices[i]
                badge = self.badges[i]
                badge.number = i + 1
                badge.selected = candidate == hint.button
                key.setChecked(badge.selected)
                badge.at(desktop.midpoint(candidate))
                badge.update()
        self.choice_bar.show()

    def cancel_image(self, key):
        print("CHAW " + json.dumps({"cancel": key}), flush=True)

    def cancel_manual(self, *, keep_prompt=False):
        if self.request and len(self.request) == 3:
            self.cancel_image(self.request[0])
            if self.live.watch and not keep_prompt:
                self.live.watch.prompt = ""
        self.request = None
        self.speech = Speech()

    def clear_hint(self, *, keep_prompt=False):
        self.cancel_manual(keep_prompt=keep_prompt)
        self.session.stop()
        self.hide_targets()

    def reset(self):
        self.live.close()
        self.audio_version = None
        self.clear_hint()
        self.note(
            "已切换窗口。输入问题或打开麦克风。"
            if self.pick.currentData()
            else "已停止共享。请选择窗口。"
        )

    def interrupt(self, *args):
        self.live.interrupt()
        # A correction invalidates pending work. Keep a completed hint for "it".
        if self.session.pending:
            self.note("已取消待确认的点击。请告诉我新的目标。")
        self.session.version += 1
        self.session.pending = None
        self.cancel_manual()
        self.act.hide()
        self.marker.hide()

    def halt(self):
        self.reset()
        self.note(
            "任务和看屏已停，仍在听。按「关麦」结束收音。"
            if self.mic.isChecked()
            else "任务已停止，待确认动作已清除。"
        )

    def tick(self):
        if QApplication.platformName() == "windows":
            down = bool(desktop.u.GetAsyncKeyState(27) & 0x8000)
            if down and not self.esc:
                now = time.monotonic()
                if now - self.last_esc < 0.85:
                    self.halt()
                self.last_esc = now
            self.esc = down
        if self.waiting and self.request and self.waiting[0] == self.request[0]:
            elapsed = int(time.monotonic() - self.waiting[1])
            if elapsed >= 3 and elapsed != self.waiting[2]:
                self.waiting[2] = elapsed
                self.note(f"等待视觉模型 · {elapsed} 秒。可以直接插话或按「停止」。")
        if self.live.watch:
            self.live.watch.poll(self.events)
        if self.session.last:
            try:
                if (
                    self.rect_at_hint != desktop.bounds(self.session.window)
                    or time.monotonic() >= self.session.expires
                ):
                    self.clear_hint()
                    self.note("窗口已变动或提示已过期，请重新定位。")
            except ValueError:
                self.reset()
        if self.practice and self.practice.poll() is not None:
            self.practice = None

    def input_menu(self, point):
        if self.mic.isChecked():
            self.note("请先关麦，再右键选择输入声道。")
            return
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu{background:#192332;padding:6px} QMenu::item:selected{background:#345666}"
        )
        for i, label in enumerate(("系统单声道", "输入 1 · 左声道", "输入 2 · 右声道")):
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(i == self.channel)
            action.setData(i)
        selected = menu.exec(self.mic.mapToGlobal(point))
        if selected:
            self.channel = selected.data()
            self.note("下次开麦使用" + selected.text() + "。")
        menu.deleteLater()

    def audio(self, on):
        channel = self.channel
        self.live.meter.hide()
        self.live.meter.setValue(0)
        self.live.meter.setToolTip(
            "回声处理后的输入电平 · "
            + ("系统单声道" if not channel else f"输入 {channel}")
        )
        self.live.mic_ready = False
        self.live.sync_duplex()
        self.playback_words = ""
        if self.mic_cancel:
            self.mic_cancel.set()
        self.mic_cancel = None
        self.audio_version = None
        self.live.caption.hide()
        self.live.caption.clear()
        if not on:
            self.mic.setText("开麦")
            self.live.interrupt()
            self.clear_hint()
            self.note("已关麦。持续看屏仍开启。" if self.live.watch else "已关麦。")
            return
        self.mic.setText("关麦")
        self.note("正在启用本地语音，音频留在本机。")
        cancel = threading.Event()
        self.mic_cancel = cancel
        speaker = self.live.speaker
        acoustic = speaker.attach()

        def run():
            def tell(t, s=""):
                if not cancel.is_set():
                    self.events.emit(("audio", cancel, t, s))

            def barge():
                if not cancel.is_set():
                    words = speaker.recent()
                    speaker.stop()
                    tell("start", words)

            try:
                voice.listen(
                    cancel,
                    barge,
                    lambda s: tell("text", s),
                    lambda: tell("ready"),
                    lambda s: tell("partial", s),
                    acoustic=acoustic,
                    channel=channel,
                    on_level=lambda value: tell("level", value),
                )
            except Exception:  # noqa: BLE001 - isolate native driver failures from the GUI
                tell("error")
            finally:
                speaker.detach(acoustic)

        threading.Thread(target=run, daemon=True).start()

    def send(self):
        task = self.edit.text().strip()
        if task:
            self.edit.clear()
            self.submit(task)

    def submit(self, task):
        self.live.interrupt()
        self.cancel_manual()
        command = text(task)
        if command in PAUSE_WORDS:
            self.clear_hint()
            self.note(
                "好的，等你继续。看屏仍开启。"
                if self.live.watch
                else "好的，等你继续。"
            )
            return
        if command in {"结束双工", "关闭双工", "结束对话"}:
            self.live.toggle_duplex(False)
            return
        if command in {
            "关麦",
            "关闭麦克风",
            "关掉麦克风",
            "关掉麦",
            "停止听写",
            "静音麦克风",
            "别听了",
        }:
            self.mic.setChecked(False)
            return
        if command in {"停止朗读", "关闭朗读", "别念了", "不要读了"}:
            self.live.narrate.setChecked(False)
            return
        if command in {
            "关闭看屏",
            "停止看屏",
            "停止共享",
            "取消共享",
            "别看了",
            "不要看了",
            "停止观察",
            "暂停看屏",
            "关闭持续看屏",
            "别看屏幕了",
            "停止跟踪",
        }:
            self.live.toggle_watch(False)
            return
        w = self.pick.currentData()
        watch = self.live.watch
        if command in {"盯进度", "帮我盯进度", "盯着进度", "帮我盯着进度", "跟踪进度"}:
            self.live.toggle_progress(True)
            return
        if (
            watch
            and not watch.local
            and command in {"忘掉刚才的对话", "清空对话", "重新聊"}
        ):
            self.clear_hint()
            watch.dialogue.clear()
            watch.prompt = watch.summary = ""
            self.note("已清空本窗口对话。持续看屏仍开启。")
            return
        previous = self.session.context(w)
        locate = bool(
            previous
            and previous.button
            and command
            in {
                "它在哪",
                "它在哪儿",
                "它在哪里",
                "那它在哪",
                "那它在哪里",
                "在哪边",
                "它在哪边",
                "它在左边还是右边",
                "那它在左边还是右边",
                "左边还是右边",
                "在左边还是右边",
                "上面还是下面",
                "具体在哪",
                "具体在哪里",
                "再指一下",
            }
        )
        kind = intent(task, choosing=bool(previous and previous.choices))
        if kind == "stop":
            self.halt()
            return
        if not w:
            self.note("请先选择一个窗口。")
            return
        if (
            watch
            and watch.local
            and any(word in command for word in ("进度", "百分之", "多少", "现在呢"))
        ):
            self.clear_hint()
            msg = (
                f"当前进度 {watch.percent}%。"
                if watch.percent is not None
                else "暂时没有唯一的可读进度条。"
            )
            self.note(msg)
            self.live.speak(msg)
            return
        if kind == "follow":
            self.ask_confirm()
            return
        self.hide_targets()
        v = self.session.begin(w)
        if kind == "choose" and (not previous or not previous.choices):
            self.request = None
            self.note("请先问一个按钮在哪，再从编号里选择。")
            return
        self.request = (v, w)
        self.note("查找中 · " + task[:70])

        def prepare():
            try:
                rect = desktop.bounds(w)
                if locate:
                    hint = location(previous, [b for b, _ in desktop.buttons(w)], rect)
                    self.events.emit(("hint", v, w, rect, hint))
                    return
                if kind == "choose":
                    try:
                        hint = choose(
                            previous, task, [b for b, _ in desktop.buttons(w)]
                        )
                    except ValueError as exc:
                        self.events.emit(("error", v, str(exc)))
                        return
                    self.events.emit(("hint", v, w, rect, hint))
                    return
                try:
                    hint = direct(task, [b for b, _ in desktop.buttons(w)])
                except Exception:  # noqa: BLE001 - isolate native driver failures from the GUI
                    hint = None
                if hint:
                    self.events.emit(("hint", v, w, rect, hint))
                    return
                if v != self.session.version:
                    return
                if watch and watch.local:
                    self.events.emit(
                        (
                            "error",
                            v,
                            "本机进度模式不截图。可按名称找按钮，或改用持续看屏。",
                        )
                    )
                    return
                if os.environ.get("CHAWDIVE_VISION") != "1":
                    self.events.emit(
                        ("error", v, "未找到唯一匹配的按钮。可配置视觉模型获取指引。")
                    )
                    return
                if watch:
                    rect, im = desktop.window_image(w)
                    data, signature = desktop.jpeg(im), fingerprint(im)
                else:
                    rect, data = desktop.capture(w)
                    signature = None
                if v == self.session.version:
                    self.events.emit(("image", v, w, rect, task, data, signature))
            except Exception:  # noqa: BLE001 - isolate native driver failures from the GUI
                self.events.emit(("error", v, "无法读取目标窗口，请将它还原后重试。"))

        desktop.worker(prepare)

    def ask_confirm(self):
        w = self.pick.currentData()
        if not self.session.last:
            self.interrupt()
        self.note(self.session.follow(w))
        if self.session.pending:
            self.act.setText("确认点击")
            self.act.show()
            if not self.session.last.choices:
                self.marker.at(desktop.midpoint(self.session.pending))
        else:
            self.act.hide()
            if not self.session.last:
                self.hide_targets()

    def action(self):
        if not self.session.pending:
            self.ask_confirm()
            return
        w = self.pick.currentData()
        choices = self.session.last.choices
        label = self.session.last.label()
        expires = self.session.expires
        b = self.session.take(w)
        self.hide_targets()
        if not b:
            self.note("已失效，请重新定位。")
            return
        v = self.session.version
        self.note("重新核对按钮…")

        def execute():
            try:
                desktop.invoke(
                    w,
                    b,
                    lambda: v == self.session.version and time.monotonic() < expires,
                    choices,
                )
                msg = f"已请求应用点击{label}，请核对结果。"
            except ValueError as e:
                msg = str(e)
            except Exception:  # noqa: BLE001 - isolate native driver failures from the GUI
                msg = "该控件不能安全调用，请手动点击。"
            self.events.emit(("status", v, msg))

        desktop.worker(execute)

    def send_image(self, key, question, image):
        watch = self.live.watch
        history = watch.dialogue.context() if watch and not watch.local else []
        request = {
            "id": key,
            "question": question,
            "image": image,
            "history": history,
            "automatic": isinstance(key, str),
        }
        print("CHAW " + json.dumps(request), flush=True)

    def read_reply(self, message, final=False):
        if self.live.narrate.isChecked():
            phrase = self.speech.take(message, final=final)
            if phrase.strip():
                self.live.speaker.say(phrase, append=True)

    def receive(self, event):
        kind, v, *data = event
        if kind == "progress":
            self.live.update_progress(v, data[0])
            return
        if kind == "frame":
            self.live.frame(v, data[0])
            return
        if kind == "speech-error":
            self.live.narrate.setChecked(False)
            self.note("朗读不可用，请检查 Windows 语音包和默认播放设备。")
            return
        if isinstance(v, str) and v.startswith("live-"):
            self.live.response(v, kind, data[0])
            return
        if kind == "audio":
            if v != self.mic_cancel:
                return
            t, s = data
            if t == "level":
                self.live.level(s)
            elif t == "start":
                self.playback_words = s
                self.interrupt()
                self.audio_version = self.session.version
                self.live.caption.setText("正在听…")
                self.live.caption.show()
                self.note("说完后我再处理。")
            elif t == "partial" and self.audio_version == self.session.version:
                self.live.caption.setText("听写中  " + s[-88:])
                self.adjustSize()
            elif t == "ready":
                self.live.meter.show()
                self.live.mic_ready = True
                self.live.sync_duplex()
                self.note(
                    "已开启本地双工。可以随时插话，按「双工中」结束。"
                    if self.live.duplex.isChecked()
                    else "正在本机听写。说「停」会停止当前任务。"
                )
            elif t == "text":
                if self.audio_version == self.session.version or intent(s) == "stop":
                    self.live.caption.setText("你说  " + s[-88:])
                    if intent(s) == "stop" or text(s) in PAUSE_WORDS:
                        self.submit(s)
                    elif hold(s):
                        self.halt()
                    elif not s or self.live.speaker.echo(s, self.playback_words):
                        self.live.caption.clear()
                        self.live.caption.hide()
                        self.note("未接收新指令。")
                    else:
                        self.submit(s)
                self.playback_words = ""
                self.audio_version = None
            elif t == "error":
                if self.live.duplex.isChecked():
                    self.live.narrate.setChecked(False)
                self.mic.setChecked(False)
                self.note("语音不可用，请检查麦克风和模型。右键「开麦」可选声道。")
            return
        if kind in ("part", "reply"):
            if not self.request or v != self.session.version or len(self.request) != 3:
                return
            _, w, rect = self.request
            self.waiting = None
            if kind == "part":
                try:
                    if self.pick.currentData() != w or desktop.bounds(w) != rect:
                        self.reset()
                        return
                except ValueError:
                    self.reset()
                    return
                self.note(data[0] + " ▍")
                self.read_reply(data[0])
                return
            try:
                hint = visual(data[0], rect[2] - rect[0], rect[3] - rect[1])
            except (TypeError, ValueError):
                self.live.speaker.stop()
                self.request = None
                self.note("没有可靠的指引，请描述得更具体一些。")
                return
            self.receive(("hint", v, w, rect, hint))
            return
        if v != self.session.version:
            return
        if kind in ("status", "error", "busy"):
            self.live.speaker.stop()
            retry = kind == "busy" and self.request and len(self.request) == 3
            self.request = None
            if retry and self.live.watch and not self.live.watch.local:
                self.live.retry(self.live.watch)
                return
            self.note(data[0])
            return
        w, rect, *args = data
        try:
            if w != self.pick.currentData() or desktop.bounds(w) != rect:
                raise ValueError
        except ValueError:
            self.reset()
            return
        if kind == "image":
            self.request = (v, w, rect)
            self.waiting = [v, time.monotonic(), 0]
            self.note("正在分析选定窗口 · " + args[0][:55])
            watch = self.live.watch
            if watch:
                watch.prompt = args[0][:540]
                watch.scene.failures = 0
                watch.scene.sample(rect, args[2], time.monotonic())
                watch.scene.interrupt()
                watch.manual_revision = watch.scene.revision
            self.send_image(v, args[0], args[1])
            return
        from_image = self.request and len(self.request) == 3
        self.request = None
        hint = args[0]
        if not self.session.accept(v, w, hint):
            return
        self.rect_at_hint = rect
        if hint.choices:
            self.show_group(hint)
        if hint.button:
            if not hint.choices:
                self.marker.at(desktop.midpoint(hint.button))
            self.act.setText("帮我点")
            self.act.show()
        elif hint.point:
            self.marker.at((rect[0] + hint.point[0], rect[1] + hint.point[1]))
        if self.live.watch:
            if from_image:
                watch = self.live.watch
                watch.dialogue.remember(watch.prompt, hint.message)
            if hint.choices or hint.button:
                self.live.watch.prompt = ""
            self.live.watch.summary = hint.message
        self.note(hint.message + (" · 仅指引" if hint.point else ""))
        if from_image:
            self.read_reply(hint.message, final=True)
        else:
            self.live.speak(hint.message)

    def closeEvent(self, event):
        self.timer.stop()
        self.live.close()
        self.live.speaker.close()
        self.session.stop()
        if self.mic_cancel:
            self.mic_cancel.set()
        self.marker.close()
        for badge in self.badges:
            badge.close()
        if self.practice and self.practice.poll() is None:
            for w in desktop.windows():
                if w.pid == self.practice_pid:
                    desktop.u.PostMessageW(w.handle, 16, 0, 0)
            self.practice.stdin.close()
        event.accept()
        QApplication.instance().quit()


def practice():
    dialog = QWidget()
    dialog.setWindowTitle("ChawDive · 练习窗口")
    dialog.setStyleSheet(
        'QWidget{background:#f3f7f7;color:#1e3d47;font:17px "Microsoft YaHei UI"} QPushButton{background:#126a62;color:white;padding:9px 30px;border-radius:9px}'
    )
    box = QVBoxLayout(dialog)
    box.setContentsMargins(30, 30, 30, 30)
    box.setSpacing(24)
    box.addWidget(QLabel("试一试　「保存按钮在哪？」 → 「帮我点」 → 确认点击"))
    status = QLabel("练习只更新这行文字，不读写文件。")
    row = QHBoxLayout()
    for label in ("预览", "保存", "取消"):
        b = QPushButton(label)
        b.setAccessibleName(label)

        def got(_checked=False, n=label):
            status.setText("收到点击 · " + n)
            if "--integration" in sys.argv:
                dialog.setWindowTitle("练习回调 · " + n)

        b.clicked.connect(got)
        row.addWidget(b)
    box.addLayout(row)
    box.addWidget(QLabel("同名按钮　「查看在哪？」 → 「右边那个」 → 「换左边的」"))
    pair = QHBoxLayout()
    for side, title in (("左侧", "文稿 A"), ("右侧", "文稿 B")):
        pair.addWidget(QLabel(title))
        choice = QPushButton("查看")
        choice.setAccessibleName("查看")

        def selected(_checked=False, which=side):
            status.setText(f"收到点击 · {which}查看")
            if "--integration" in sys.argv:
                dialog.setWindowTitle(f"练习回调 · {which}查看")

        choice.clicked.connect(selected)
        pair.addWidget(choice)
    box.addLayout(pair)
    box.addWidget(status)
    if "--integration" not in sys.argv:
        row = QHBoxLayout()
        progress = QProgressBar()
        progress.setTextVisible(False)
        progress.setFixedHeight(18)
        progress.setStyleSheet(
            "QProgressBar{background:#dae5e8;border:0;border-radius:7px} QProgressBar::chunk{background:#e85226;border-radius:7px}"
        )
        label = QLabel()

        def update_progress(value):
            progress.setValue(value)
            label.setText(f"导出进度  {value}%")

        update_progress(20)
        advance = QPushButton("模拟导出")
        advance.setObjectName("advance")
        animation = QTimer(dialog)

        def step():
            update_progress(progress.value() + 5)
            if progress.value() >= 80:
                animation.stop()

        def animate():
            if progress.value() >= 80:
                update_progress(20)
            else:
                animation.start(90)

        animation.timeout.connect(step)
        advance.clicked.connect(animate)
        row.addWidget(label)
        row.addWidget(progress, 1)
        row.addWidget(advance)
        box.addLayout(row)
    if "--live-check" in sys.argv:
        dialog.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        QTimer.singleShot(65000, dialog.close)
    if "--integration" in sys.argv:
        dialog.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        QTimer.singleShot(30000, dialog.close)
    dialog.show()
    return dialog


def run():
    app = QApplication(sys.argv)
    if app.platformName() == "offscreen":
        from PySide6.QtGui import QFontDatabase

        for font in ("msyh.ttc", "msyhbd.ttc", "segoeui.ttf", "segoeuib.ttf"):
            QFontDatabase.addApplicationFont(
                str(Path(os.environ["WINDIR"]) / "Fonts" / font)
            )
    app.setQuitOnLastWindowClosed("--sample" in sys.argv)
    if "--sample" in sys.argv:
        dialog = practice()
        print(os.getpid(), flush=True)
        gone = threading.Event()
        simulate = threading.Event()

        def watch_owner():
            try:
                while os.read(sys.stdin.fileno(), 1) == b"+":
                    simulate.set()
            finally:
                gone.set()

        threading.Thread(target=watch_owner, daemon=True).start()
        owner_check = QTimer(dialog)

        def check_owner():
            if gone.is_set():
                app.quit()
            elif simulate.is_set() and "--live-check" in sys.argv:
                simulate.clear()
                dialog.findChild(QPushButton, "advance").click()

        owner_check.timeout.connect(check_owner)
        owner_check.start(400)
        return app.exec()
    p = Panel()
    if "--choice-voice-check" in sys.argv:
        from speechcheck import choice_phrases
        from uitest import test

        return test(app, p, choice_phrases())
    if "--ui-check" in sys.argv:
        from uitest import test

        return test(app, p)

    def answers():
        stream = os.fdopen(os.dup(sys.stdin.fileno()), "rb", buffering=0)
        for line in stream:
            try:
                obj = json.loads(line)
                for kind in ("part", "reply", "busy", "error"):
                    if kind in obj:
                        p.events.emit((kind, obj["id"], obj[kind]))
                        break
            except (KeyError, ValueError):
                continue

    threading.Thread(target=answers, daemon=True).start()
    p.show()
    testing = "--integration" in sys.argv
    watching = any(
        flag in sys.argv
        for flag in ("--live-check", "--live-model-check", "--progress-check")
    )
    if "--practice" in sys.argv or testing or watching:
        p.practice = subprocess.Popen(
            [
                sys.executable,
                "-X",
                "utf8",
                str(Path(__file__).resolve().with_name("main.py")),
                "--sample",
            ]
            + (["--integration"] if testing else ["--live-check"] if watching else []),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        )
        p.practice_pid = int(p.practice.stdout.readline())

        def attach():
            if p.practice is None:
                return
            p.refresh()
            for i in range(1, p.pick.count()):
                if p.pick.itemData(i).pid == p.practice_pid:
                    p.pick.setCurrentIndex(i)
                    if watching:
                        from livecheck import exercise

                        exercise(app, p, p.pick.currentData())
                        return
                    if testing:
                        from integration import exercise

                        exercise(app, p, p.pick.currentData())
                    p.note("练习窗口已连接。输入「保存在哪？」或打开麦克风。")
                    return
            if p.practice and p.practice.poll() is None:
                QTimer.singleShot(450, attach)

        QTimer.singleShot(500, attach)
        if watching:
            QTimer.singleShot(60000, lambda: app.exit(39))
        if testing:
            QTimer.singleShot(28000, lambda: app.exit(3))
    code = app.exec()
    p.close()
    return code
