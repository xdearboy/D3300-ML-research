"""Pure host-side overlay timing contract; no device or firmware integration."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Event = Literal["mode-9", "black-back", "ordinary-info-output", "screen-replaced", "power-off"]
DISPLAY_MS = 1000


@dataclass
class StartupOverlay:
    text: str | None = None
    _boot: int | None = field(init=False, default=None)
    _deadline: int | None = field(init=False, default=None)
    _consumed: bool = field(init=False, default=False)
    _running: bool = field(init=False, default=False)
    _time: int = field(init=False, default=0)

    def _clock(self, now_ms: int) -> None:
        if now_ms < self._time:
            raise ValueError("use a nondecreasing host monotonic clock")
        self._time = now_ms

    def begin_boot(self, boot: int, now_ms: int) -> None:
        if self._boot is not None and boot <= self._boot:
            raise ValueError("use a fresh boot generation")
        self._clock(now_ms)
        self._boot = boot
        self._deadline = None
        self._consumed = False
        self._running = True

    def observe(self, event: Event, boot: int, now_ms: int, *, accepted: bool = False) -> None:
        if not self._running or boot != self._boot:
            return
        self._clock(now_ms)
        if event == "power-off":
            self._running = False
            self._deadline = None
        elif event == "screen-replaced":
            self._deadline = None
        elif event == "ordinary-info-output" and accepted and not self._consumed:
            self._consumed = True
            if self.text:
                self._deadline = now_ms + DISPLAY_MS

    def text_at(self, boot: int, now_ms: int) -> str | None:
        if not self._running or boot != self._boot:
            return None
        self._clock(now_ms)
        if self._deadline is not None and now_ms < self._deadline:
            return self.text
        return None
