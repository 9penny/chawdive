"""Render SAPI to memory. Play and cancel from a single source of PCM."""

import queue
import re
import threading
import time

import numpy as np
from duplex import RATE, AcousticPath
from neural import NeuralVoice, configured_command
from vendor.local_player import AudioPlayer
from vendor.openskydive import echoes

ECHO_TAIL = 0.5


class SapiPCM:
    """Created and used only on the COM speech worker."""

    def __init__(self):
        from comtypes.client import CreateObject

        self._create = CreateObject
        self._voice = CreateObject("SAPI.SpVoice", dynamic=True)
        self._voice.Rate = 1
        self._format = CreateObject("SAPI.SpAudioFormat", dynamic=True)
        self._format.Type = 18  # SAFT16kHz16BitMono

    def __call__(self, message):
        stream = self._create("SAPI.SpMemoryStream", dynamic=True)
        stream.Format = self._format
        self._voice.AllowAudioOutputFormatChangesOnNextSet = False
        self._voice.AudioOutputStream = stream
        self._voice.Speak(message, 16)  # SVSFIsNotXML, synchronous to memory only
        if stream.Format.Type != 18:
            raise RuntimeError("Unsupported SAPI PCM format")
        return (
            np.frombuffer(bytes(stream.GetData()), dtype="<i2").astype("float32")
            / 32768
        )


class Speaker:
    def __init__(self, on_error, *, render=None, player=None):
        self.on_error = on_error
        self.commands = queue.Queue()
        self.thread = None
        self._lock = threading.Lock()
        self._serial = 0
        self._closed = False
        self._render = render
        self.neural = None
        self._player = (
            player if player is not None else AudioPlayer(on_play=self._played)
        )
        self._mic = None
        self._phrase = ""
        self._sounded = ("", 0.0)

    def neural_voice(self, enabled):
        if not enabled:
            voice, self.neural = self.neural, None
            if voice:
                voice.close()
        elif self.neural is None:
            command = configured_command()
            if command:
                self.neural = NeuralVoice(command)

    def attach(self):
        path = AcousticPath()
        self._mic = path
        return path

    def detach(self, path):
        if self._mic is path:
            self._mic = None

    def _played(self, block, rate):
        mic = self._mic
        if mic is not None:
            mic.played(block, rate)
        if self._phrase and np.any(block):
            self._sounded = (self._phrase, time.monotonic())

    def recent(self):
        phrase, at = self._sounded
        return phrase if time.monotonic() - at <= ECHO_TAIL else ""

    def echo(self, phrase, reference=None):
        # Judge against what was playing when speech began, even after a long ASR delay.
        spoken = self.recent() if reference is None else reference
        return bool(spoken and phrase and echoes(phrase, "", [spoken]))

    def say(self, message, *, append=False):
        if not message.strip():
            return
        with self._lock:
            if self._closed:
                return
            if not append:
                self._serial += 1
                self._player.stop()
            if self.thread is None or not self.thread.is_alive():
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()
            self.commands.put((self._serial, message[:320]))

    def stop(self):
        with self._lock:
            self._serial += 1
            self._player.stop()

    def close(self):
        self.neural_voice(False)
        with self._lock:
            self._closed = True
            self._serial += 1
            self._player.stop()
            self.commands.put(None)
        if self.thread:
            self.thread.join(timeout=0.7)

    def _speak(self, serial, message, render):
        for phrase in re.split(r"(?<=[。！？!?；])", message):
            if not phrase.strip():
                continue
            if serial != self._serial:
                return
            neural = self.neural
            samples = neural.render(phrase) if neural else None
            if samples is None and serial == self._serial:
                samples = render(phrase)
            if samples is None:
                return
            if not samples.size:
                continue
            # begin() unmutes the player. Never let late synthesis undo an interruption.
            with self._lock:
                if serial != self._serial:
                    return
                self._phrase = phrase
                self._player.begin()
            self._player.enqueue(samples, RATE)
            self._player.end()
            self._player.drain()

    def _run(self):
        native = self._render is None
        if native:
            import comtypes

            comtypes.CoInitialize()
        render = self._render
        try:
            while True:
                item = self.commands.get()
                if item is None:
                    return
                serial, message = item
                if serial != self._serial:
                    continue
                try:
                    if render is None:
                        render = SapiPCM()
                    self._speak(serial, message, render)
                except Exception:  # noqa: BLE001 - unavailable SAPI/PortAudio must not affect the UI
                    self._player.close()
                    render = self._render
                    if serial == self._serial:
                        self.on_error()
        finally:
            self._player.close()
            if native:
                render = None
                comtypes.CoUninitialize()
