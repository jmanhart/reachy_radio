"""Move with the music: small, smooth motions locked to the beat BeatTracker hears.

Levels (degrees, peak). Everything is a sine, so speed changes smoothly: motor noise comes from
speed and jerk, not distance. Antennas and roll sway once every 2 beats, yaw/body every 4,
only the nod is on every beat.
    gentle  antennas 10
    groove  antennas 12, nod 4, tilt 3
    lively  antennas 15, nod 6, tilt 4, turn 5, body 5

Both antennas always get the same angle, so they sway in parallel: one leans in while the other
leans out. They never both point inward, which is the antenna on/off gesture
(service/antenna_service.py).

Patterns: "constant" dances whenever there's a clear beat; "now_and_then" dances BURST_S every
REST_S (random). Dancing fades in/out over FADE_S and stops when the music isn't playing or the
beat confidence is low (talk, ambient).
"""

import math
import random
import threading
import time
from typing import Callable

import numpy as np
from reachy_mini import ReachyMini
from reachy_mini.utils import create_head_pose

from reachy_radio.beat import BeatTracker

LEVELS: dict[str, dict[str, float]] = {
    "off": {},
    "gentle": {"antennas": 10},
    "groove": {"antennas": 12, "nod": 4, "tilt": 3},
    "lively": {"antennas": 15, "nod": 6, "tilt": 4, "turn": 5, "body": 5},
}
PATTERNS = ("constant", "now_and_then")

RATE_HZ = 50
FADE_S = 1.5
PHASE_GAIN = 0.05  # per tick: how hard to pull our beat clock toward the tracker's (~0.4 s)
BURST_S = 10.0
REST_S = (45.0, 75.0)


class Dancer:
    def __init__(self, reachy_mini: ReachyMini, tracker: BeatTracker, is_playing: Callable[[], bool]):
        self.reachy_mini = reachy_mini
        self.tracker = tracker
        self.is_playing = is_playing
        self.level = "gentle"
        self.pattern = "constant"
        self.amount = 0.0  # 0..1 fade
        self.phase = 0.0  # beats, continuous
        self.burst_until = 0.0
        self.next_burst = time.monotonic() + random.uniform(*REST_S)
        self.neutral_head: np.ndarray | None = None  # captured when a dance starts
        self.neutral_body = 0.0
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def configure(self, level: str | None = None, pattern: str | None = None) -> None:
        if level is not None:
            if level not in LEVELS:
                raise ValueError(f"unknown level {level!r}")
            self.level = level
        if pattern is not None:
            if pattern not in PATTERNS:
                raise ValueError(f"unknown pattern {pattern!r}")
            if pattern != self.pattern:
                self.next_burst = time.monotonic() + random.uniform(*REST_S)
            self.pattern = pattern

    def start(self) -> None:
        # Antennas stiff at 0 so they spring back after a push; the head keeps its daemon pose.
        self.reachy_mini.enable_motors()
        self.reachy_mini.set_target_antenna_joint_positions([0, 0])
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1)

    def _gate(self, now: float) -> bool:
        if self.pattern == "constant":
            return True
        if now >= self.next_burst:
            self.burst_until = now + BURST_S
            self.next_burst = self.burst_until + random.uniform(*REST_S)
        return now < self.burst_until

    def status(self) -> dict:
        bpm, _, confidence = self.tracker.snapshot()
        return {
            "level": self.level,
            "pattern": self.pattern,
            "bpm": bpm,
            "confidence": confidence,
            "moving": self.amount > 0,
        }

    def _run(self) -> None:
        last = time.monotonic()
        while not self.stop_event.wait(1 / RATE_HZ):
            now = time.monotonic()
            dt, last = now - last, now
            bpm, beat_time, confidence = self.tracker.snapshot()
            gate = self._gate(now)  # always called, so bursts keep their schedule while resting

            if bpm is not None and beat_time is not None:
                self.phase += dt * bpm / 60
                error = ((now - beat_time) * bpm / 60 - self.phase + 0.5) % 1 - 0.5
                self.phase += PHASE_GAIN * error

            want = 0.0
            if self.level != "off" and gate and bpm is not None and self.is_playing():
                want = confidence
            step = dt / FADE_S
            was_still = self.amount == 0
            self.amount = min(max(self.amount + max(-step, min(step, want - self.amount)), 0.0), 1.0)

            if self.amount == 0:
                if not was_still:
                    self._send({}, 0)  # land exactly on neutral, then leave the motors alone
                continue
            if was_still:
                self.neutral_head = self.reachy_mini.get_current_head_pose()
                self.neutral_body = self.reachy_mini.get_current_joint_positions()[0][0]
            self._send(LEVELS[self.level], self.amount)

    def _send(self, level: dict[str, float], amount: float) -> None:
        p = self.phase

        def deg(name: str) -> float:
            return amount * level.get(name, 0.0)

        sway = math.radians(deg("antennas")) * math.sin(math.pi * p)
        offset = create_head_pose(
            roll=deg("tilt") * math.sin(math.pi * p),
            pitch=deg("nod") * 0.5 * (1 + math.cos(2 * math.pi * p)),  # down on each beat
            yaw=deg("turn") * math.sin(math.pi * p / 2),
            degrees=True,
        )
        assert self.neutral_head is not None
        self.reachy_mini.set_target(
            head=self.neutral_head @ offset,
            antennas=[sway, sway],
            body_yaw=self.neutral_body + math.radians(deg("body")) * math.sin(math.pi * p / 2),
        )
