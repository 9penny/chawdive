# SPDX-License-Identifier: Apache-2.0
# Adapted from https://github.com/ThinkFlowLab/openSkydive/blob/65662bcb0bad9000170c051b13e02ec7bddb2e08/bridge/openskydive_bridge/voice_decide.py
# Changes by ChawDive contributors: extract short hold and echo matching, omit unrelated voice intents.
# See LICENSE and NOTICE at the repository root.

from __future__ import annotations

import functools
import re
import unicodedata
from collections.abc import Callable, Iterable

HOLD = ("停", "等一下", "暂停", "stop", "wait", "hold on", "pause")
HOLD_MAX_SYLLABLES = 4  # "停一下", "请暂停": a hold; "停车场在哪里": a sentence
_CJK = re.compile(
    r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]"
)  # kana, Han, hangul: a syllable each
_EN = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)?")


def syllables(text: str) -> int:
    """Syllables, roughly: one per CJK character, one per other word."""
    text = unicodedata.normalize("NFKC", text).casefold()
    return len(_CJK.findall(text)) + len(_EN.findall(_CJK.sub(" ", text)))


def hold(text: str) -> bool:
    """Whether a short sentence (at most ``HOLD_MAX_SYLLABLES``) has a ``HOLD`` word in it: Chinese anywhere in it,
    English as whole words."""
    text = unicodedata.normalize("NFKC", text).casefold().replace("’", "'")
    if not text.strip() or syllables(text) > HOLD_MAX_SYLLABLES:
        return False
    cjk = "".join(_CJK.findall(text))
    en = " " + " ".join(_EN.findall(_CJK.sub(" ", text))) + " "
    return any(
        (word in cjk) if _CJK.search(word) else (f" {word} " in en) for word in HOLD
    )


def _plain(text: str) -> str:
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", text).casefold())


@functools.cache
def _simplified() -> Callable[[str], str]:
    """Traditional Chinese characters as simplified ones (OpenCC, Apache-2.0), for comparing only: one transcriber
    writes "繼續" where the ear quotes "继续" (GPT Realtime, live, 2026-12-22). The live and dev extras install it,
    and a bundled runtime that cannot load it fails its check (scripts/check_runtime.py). Should it still be missing,
    the words are compared as written: a resume or an answer in mixed characters is then refused, never granted."""
    try:
        import opencc

        return opencc.OpenCC("t2s").convert
    except Exception:  # noqa: BLE001 - not installed, or its tables missing: compare as written, as before
        return lambda text: text


def _same_script(text: str) -> str:
    return _simplified()(_plain(text))


def _near_part(heard: str, said: str) -> tuple[int, int]:
    """``heard`` against the stretch of ``said`` it matches best: the edits (a character changed, added or left out)
    and the most of them in a row on that match."""
    if not said:
        return len(heard), len(heard)
    # Each cell: (edits, most in a row so far, in a row now) for heard[:i] ending at said[:j]; any start in said.
    row = [(0, 0, 0)] * (len(said) + 1)
    for i, h in enumerate(heard, 1):
        new = [(i, i, i)]
        for j, s in enumerate(said, 1):
            diag, up, left = row[j - 1], row[j], new[j - 1]
            same = h == s
            options = [
                (
                    diag[0] + (not same),
                    diag[1] if same else max(diag[1], diag[2] + 1),
                    0 if same else diag[2] + 1,
                ),
                (up[0] + 1, max(up[1], up[2] + 1), up[2] + 1),
                (left[0] + 1, max(left[1], left[2] + 1), left[2] + 1),
            ]
            new.append(min(options))
        row = new
    return min((cell[0], cell[1]) for cell in row)


def echoes(heard: str, local: str, app_said: Iterable[str]) -> bool:
    """Whether a sentence is the app's own voice coming back through the microphone: what the ear transcribed of it,
    or what this computer's spotter heard of it, is a stretch of what the app itself just said (its replies' own
    transcript), ignoring case, spaces, punctuation and traditional or simplified characters. No word list and no
    model: the user's decision (2026-12-22), echo is told by its content, not by when it is said.

    An echo comes back misheard by a character or two ("名字和位置" for "名字或位置", "題目上點選" for "屏幕上点选";
    GPT Realtime, live, 2026-12-22): from 4 characters on, up to a third may differ, never 3 in a row. The user's own
    words over the app's voice differ in 3 or more in a row ("红色那个，请直接说出名字或位置" is the user's), and a
    shorter sentence must be the app's words exactly ("那一个" after "哪一个？" is the user's)."""
    said = [s for s in (_same_script(t) for t in app_said) if s]
    for words in {_same_script(heard), _same_script(local)} - {""}:
        for s in said:
            if words in s:
                return True
            if len(words) >= 4:
                edits, in_a_row = _near_part(words, s)
                if edits <= len(words) // 3 and in_a_row <= 2:
                    return True
    return False
