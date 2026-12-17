"""Move with the music: Pollen's dance moves, shrunk, shuffled, and locked to the beat BeatTracker hears.

Choreography
- The head dances a sequence of *phrases*. Each phrase is one move from Pollen's
  reachy_mini_dances_library (beat-driven functions), with its own random length (4-16 beats),
  mirror (left/right), size (80-120%), and sometimes half speed. Consecutive phrases never
  repeat a move and crossfade over one beat, so there are no jerks.
- An organic layer drifts the head slowly (sums of slow sines with random rates), so even a
  repeated move never lands the same way twice.
- Antennas have their own style per phrase (sway, slow sway, bounce) plus a small independent
  wobble per antenna, like ears.
- Lively adds a slow body sway on some phrases and, during dead air (DJ talk, between songs),
  an occasional flourish from Pollen's emotions library (see flourish.py).

Levels: gentle = antennas only; groove = head at GROOVE_SCALE of Pollen's sizes; lively = more
moves, bigger, body sway, flourishes. Every output is clamped (MAX_*) and rate-limited, so even
Lively stays a mood: motor noise comes from speed and jerk, so we never allow fast or sharp moves.

Antenna safety: the on/off gesture (service/antenna_service.py) fires when both antennas point
inward (right > +0.08, left < -0.08) for 3 s. Antennas are sent as right = s + d, left = s - d,
so both-inward needs d > 0.08 + |s|. Keeping d <= INWARD_SPREAD_MAX (0.06) makes that impossible
whatever the shared sway s does; outward spread (d < 0) is free.
"""

import math
import random
import threading
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np
from reachy_mini import MoveBusyError, ReachyMini
from reachy_mini.reachy_mini import INIT_ANTENNAS_JOINT_POSITIONS, INIT_HEAD_POSE
from reachy_mini.utils import create_head_pose
from reachy_mini_dances_library.collection.dance import AVAILABLE_MOVES

from reachy_radio.beat import BeatTracker
from reachy_radio.flourish import Flourishes

# Calm, flowing moves only. Left out as too sharp or too big for a mood: stumble_and_recover,
# headbanger_combo, chicken_peck, grid_snap, jackson_square, sharp_side_tilt, neck_recoil,
# yeah_nod and side_glance_flick (transients, square/triangle waves; measured peak speeds
# 135-2000 deg/beat at Pollen's sizes vs 24-126 for the ones kept).
GROOVE_MOVES = {  # name: weight
    "side_to_side_sway": 3,
    "groovy_sway_and_roll": 3,
    "head_tilt_roll": 2,
    "pendulum_swing": 2,
    "uh_huh_tilt": 2,
    "polyrhythm_combo": 2,
    "simple_nod": 1,
}
LIVELY_MOVES = {**GROOVE_MOVES, "interwoven_spirals": 2, "chin_lead": 1, "dizzy_spin": 1, "side_peekaboo": 1}


@dataclass(frozen=True)
class Level:
    moves: dict[str, int]
    scale: float  # of Pollen's default amplitudes
    antennas_deg: float
    drift_deg: float  # organic head drift
    body_deg: float
    max_rot_deg: float
    flourishes: bool


LEVELS: dict[str, Level | None] = {
    "off": None,
    "gentle": Level({}, 0.0, 10, 0.0, 0, 0, False),
    "groove": Level(GROOVE_MOVES, 0.35, 12, 1.5, 0, 6, False),
    "lively": Level(LIVELY_MOVES, 0.5, 15, 2.5, 5, 9, True),
}
PATTERNS = ("constant", "now_and_then")

