"""Both antennas as one push button.

The antenna motors hold them at 0 rad. Pushing either one past PRESS_RAD, in either direction,
counts as one press; that antenna must come back within RELEASE_RAD of 0 before it can press again.
Same approach as Pollen's reachy_mini_radio AntennaButton.
"""

import threading
from typing import Callable

from reachy_mini import ReachyMini

NAMES = ("right", "left")  # order of get_present_antenna_joint_positions()
PRESS_RAD = 0.2
RELEASE_RAD = 0.05
POLL_S = 0.05


class AntennaButton:
    def __init__(self, reachy_mini: ReachyMini, on_press: Callable[[], None]):
        self.reachy_mini = reachy_mini
        self.on_press = on_press
        self.thread: threading.Thread | None = None
        self.stop_event = threading.Event()

    def start(self) -> None:
        # Stiffen the antennas at 0 so they spring back after a push.
        self.reachy_mini.enable_motors(["right_antenna", "left_antenna"])
        self.reachy_mini.set_target_antenna_joint_positions([0, 0])
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.thread.start()

    def _watch(self) -> None:
        pressed = [False, False]
        while not self.stop_event.wait(POLL_S):
            positions = self.reachy_mini.get_present_antenna_joint_positions()
            for i, name in enumerate(NAMES):
                pos = abs(positions[i])
                if not pressed[i] and pos > PRESS_RAD:
                    pressed[i] = True
                    print(f"[radio] {name} antenna pressed")
                    self.on_press()
                elif pressed[i] and pos < RELEASE_RAD:
                    pressed[i] = False

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1)
