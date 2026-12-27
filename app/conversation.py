"""Short-lived text from the active watch. Never store frames or clickable targets."""

import re
from collections import deque


class Dialogue:
    def __init__(self):
        self.turns = deque(maxlen=4)
        self.observation = ""

    def remember(self, question, answer):
        self.turns.append((question[:540], answer[:320]))
        self.observation = ""

    def context(self):
        result = [list(pair) for pair in self.turns]
        if self.observation:
            result.append(["上一次观察到了什么？", self.observation[:320]])
        return result

    def clear(self):
        self.turns.clear()
        self.observation = ""


class Speech:
    """Speak complete clauses only. Final validation supplies the remaining suffix."""

    def __init__(self):
        self.spoken = ""

    def take(self, text, *, final=False):
        if not text.startswith(self.spoken):
            return ""
        tail = text[len(self.spoken) :]
        if not final:
            parts = re.split(r"(?<=[。！？!?；])", tail)
            tail = "".join(parts[:-1])
        self.spoken += tail
        return tail
