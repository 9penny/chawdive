"""Change detection for a single opt-in window. Retain no full-size frame history."""

from PIL import Image, ImageChops

SIZE = (96, 54)
SETTLE = 0.45
INTERVAL = 3.0


def fingerprint(image):
    return image.convert("RGB").resize(SIZE, Image.Resampling.BOX).tobytes()


def changed(a, b):
    if a == b:
        return False
    dif = ImageChops.difference(
        Image.frombytes("RGB", SIZE, a), Image.frombytes("RGB", SIZE, b)
    )
    # About 0.25% of the thumbnail, ignoring compression noise and a blinking caret.
    red, green, blue = dif.split()
    peak = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return sum(peak.histogram()[22:]) >= 14


class Scene:
    """One automatic request at a time. Only the current revision may produce an answer."""

    def __init__(self):
        self.rect = None
        self.signature = None
        self.revision = 0
        self.sent = 0
        self.pending = None
        self.changed_at = 0
        self.next_send = 0
        self.failures = 0

    def sample(self, rect, signature, now):
        if rect != self.rect or changed(self.signature, signature):
            self.rect = rect
            self.signature = signature
            self.revision += 1
            self.changed_at = now
            self.failures = 0
            return True
        return False

    def ready(self, now):
        return (
            self.pending is None
            and self.sent != self.revision
            and now >= max(self.changed_at + SETTLE, self.next_send)
        )

    def send(self, key, now):
        self.pending = (key, self.revision)
        self.sent = self.revision
        self.next_send = now + INTERVAL

    def finish(self, key):
        if self.pending is None or self.pending[0] != key:
            return False
        _, rev = self.pending
        self.pending = None
        return rev == self.revision

    def retry(self, now):
        # Leave this revision unsent. The next poll supplies a fresh frame.
        self.failures += 1
        if self.failures > 2:
            return False
        self.next_send = max(self.next_send, now + 3 * self.failures)
        self.sent = self.revision - 1
        return True

    def interrupt(self):
        self.failures = 0
        self.sent = self.revision
        if self.pending:
            self.pending = (self.pending[0], None)
