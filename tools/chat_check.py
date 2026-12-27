"""Exercise the configured vision service with two repository fixtures, no desktop."""

import base64
import json
import time
from pathlib import Path

from app.core import visual


def run(job_type):
    history = []
    fixtures = Path(__file__).resolve().parents[1] / "app/fixtures"
    targets = json.loads((fixtures / "tasks.json").read_text(encoding="utf8"))
    for index, question in enumerate(
        ("保存按钮是什么颜色？请指向它。", "那它现在在左边还是右边？请指向它。")
    ):
        image = base64.b64encode(
            (fixtures / f"simple{index}.jpg").read_bytes()
        ).decode()
        messages = []

        def receive(_, msg, items=messages):
            items.append((time.monotonic(), msg))

        job = job_type(
            {"id": index, "image": image, "question": question, "history": history},
            receive,
        )
        started = time.monotonic()
        job.run()
        end, result = messages[-1]
        print(
            f"Turn {index + 1}: first {messages[0][0] - started:.2f}s, total {end - started:.2f}s"
        )
        if "reply" not in result:
            raise SystemExit("Vision unavailable: check model configuration and load")
        hint = visual(result["reply"], 1280, 720)
        _, _, x, y, dx, dy = targets[index]
        print(hint.message, hint.point)
        if (
            not hint.point
            or abs(hint.point[0] - x) > dx
            or abs(hint.point[1] - y) > dy
            or (index == 1 and "左" not in hint.message)
        ):
            raise SystemExit("Expected the target to move from right to left")
        history.append([question, hint.message])
    print("Chat PASS: two frames, one follow-up")