RATE_HZ = 50
FADE_S = 1.5
PHASE_GAIN = 0.05  # per tick: how hard to pull our beat clock toward the tracker's (~0.4 s)
BURST_S = 10.0
REST_S = (45.0, 75.0)
PHRASE_BEATS = (4, 8, 8, 8, 16)
CROSSFADE_BEATS = 1.0
MAX_POS_M = 0.015
MAX_ROT_SPEED = math.radians(90)  # rad/s, per axis
MAX_POS_SPEED = 0.08  # m/s, per axis
MAX_ANTENNA_SPEED = math.radians(150)
INWARD_SPREAD_MAX = 0.06
OUTWARD_SPREAD_MAX = 0.3
ANTENNA_STYLES = ("sway", "slow_sway", "bounce")
# Center view: head level and facing forward, body forward, antennas straight up. A fixed pose,
# never read back from the sensors: re-reading "center" from the measured pose let gravity sag and
# mid-dance app restarts walk it to 20° tilt / 12° down (measured 2026-12-17).
HOME_HEAD = INIT_HEAD_POSE
ZERO_S = 1.0
# Stopping the app: the dance shrinks to stillness on the beat (no mid-move freeze), then head and
# antennas ease into the pose the daemon parks the robot in after any app stops (antennas ~10° out).
# Ending exactly there leaves the daemon's own 0.3 s reset nothing to move (it used to flick the
# antennas from 0° to ±10° at 60°/s right after our glide; measured in sim 2026-12-17).
WIND_DOWN_S = 1.0
SETTLE_S = 1.5
REST_ANTENNAS = INIT_ANTENNAS_JOINT_POSITIONS


@dataclass(frozen=True)
class Phrase:
    move: str | None
    start: float  # beat
    beats: int
    mirror: float  # +1 or -1
    size: float
    speed: float
    antenna_style: str
    body: bool

    @property
    def end(self) -> float:
        return self.start + self.beats


class SlowNoise:
    """Smooth, never-repeating-looking wander in [-1, 1]: two sines at random slow rates."""

    def __init__(self, low_hz: float, high_hz: float):
        self.parts = [(random.uniform(low_hz, high_hz), random.uniform(0, 2 * math.pi)) for _ in range(2)]

    def __call__(self, t: float) -> float:
        return sum(math.sin(2 * math.pi * f * t + p) for f, p in self.parts) / 2


