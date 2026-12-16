"""Left antenna as a volume knob, while the app runs.

The app holds both antennas at 0 rad. Holding the left antenna pushed left raises the
volume, pushed right lowers it, at RATE per second for as long as it's held.

Direction convention (from a calibration run, 2026-12-15): for both antennas, a push to the user's right reads negative, a push to the left reads positive.

Both antennas held toward the center is the on/off gesture, handled outside the app by
service/antenna_service.py. While the right antenna is pushed inward too, volume is left alone.
"""

import threading
import time
from typing import Callable

from reachy_mini import ReachyMini

RIGHT, LEFT = 0, 1  # indices into get_present_antenna_joint_positions()
PRESS_RAD = 0.1  # a firm push reaches ~0.17-0.2 rad against the motor
SETTLED_RAD = 0.05
RATE = 0.15  # volume units per second while held (0 -> 1 in ~7 s)
POLL_S = 0.05


class AntennaVolume:
    def __init__(self, reachy_mini: ReachyMini, get_volume: Callable[[], float], set_volume: Callable[[float], None]):
        self.reachy_mini = reachy_mini
        self.get_volume = get_volume
        self.set_volume = set_volume
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()

    def start(self) -> None:
        # Stiffen the antennas at 0 so they spring back when released.
        self.reachy_mini.enable_motors(["right_antenna", "left_antenna"])
        self.reachy_mini.set_target_antenna_joint_positions([0, 0])
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.thread.start()

    def _watch(self) -> None:
        # At startup the antennas are still at the daemon's parked angle (left +0.175 rad), which
        # would read as "held left". Wait until the motors have brought them to 0.
        while not self.stop_event.wait(POLL_S):
            if all(abs(p) < SETTLED_RAD for p in self.reachy_mini.get_present_antenna_joint_positions()):
                break
        last = time.monotonic()
        while not self.stop_event.wait(POLL_S):
            now = time.monotonic()
            dt, last = now - last, now
            positions = self.reachy_mini.get_present_antenna_joint_positions()
            pos = positions[LEFT]
            if positions[RIGHT] > PRESS_RAD:
                continue  # both inward: the on/off gesture, not a volume change
            if pos > PRESS_RAD:
                self.set_volume(self.get_volume() + RATE * dt)
            elif pos < -PRESS_RAD:
                self.set_volume(self.get_volume() - RATE * dt)

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1)
