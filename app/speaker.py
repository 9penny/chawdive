"""Optional local speech via the installed Windows SAPI voice."""

import queue
import threading
import time

from core import text


class Speaker:
    def __init__(self, on_error):
        self.on_error = on_error
        self.commands = queue.Queue()
        self.thread = None
        self.last = ""
        self.echo_until = 0

    def say(self, message):
        if self.thread is None or not self.thread.is_alive():
            self.thread = threading.Thread(target=self._run, daemon=True)
            self.thread.start()
        self.commands.put(message[:160])

    def stop(self):
        if self.thread and self.thread.is_alive():
            self.commands.put("")

    def close(self):
        if self.thread:
            self.commands.put(None)
            self.thread.join(timeout=0.5)

    def echo(self, phrase):
        q = text(phrase)
        return len(q) >= 3 and time.monotonic() < self.echo_until and q in self.last

    def _run(self):
        import comtypes
        from comtypes.client import CreateObject

        comtypes.CoInitialize()
        try:
            speaker = CreateObject("SAPI.SpVoice", dynamic=True)
            speaker.Rate = 1
            while True:
                msg = self.commands.get()
                # Drain obsolete commands before speaking. None means shutdown.
                while msg is not None:
                    try:
                        msg = self.commands.get_nowait()
                    except queue.Empty:
                        break
                if msg:
                    self.last = text(msg)
                    self.echo_until = time.monotonic() + len(msg) * 0.4 + 2
                else:
                    self.echo_until = min(self.echo_until, time.monotonic() + 2)
                # SVSFlagsAsync | SVSFPurgeBeforeSpeak | SVSFIsNotXML
                speaker.Speak(msg or "", 19)
                if msg is None:
                    return
        except Exception:  # noqa: BLE001 - SAPI availability depends on the Windows installation
            self.on_error()
        finally:
            comtypes.CoUninitialize()