class Dancer:
    def __init__(self, reachy_mini: ReachyMini, tracker: BeatTracker, is_playing: Callable[[], bool], flourishes: Flourishes):
        self.reachy_mini = reachy_mini
        self.tracker = tracker
        self.is_playing = is_playing
        self.flourishes = flourishes
        self.level = "gentle"
        self.pattern = "constant"
        self.amount = 0.0  # 0..1 fade
        self.phase = 0.0  # beats, continuous
        self.burst_until = 0.0
        self.next_burst = time.monotonic() + random.uniform(*REST_S)
        self.phrase = self._new_phrase(0.0, None)
        self.previous: Phrase | None = None
        self.drift = [SlowNoise(0.04, 0.12) for _ in range(3)]  # roll, pitch, yaw
        self.ear = [SlowNoise(0.15, 0.4) for _ in range(2)]  # per-antenna wobble
        self.zero_requested = True  # first thing the loop does: glide to center
        self.winding_down = False  # set by stop(): fade the dance out, then end the loop
        self.last_head = np.zeros(6)  # x, y, z, roll, pitch, yaw offsets from HOME_HEAD actually sent
        self.last_antennas = np.zeros(2)
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None

    def configure(self, level: str | None = None, pattern: str | None = None) -> None:
        if level is not None:
            if level not in LEVELS:
                raise ValueError(f"unknown level {level!r}")
            if level != self.level:
                self.level = level
                self.zero_requested = True  # new level starts from center, with its own moves
        if pattern is not None:
            if pattern not in PATTERNS:
                raise ValueError(f"unknown pattern {pattern!r}")
            if pattern != self.pattern:
                self.next_burst = time.monotonic() + random.uniform(*REST_S)
                self.zero_requested = True
            self.pattern = pattern

    def start(self) -> None:
        self.reachy_mini.enable_motors()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        """Ease out instead of freezing mid-move, then settle into the daemon's rest pose."""
        self.winding_down = True
        if self.thread:
            self.thread.join(timeout=ZERO_S + WIND_DOWN_S + 0.5)  # an in-flight _zero() can finish first
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1)
        self._glide(REST_ANTENNAS, SETTLE_S)

    def _zero(self) -> None:
        """Glide head, body and antennas to center, then restart the dance from there."""
        self._glide([0, 0], ZERO_S)
        self.amount = 0.0
        self.last_head = np.zeros(6)
        self.last_antennas = np.zeros(2)
        self.previous = None
        self.phrase = self._new_phrase(self.phase, self.phrase.move)

    def _glide(self, antennas: list[float], duration: float) -> None:
        """Head level and forward, body forward, antennas to `antennas` (min-jerk: smooth and quiet)."""
        self.flourishes.cancel()
        try:
            self.reachy_mini.goto_target(head=HOME_HEAD, antennas=antennas, body_yaw=0.0, duration=duration)
        except MoveBusyError:
            # Another move (dashboard, daemon) owns the motors right now; snap there instead.
            self.reachy_mini.set_target(head=HOME_HEAD, antennas=antennas, body_yaw=0.0)

    def status(self) -> dict:
        bpm, _, confidence = self.tracker.snapshot()
        return {
            "level": self.level,
            "pattern": self.pattern,
            "bpm": bpm,
            "confidence": confidence,
            "moving": self.amount > 0 or self.flourishes.active is not None,
            "move": self.phrase.move if self.amount > 0 else None,
            "flourish": self.flourishes.active,
        }

    # ---- scheduling ----

    def _new_phrase(self, start: float, previous: str | None) -> Phrase:
        level = LEVELS[self.level]
        move = None
        if level and level.moves:
            choices = {name: w for name, w in level.moves.items() if name != previous} or level.moves
            move = random.choices(list(choices), weights=list(choices.values()))[0]
        return Phrase(
            move=move,
            start=start,
            beats=random.choice(PHRASE_BEATS),
            mirror=random.choice((1.0, -1.0)),
            size=random.uniform(0.8, 1.2),
            speed=0.5 if random.random() < 0.25 else 1.0,
            antenna_style=random.choice(ANTENNA_STYLES),
            body=random.random() < 0.5,
        )

    def _gate(self, now: float) -> bool:
        if self.pattern == "constant":
            return True
        if now >= self.next_burst:
            self.burst_until = now + BURST_S
            self.next_burst = self.burst_until + random.uniform(*REST_S)
        return now < self.burst_until

    # ---- loop ----

    def _run(self) -> None:
        last = time.monotonic()
        while not self.stop_event.wait(1 / RATE_HZ):
            if self.zero_requested and not self.winding_down:
                self.zero_requested = False
                self._zero()
                last = time.monotonic()
                continue
            now = time.monotonic()
            dt, last = now - last, now
            bpm, beat_time, confidence = self.tracker.snapshot()
            gate = self._gate(now)  # always called, so bursts keep their schedule while resting
            playing = self.is_playing()

            if bpm is not None and beat_time is not None:
                self.phase += dt * bpm / 60
                error = ((now - beat_time) * bpm / 60 - self.phase + 0.5) % 1 - 0.5
                self.phase += PHASE_GAIN * error
            if self.phase >= self.phrase.end:
                self.previous = self.phrase
                self.phrase = self._new_phrase(self.phrase.end, self.phrase.move)

            level = LEVELS[self.level]
            want = confidence if level and gate and bpm is not None and playing and not self.winding_down else 0.0
            step = dt / (WIND_DOWN_S if self.winding_down else FADE_S)
            was_still = self.amount == 0 and self.flourishes.active is None
            self.amount = min(max(self.amount + max(-step, min(step, want - self.amount)), 0.0), 1.0)

            flourish = None
            if level and level.flourishes and playing and not self.winding_down:
                flourish = self.flourishes.tick(now, dead_air=bpm is not None and confidence < 0.2)
            elif self.flourishes.active is not None:
                self.flourishes.cancel()

            if self.amount == 0 and flourish is None:
                if self.winding_down:
                    return  # still now; stop() settles into the rest pose
                if not was_still:
                    self._zero()  # came to rest: back to center, then leave the motors alone
                    last = time.monotonic()
                continue

            head, antennas, body = self._dance(level, now) if level else (np.zeros(6), np.zeros(2), 0.0)
            head, antennas, body = head * self.amount, antennas * self.amount, body * self.amount
            if flourish is not None:
                w, clip_head, clip_antennas, clip_body = flourish
                head = head * (1 - w) + clip_head * w
                antennas = antennas * (1 - w) + clip_antennas * w
                body = body * (1 - w) + clip_body * w
            self._send(head, antennas, body, dt)

    def _dance(self, level: Level, now: float) -> tuple[np.ndarray, np.ndarray, float]:
        b = self.phase
        head = self._phrase_head(self.phrase, b, level)
        if self.previous is not None and b - self.phrase.start < CROSSFADE_BEATS:
            w = (b - self.phrase.start) / CROSSFADE_BEATS
            w = w * w * (3 - 2 * w)  # smoothstep
            head = self._phrase_head(self.previous, b, level) * (1 - w) + head * w

        drift = math.radians(level.drift_deg)
        head[3:] += [drift * 0.6 * self.drift[0](now), drift * 0.4 * self.drift[1](now), drift * self.drift[2](now)]

        a = math.radians(level.antennas_deg)
        style = self.phrase.antenna_style
        if style == "sway":
            shared = a * math.sin(math.pi * b)
        elif style == "slow_sway":
            shared = a * math.sin(math.pi * b / 2)
        else:  # bounce: a small lift on every beat, leaning to alternate sides each bar
            shared = a * 0.6 * (0.5 - 0.5 * math.cos(2 * math.pi * b)) * (1 if int(b // 4) % 2 else -1)
        spread = math.radians(3) * (self.ear[0](now) - self.ear[1](now)) / 2
        antennas = np.array([shared + spread, shared - spread])

        body = 0.0
        if level.body_deg and self.phrase.body:
            body = math.radians(level.body_deg) * math.sin(math.pi * b / 4) * self.phrase.mirror
        return head, antennas, body

    def _phrase_head(self, phrase: Phrase, b: float, level: Level) -> np.ndarray:
        if phrase.move is None:
            return np.zeros(6)
        fn, params, _ = AVAILABLE_MOVES[phrase.move]
        offsets = fn((b - phrase.start) * phrase.speed, **params)
        k = level.scale * phrase.size
        x, y, z = np.asarray(offsets.position_offset) * k
        roll, pitch, yaw = np.asarray(offsets.orientation_offset) * k
        m = phrase.mirror  # mirror = flip left/right: y, roll, yaw
        return np.array([x, y * m, z, roll * m, pitch, yaw * m])

    def _send(self, head: np.ndarray, antennas: np.ndarray, body: float, dt: float) -> None:
        level = LEVELS[self.level]
        max_rot = math.radians(level.max_rot_deg if level and level.max_rot_deg else 9)
        head = head.copy()
        head[:3] = np.clip(head[:3], -MAX_POS_M, MAX_POS_M)
        head[3:] = np.clip(head[3:], -max_rot, max_rot)
        limits = np.array([MAX_POS_SPEED] * 3 + [MAX_ROT_SPEED] * 3) * dt
        head = self.last_head + np.clip(head - self.last_head, -limits, limits)
        self.last_head = head

        antennas = self.last_antennas + np.clip(antennas - self.last_antennas, -MAX_ANTENNA_SPEED * dt, MAX_ANTENNA_SPEED * dt)
        # Spread clamp last, so nothing after it can push both antennas inward (see module docstring).
        shared, spread = (antennas[0] + antennas[1]) / 2, (antennas[0] - antennas[1]) / 2
        spread = min(max(spread, -OUTWARD_SPREAD_MAX), INWARD_SPREAD_MAX)
        antennas = np.array([shared + spread, shared - spread])
        self.last_antennas = antennas

        x, y, z, roll, pitch, yaw = head
        self.reachy_mini.set_target(
            head=HOME_HEAD @ create_head_pose(x, y, z, roll, pitch, yaw, degrees=False),
            antennas=list(antennas),
            body_yaw=body,
        )
