"""Right antenna as a push button.

The antenna motor holds it at 0 rad. Pushing it past PRESS_RAD counts as one press;
it must come back within RELEASE_RAD of 0 before another press can register.
Same approach as Pollen's reachy_mini_radio AntennaButton.
"""

import threading
from typing import Callable

from reachy_mini import ReachyMini

RIGHT = 0  # index into get_present_antenna_joint_positions()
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
        # Stiffen the antenna at 0 so it springs back after a push.
        self.reachy_mini.enable_motors(["right_antenna"])
        self.reachy_mini.set_target_antenna_joint_positions([0, 0])
        self.thread = threading.Thread(target=self._watch, daemon=True)
        self.thread.start()

    def _watch(self) -> None:
        pressed = False
        while not self.stop_event.wait(POLL_S):
            pos = abs(self.reachy_mini.get_present_antenna_joint_positions()[RIGHT])
            if not pressed and pos > PRESS_RAD:
                pressed = True
                print("[radio] antenna pressed")
                self.on_press()
            elif pressed and pos < RELEASE_RAD:
                pressed = False

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1)
