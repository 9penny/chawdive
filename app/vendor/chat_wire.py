# SPDX-License-Identifier: Apache-2.0
# Adapted from openSkydive bridge/openskydive_bridge/chat_wire.py at
# https://github.com/ThinkFlowLab/openSkydive/tree/65662bcb0bad9000170c051b13e02ec7bddb2e08
# ChawDive contributors: synchronous SSE, text only, bounded JSON reply previews.
import json
import re

_REPLY = re.compile(r'^\s*(?:```(?:json)?\s*)?\{\s*"reply"\s*:\s*"')
_FRAGMENT = re.compile(r'(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*')


def preview(raw):
    """Only show the initial JSON reply string, never coordinates or tool arguments."""
    start = _REPLY.match(raw)
    if not start:
        return ""
    fragment = _FRAGMENT.match(raw, start.end())[0]
    return json.loads('"' + fragment + '"').encode("utf8", "ignore").decode()[:320]


def read_stream(lines, emit):
    # Split at byte LF only, never U+2028 inside a reply. Adapted from _events and _delta.
    raw = last = ""
    done = False
    for line in lines:
        if not line.startswith(b"data:"):
            continue
        data = line.removeprefix(b"data:").strip()
        if data == b"[DONE]":
            done = True
            break
        event = json.loads(data)
        if "error" in event:
            raise RuntimeError("stream failed")
        for choice in event.get("choices") or []:
            if choice.get("index", 0) != 0:
                continue
            delta = choice.get("delta") or {}
            raw += delta.get("content") or ""
            if len(raw) > 8192:
                raise ValueError("response too large")
            if choice.get("finish_reason") == "stop":
                done = True
            part = preview(raw)
            if part and part != last:
                emit(part)
                last = part
    if not done or not raw:
        raise ValueError("incomplete stream")
    return raw
