import ctypes
import sys

ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
if "--duplex-check" in sys.argv:
    from duplexcheck import run

    run()
elif "--realtime-check" in sys.argv:
    from speechcheck import realtime

    realtime()
elif "--voice-check" in sys.argv:
    from speechcheck import run

    run()
elif "--check" in sys.argv:
    from check import run

    run()
else:
    import os

    if "--ui-check" in sys.argv or "--choice-voice-check" in sys.argv:
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from panel import run

    sys.exit(run())
