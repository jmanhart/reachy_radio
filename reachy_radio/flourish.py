"""Little flourishes for dead air: short, happy clips from Pollen's emotions library, boops included.

Only at the Lively level, only while the radio plays something with no clear beat (DJ talk,
between songs) for DEAD_AIR_S, and at most once per COOLDOWN_S. Each clip is a 50 Hz recording
of head pose, antennas and body yaw plus an Ogg sound; we play the motion relative to its first
frame, shrunk by SCALE (the dancer then clamps and rate-limits it like any dance move), and mix
the sound into the radio at the radio's volume.

The library is a Hugging Face dataset the robot already has cached; if it's missing, there are
simply no flourishes.
"""

import json
import random
import subprocess
import time
from pathlib import Path
from typing import Callable

import numpy as np
from reachy_mini.utils.rotation import Rotation

DATASET_GLOB = "datasets--pollen-robotics--reachy-mini-emotions-library/snapshots/*"
HF_HUB = Path.home() / ".cache" / "huggingface" / "hub"
# Short (2-4 s), upbeat, small antenna moves. Measured on the robot's copy of the dataset.
CLIPS = ("cheerful1", "enthusiastic2", "electric1", "laughing2", "inquiring2", "proud2", "success2", "dance1")
DEAD_AIR_S = 4.0
FIRST_AFTER_S = 60.0
COOLDOWN_S = (180.0, 360.0)
SCALE = 0.6
EDGE_FADE_S = 0.3
SAMPLE_RATE = 16000


class Clip:
    def __init__(self, folder: Path, name: str):
        data = json.loads((folder / f"{name}.json").read_text())
        self.times = np.asarray(data["time"])
        frames = data["set_target_data"]
        first = np.asarray(frames[0]["head"])
        first_inv = np.linalg.inv(first)
        heads = []
        for frame in frames:
            relative = first_inv @ np.asarray(frame["head"])
            heads.append([*relative[:3, 3], *Rotation.from_matrix(relative[:3, :3]).as_euler("xyz")])
        self.head = np.asarray(heads) * SCALE  # x, y, z, roll, pitch, yaw offsets from the first frame
        self.antennas = np.asarray([frame["antennas"] for frame in frames]) * SCALE
        bodies = np.asarray([frame.get("body_yaw", 0.0) for frame in frames])
        self.body = (bodies - bodies[0]) * SCALE
        self.duration = float(self.times[-1])
        sound = folder / f"{name}.ogg"
        self.sound = np.zeros(0, dtype=np.float32)
        if sound.exists():
            decoded = subprocess.run(
                ["ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(sound),
                 "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"],
                capture_output=True,
                check=True,
            ).stdout
            self.sound = np.frombuffer(decoded, dtype=np.float32)

    def frame(self, t: float) -> tuple[float, np.ndarray, np.ndarray, float]:
        """(weight, head offsets, antennas, body offset) at t seconds; weight fades the edges."""
        i = min(int(np.searchsorted(self.times, t)), len(self.times) - 1)
        weight = min(1.0, t / EDGE_FADE_S, (self.duration - t) / EDGE_FADE_S)
        return max(weight, 0.0), self.head[i], self.antennas[i], float(self.body[i])


class Flourishes:
    def __init__(self, set_overlay: Callable[[np.ndarray], None]):
        self.set_overlay = set_overlay
        folders = sorted(HF_HUB.glob(DATASET_GLOB))
        self.folder = folders[-1] if folders else None
        self.cache: dict[str, Clip] = {}
        self.active: str | None = None
        self.clip: Clip | None = None
        self.started = 0.0
        self.quiet_since: float | None = None
        self.next_allowed = time.monotonic() + FIRST_AFTER_S

    def tick(self, now: float, dead_air: bool) -> tuple[float, np.ndarray, np.ndarray, float] | None:
        if self.clip is not None:
            t = now - self.started
            if t < self.clip.duration:
                return self.clip.frame(t)
            self.active, self.clip = None, None
        if not dead_air:
            self.quiet_since = None
            return None
        if self.quiet_since is None:
            self.quiet_since = now
        if self.folder is None or now - self.quiet_since < DEAD_AIR_S or now < self.next_allowed:
            return None
        name = random.choice(CLIPS)
        if name not in self.cache:
            self.cache[name] = Clip(self.folder, name)
        self.active, self.clip = name, self.cache[name]
        self.started = now
        self.next_allowed = now + random.uniform(*COOLDOWN_S)
        self.set_overlay(self.clip.sound)
        print(f"[radio] flourish: {name}")
        return self.clip.frame(0.0)

    def cancel(self) -> None:
        self.active, self.clip = None, None
        self.set_overlay(np.zeros(0, dtype=np.float32))
