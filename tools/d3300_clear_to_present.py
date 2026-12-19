#!/usr/bin/env python3
"""A byte-checked synthetic clear-to-display path. No Nikon commands or I/O."""

from collections import deque
from dataclasses import dataclass
import json

MAX_SIDE = 64
MAX_SLOTS = 4
MAX_PENDING = 8
MAX_RECEIPTS = 8


@dataclass(frozen=True)
class Surface:
    slot: int
    generation: int
    width: int
    height: int
    stride: int


@dataclass(frozen=True)
class Snapshot:
    surface: Surface
    data: bytes


@dataclass(frozen=True)
class Clear:
    ticket: int
    surface: Surface
    rgba: bytes


@dataclass(frozen=True)
class Completion:
    ticket: int
    output: Snapshot


@dataclass(frozen=True)
class Present:
    ticket: int
    source: Snapshot
    pixels: bytes


class ClearExecutor:
    """Owns synthetic memory and produces receipts only after executing a clear."""

    def __init__(self):
        self._surfaces = {}
        self._pending = deque()
        self._completed = deque(maxlen=MAX_RECEIPTS)
        self._reserved = set()
        self._next_ticket = 1

    def allocate(self, slot, width, height, *, stride=None, seed=0xA5):
        if any(type(x) is not int for x in (slot, width, height, seed)):
            raise ValueError("slot, dimensions and seed must be integers")
        if not (0 <= slot < MAX_SLOTS and 1 <= width <= MAX_SIDE and 1 <= height <= MAX_SIDE
                and 0 <= seed <= 255):
            raise ValueError("surface exceeds the host model bounds")
        if stride is None:
            stride = width * 4
        if type(stride) is not int or not width * 4 <= stride <= width * 4 + 16:
            raise ValueError("stride must fit the pixels plus at most 16 padding bytes")
        current = self._surfaces.get(slot)
        generation = 1 if current is None else current.surface.generation + 1
        surface = Surface(slot, generation, width, height, stride)
        self._surfaces[slot] = Snapshot(surface, bytes([seed]) * (stride * height))
        self._reserved.discard(slot)
        return surface

    def read_surface(self, slot):
        return self._surfaces.get(slot)

    def read_completion(self, ticket):
        return next((entry for entry in self._completed if entry.ticket == ticket), None)

    def submit_clear(self, surface, rgba):
        current = self.read_surface(surface.slot)
        if current is None or current.surface != surface:
            raise ValueError("target surface generation is not current")
        if type(rgba) is not bytes or len(rgba) != 4:
            raise ValueError("clear color must be exactly four RGBA8 bytes")
        if len(self._pending) >= MAX_PENDING:
            raise ValueError("clear queue full")
        if surface.slot in self._reserved:
            raise ValueError("one clear per surface generation")
        self._reserved.add(surface.slot)
        command = Clear(self._next_ticket, surface, rgba)
        self._next_ticket += 1
        self._pending.append(command)
        return command.ticket

    def execute_next(self):
        if not self._pending:
            return None
        command = self._pending.popleft()
        target = command.surface
        current = self.read_surface(target.slot)
        if current is None or current.surface != target:
            raise ValueError("queued clear targets a stale surface generation")

        # Model contract: clear all visible RGBA8 pixels, leave padding untouched.
        data = bytearray(current.data)
        row = command.rgba * target.width
        for y in range(target.height):
            start = y * target.stride
            data[start:start + len(row)] = row
        output = Snapshot(target, bytes(data))
        self._surfaces[target.slot] = output
        self._completed.append(Completion(command.ticket, output))
        return command.ticket


class DisplayConsumer:
    """Reads receipts and surface snapshots; cannot enqueue or execute commands."""

    def __init__(self, read_completion, read_surface):
        self._read_completion = read_completion
        self._read_surface = read_surface
        self._presented = None

    @property
    def presented(self):
        return self._presented

    def present(self, ticket, requested):
        completion = self._read_completion(ticket)
        if completion is None:
            raise ValueError("no executor completion for the requested ticket")
        if completion.ticket != ticket or (self.presented and ticket <= self.presented.ticket):
            raise ValueError("stale or mismatched completion ticket")
        output = completion.output
        if output.surface.slot != requested.slot:
            raise ValueError("completion belongs to a different buffer")
        if output.surface != requested:
            raise ValueError("completion belongs to a different surface generation or layout")
        live = self._read_surface(requested.slot)
        if live is None or live.surface != requested:
            raise ValueError("requested surface generation is no longer current")
        if live.data != output.data:
            raise ValueError("surface bytes differ from executor completion")

        row_bytes = requested.width * 4
        pixels = b"".join(live.data[start:start + row_bytes]
                          for start in range(0, len(live.data), requested.stride))
        self._presented = Present(ticket, live, pixels)
        return self._presented


def demo():
    executor = ClearExecutor()
    surface = executor.allocate(0, 2, 2, stride=10)
    display = DisplayConsumer(executor.read_completion, executor.read_surface)
    before = executor.read_surface(0).data
    ticket = executor.submit_clear(surface, bytes.fromhex("1a2b3cff"))
    completion_available_at_submit = executor.read_completion(ticket) is not None
    bytes_unchanged_at_submit = executor.read_surface(0).data == before
    executor.execute_next()
    shown = display.present(ticket, surface)
    return {
        "source": "synthetic_host_clear_rgba8",
        "physical_lcd_verified": False,
        "completion_available_at_submit": completion_available_at_submit,
        "bytes_unchanged_at_submit": bytes_unchanged_at_submit,
        "ticket": shown.ticket,
        "generation": shown.source.surface.generation,
        "before": before.hex(),
        "after": shown.source.data.hex(),
        "presented_visible_pixels": shown.pixels.hex(),
    }


if __name__ == "__main__":
    print(json.dumps(demo(), indent=2))
