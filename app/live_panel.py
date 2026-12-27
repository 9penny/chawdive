"""Controls for optional ongoing observation, independent from click approval."""

import math
import os
import time

import desktop
from core import visual
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
)
from speaker import Speaker
from watch import Watch


class LiveControls:
    def __init__(self, panel, layout):
        self.p = panel
        self.watch = None
        self.speaker = Speaker(lambda: panel.events.emit(("speech-error", None)))
        row = QHBoxLayout()
        layout.addLayout(row)
        self.toggle = QPushButton("持续看屏")
        self.toggle.setCheckable(True)
        self.toggle.setEnabled(os.environ.get("CHAWDIVE_VISION") == "1")
        self.toggle.setToolTip(
            "画面变化后向视觉模型发送选定窗口截图"
            if self.toggle.isEnabled()
            else "请先配置视觉模型"
        )
        self.toggle.clicked.connect(self.toggle_watch)
        row.addWidget(self.toggle)
        self.progress = QPushButton("盯进度")
        self.progress.setToolTip("仅读取选定窗口的进度条，期间不截图，不调用视觉模型")
        self.progress.setCheckable(True)
        self.progress.clicked.connect(self.toggle_progress)
        row.addWidget(self.progress)
        self.narrate = QPushButton("朗读")
        self.narrate.setToolTip(
            "本地朗读。可配置 WSL 神经语音，预热或不可用时使用 Windows 语音。"
        )
        self.narrate.setCheckable(True)
        self.narrate.toggled.connect(self.toggle_speech)
        row.addWidget(self.narrate)
        self.duplex = QPushButton("双工对话")
        self.duplex.setCheckable(True)
        self.duplex.setToolTip(
            "同时开启本地听写和朗读，说话可以打断播放。再次点击两者都关闭。"
        )
        self.duplex.clicked.connect(self.toggle_duplex)
        self.mic_ready = False
        row.addWidget(self.duplex)
        self.status = QLabel("按需指引")
        self.status.setTextFormat(Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setMinimumWidth(75)
        self.status.setStyleSheet("color:#a4bdd1;font-size:13px")
        row.addWidget(self.status, 1, Qt.AlignRight)
        self.meter = QProgressBar()
        self.meter.setRange(0, 60)
        self.meter.setFixedHeight(5)
        self.meter.setTextVisible(False)
        self.meter.setStyleSheet(
            "QProgressBar{background:#344050;border:0;border-radius:2px} QProgressBar::chunk{background:#77edca;border-radius:2px}"
        )
        self.meter.hide()
        layout.addWidget(self.meter)
        self.caption = QLabel()
        self.caption.setTextFormat(Qt.PlainText)
        self.caption.setStyleSheet(
            "background:#101824;color:#80f6d0;border-radius:8px;padding:7px 9px"
        )
        self.caption.setWordWrap(True)
        self.caption.hide()
        layout.addWidget(self.caption)

    def level(self, rms):
        value = min(60, max(0, round(60 + 20 * math.log10(max(1e-6, rms)))))
        self.meter.setValue(max(value, self.meter.value() - 8))

    def toggle_duplex(self, enabled):
        self.narrate.setChecked(enabled)
        self.p.mic.setChecked(enabled)
        self.sync_duplex()

    def sync_duplex(self):
        active = self.p.mic.isChecked() and self.narrate.isChecked()
        self.duplex.setChecked(active)
        self.duplex.setText(
            ("双工中" if self.mic_ready else "启动中") if active else "双工对话"
        )

    def toggle_speech(self, enabled):
        self.sync_duplex()
        self.narrate.setText("关闭朗读" if enabled else "朗读")
        if not enabled:
            self.speaker.stop()
        self.speaker.neural_voice(enabled)

    def speak(self, message):
        if self.narrate.isChecked() and message:
            self.speaker.say(message)

    def toggle_progress(self, enabled):
        window = self.p.pick.currentData()
        if not enabled:
            self.p.reset()
            self.p.note("已停止跟踪进度。")
        elif not window:
            self.progress.setChecked(False)
            self.p.note("请先选择含进度条的窗口。")
        else:
            self.p.reset()
            self.progress.setText("停止跟踪")
            self.progress.setChecked(True)
            self.watch = Watch(window, local=True)
            self.status.setText("本机 · 不截图")
            self.p.note("正在查找进度条…")

    def update_progress(self, watch, value):
        if self.watch is not watch:
            return
        watch.reading = False
        if desktop.identity(watch.window.handle) != watch.window:
            self.unavailable("窗口已关闭、最小化或改名。")
            return
        watch.percent = value
        self.status.setText(
            f"本机 · 进度 {value}%" if value is not None else "本机 · 未找到唯一进度条"
        )
        if (
            self.p.audio_version is not None
            or self.p.session.last
            or self.p.request
            or self.p.edit.text()
        ):
            return
        if value is None:
            if watch.last_message != "missing":
                self.p.note("未找到唯一的可读进度条，将继续等待。")
                watch.last_message = "missing"
            return
        msg = f"当前进度 {value}%。"
        if watch.last_message != msg:
            self.p.note(msg)
            watch.last_message = msg
        now = time.monotonic()
        if value != watch.announced and (value == 100 or now - watch.last_spoken >= 3):
            self.speak(msg)
            watch.announced = value
            watch.last_spoken = now

    def toggle_watch(self, enabled):
        if not enabled:
            self.p.reset()
            self.p.note("持续看屏已关闭。提问时仍可按需看图。")
            return
        window = self.p.pick.currentData()
        if not window:
            self.toggle.setChecked(False)
            self.p.note("请先选择要持续观察的窗口。")
            return
        dialog = QMessageBox(self.p)
        dialog.setStyleSheet(
            "QMessageBox,QLabel{background:#1b2739;color:#ffffff} QPushButton{padding:6px 18px}"
        )
        dialog.setTextFormat(Qt.PlainText)
        dialog.setWindowTitle("持续看屏")
        dialog.setText("持续观察「" + window.title[:60] + "」？")
        dialog.setInformativeText(
            "启用后会持续读取该窗口，首次画面和明显变化后的截图会连同最近 4 轮看图问答及上次观察摘要发给已配置的模型，可能产生费用。说“清空对话”可忘掉上下文。请避开敏感窗口。点击「停止」或切换窗口即可结束。"
        )
        dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        dialog.setDefaultButton(QMessageBox.No)
        if (
            dialog.exec() == QMessageBox.Yes
            and self.toggle.isChecked()
            and window == self.p.pick.currentData()
        ):
            self.start(window)
        else:
            self.toggle.setChecked(False)

    def start(self, window):
        self.p.reset()
        self.watch = Watch(window)
        self.toggle.setChecked(True)
        self.toggle.setText("关闭看屏")
        self.status.setText("看屏中 · 等待画面稳定")
        self.p.note("正在观察所选窗口。可以提问，我会在画面变化后继续跟进。")

    def cancel_pending(self):
        if self.watch and self.watch.scene.pending:
            scene = self.watch.scene
            self.p.cancel_image(scene.pending[0])
            scene.pending = None

    def close(self):
        self.cancel_pending()
        if self.watch:
            self.watch.stop()
        self.watch = None
        self.toggle.setChecked(False)
        self.toggle.setText("持续看屏")
        self.progress.setChecked(False)
        self.progress.setText("盯进度")
        self.caption.hide()
        self.caption.clear()
        self.status.setText("按需指引")
        self.speaker.stop()

    def interrupt(self):
        self.cancel_pending()
        self.speaker.stop()
        if self.watch:
            self.watch.scene.interrupt()
            if not self.watch.local:
                self.watch.last_message = ""

    def unavailable(self, reason):
        self.p.reset()
        self.p.note("已停止观察。" + reason)

    def frame(self, watch, frame):
        if watch is not self.watch:
            return
        watch.reading = False
        p = self.p
        if (
            not frame
            or p.pick.currentData() != watch.window
            or desktop.identity(watch.window.handle) != watch.window
        ):
            self.unavailable("请检查目标窗口是否已关闭、最小化或改名。")
            return
        now = time.monotonic()
        scene = watch.scene
        changed = scene.sample(frame.rect, frame.signature, now)
        if changed:
            self.cancel_pending()
            if watch.last_message:
                self.speaker.stop()
                p.marker.hide()
                watch.last_message = ""
            # A stale visual location cannot survive a new frame.
            if p.session.last and not (p.session.last.button or p.session.last.choices):
                self.speaker.stop()
                p.clear_hint()
            if (
                p.request
                and len(p.request) == 3
                and watch.manual_revision != scene.revision
            ):
                self.speaker.stop()
                p.clear_hint(keep_prompt=True)
                p.note("画面已变化，正在重新定位…")
        if (
            p.audio_version is not None
            or p.edit.text().strip()
            or p.request
            or p.session.last
        ):
            self.status.setText("看屏中 · 优先处理你的指令")
            return
        if scene.pending:
            self.status.setText("看屏中 · 正在分析")
            return
        if not scene.ready(now):
            state = "已同步" if scene.revision == scene.sent else "等待画面稳定"
            if scene.failures:
                state = (
                    "等待画面更新"
                    if scene.failures > 2
                    else f"等待重试 {scene.failures}/2"
                )
            self.status.setText(f"看屏中 · {state} · {watch.count} 次自动分析")
            return
        key = watch.issue(now)
        self.status.setText("看屏中 · 正在分析")
        p.send_image(key, watch.question(), desktop.jpeg(frame.image))

    def retry(self, watch):
        if watch.scene.retry(time.monotonic()):
            self.p.note("视觉服务正忙，稍后会用最新画面重试。你可以继续提问。")
        else:
            self.p.note("视觉暂不可用。画面变化或再次提问时会继续。")

    def response(self, key, kind, data):
        watch = self.watch
        if not watch or not watch.scene.finish(key):
            return
        rect = watch.scene.rect
        if kind == "busy":
            self.retry(watch)
            return
        if kind == "error":
            self.unavailable(data)
            return
        try:
            if desktop.bounds(watch.window) != rect:
                return
            hint = visual(data, rect[2] - rect[0], rect[3] - rect[1])
        except (ValueError, TypeError):
            self.unavailable("未能核对视觉回复，请重新开启。")
            return
        p = self.p
        if (
            p.request
            or p.audio_version is not None
            or p.edit.text().strip()
            or p.session.last
        ):
            return
        p.marker.hide()
        if hint.point and watch.prompt:
            p.marker.at((rect[0] + hint.point[0], rect[1] + hint.point[1]))
        p.note(hint.message)
        if watch.summary != hint.message:
            self.speak(hint.message)
        watch.scene.failures = 0
        watch.dialogue.observation = hint.message
        watch.summary = watch.last_message = hint.message
