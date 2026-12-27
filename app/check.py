"""Exercise a real off-screen test window. Never send input to the active desktop."""

import base64
import ctypes
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import desktop
from core import Session, direct, visual


def run():
    name = "ChawDive-Test-" + uuid.uuid4().hex
    ps = """
    $ProgressPreference='SilentlyContinue'
    Add-Type -AssemblyName System.Windows.Forms
    $f=New-Object Windows.Forms.Form
    $f.Text=$env:CHAW_TEST
    $f.StartPosition='Manual'
    $f.Left=-5000
    $f.Top=-5000
    $f.ShowInTaskbar=$false
    $f.Width=580
    $f.Height=310
    $i=0
    foreach ($t in @('保存','预览','取消')){
        $b=New-Object Windows.Forms.Button
        $b.Text=$t
        $b.Name="Button$i"
        $b.Left=30+170*$i
        $b.Top=130
        $b.Width=140
        $b.Height=50
        $b.Add_Click({[Console]::WriteLine($this.Name)})
        $f.Controls.Add($b)
        $i++
    }
    $f.Add_Shown({[Console]::WriteLine($f.Handle.ToInt64())})
    $timer=New-Object Windows.Forms.Timer
    $timer.Interval=18000
    $timer.Add_Tick({$f.Close()})
    $timer.Start()
    [Windows.Forms.Application]::Run($f)
    """
    p = subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-EncodedCommand",
            base64.b64encode(ps.encode("utf-16le")).decode(),
        ],
        stdout=subprocess.PIPE,
        env=dict(os.environ, CHAW_TEST=name),
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    try:
        h = int(p.stdout.readline())
        w = desktop.identity(h)
        assert w.title == name and w.pid == p.pid
        controls = list(desktop.buttons(w))
        print("isolated window:", [b.name for b, e in controls], flush=True)
        s = Session()
        v = s.begin(w)
        hint = direct("保存按钮在哪里？", [b for b, e in controls])
        assert hint and s.accept(v, w, hint)
        assert not s.pending
        s.follow(w)
        s.stop()
        assert s.take(w) is None
        s.accept(s.begin(w), w, hint)
        s.follow(w)
        b = s.take(w)
        # The fixture is off screen, so test its own InvokePattern only.
        el = next(
            e
            for candidate, e in desktop.buttons(w)
            if candidate == b and e.ProcessId == p.pid
        )
        assert el.GetInvokePattern().Invoke(waitTime=0)
        assert p.stdout.readline().strip() == b"Button0"
        print("UIA stop, reacquire and fixture callback OK", flush=True)
        rect, data = desktop.capture(w)
        print("PrintWindow", rect, len(data), flush=True)
    finally:
        if p.poll() is None:
            if "h" in locals():
                ctypes.windll.user32.PostMessageW(h, 16, 0, 0)
            try:
                p.wait(2)
            except subprocess.TimeoutExpired:
                p.terminate()
    if os.environ.get("CHAWDIVE_VISION") == "1":
        ask(Path(__file__).parent / "fixtures")
    else:
        print("No model configured. Skipping visual checks.")


def ask(lab):
    tasks = json.loads((lab / "tasks.json").read_text(encoding="utf8")) + json.loads(
        (lab / "tasks2.json").read_text(encoding="utf8")
    )
    hits = 0
    from statistics import median

    durations = []
    for i, (file, target, x, y, dx, dy) in enumerate(tasks):
        data = base64.b64encode((lab / (file + ".jpg")).read_bytes()).decode()
        t = time.monotonic()
        print(
            "CHAW "
            + json.dumps(
                {
                    "id": i,
                    "question": target + "在哪里？",
                    "image": data,
                    "automatic": True,
                }
            ),
            flush=True,
        )
        reply = json.loads(sys.stdin.readline())
        dur = time.monotonic() - t
        if "busy" in reply:
            raise RuntimeError(reply["busy"])
        if "error" in reply:
            raise RuntimeError(reply["error"])
        try:
            pt = visual(reply["reply"], 1280, 720).point
        except ValueError:
            pt = None
        hit = bool(pt and abs(pt[0] - x) <= dx and abs(pt[1] - y) <= dy)
        hits += int(hit)
        durations.append(dur)
        print(i + 1, target, pt, hit, round(dur, 3), flush=True)
    print(
        "Visual hints",
        hits,
        "/",
        len(tasks),
        "median",
        round(median(durations), 3),
        flush=True,
    )
