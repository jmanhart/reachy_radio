"""Always-on on/off gesture for Reachy Radio (runs outside the app, stdlib only).

Hold BOTH antennas pushed toward the center for HOLD_S -> toggle reachy_radio:
start it if no app is running, stop it if it's the running app. Another app running = ignored.

It has to live outside the app: nothing in the app runs while the app is stopped.
Talks to the daemon over HTTP on localhost. Installed as a systemd user service;
see service/reachy-radio-antenna.service and AGENTS.md.

Absolute angles, no baseline: the daemon parks the antennas splayed outward (right -0.175,
left +0.175 rad) and the app holds them at 0, so motor moves between those rests never cross
0 toward the center. A person pushing inward does: measured right > +0.11 and left < -0.13
from either rest (2026-12-15). Index 0 is the right antenna; inward = right positive, left negative.
"""

import json
import time
import urllib.request

DAEMON = "http://127.0.0.1:8000"
APP = "reachy_radio"
INWARD_RAD = 0.08  # both past this toward the center = gesture
RELEASE_RAD = 0.04  # both back within this of center (or outward) = re-armed
HOLD_S = 3.0
POLL_S = 0.05


def get(path: str):
    with urllib.request.urlopen(DAEMON + path, timeout=2) as r:
        return json.load(r)


def post(path: str) -> None:
    urllib.request.urlopen(urllib.request.Request(DAEMON + path, method="POST"), timeout=10).close()


def toggle() -> None:
    status = get("/api/apps/current-app-status")
    running = status["info"]["name"] if status else None
    if running is None:
        print(f"[antenna] hold: starting {APP}", flush=True)
        post(f"/api/apps/start-app/{APP}")
    elif running == APP:
        print(f"[antenna] hold: stopping {APP}", flush=True)
        post("/api/apps/stop-current-app")
    else:
        print(f"[antenna] hold ignored: {running} is running", flush=True)


def main() -> None:
    held_since: float | None = None
    armed = True
    while True:
        time.sleep(POLL_S)
        try:
            right, left = get("/api/state/present_antenna_joint_positions")
        except (OSError, ValueError):
            held_since = None
            time.sleep(1)  # daemon restarting
            continue

        now = time.monotonic()
        if right > INWARD_RAD and left < -INWARD_RAD:
            if held_since is None:
                held_since = now
            elif armed and now - held_since >= HOLD_S:
                armed = False  # one toggle per hold; let go to re-arm
                try:
                    toggle()
                except (OSError, ValueError) as e:
                    print(f"[antenna] daemon call failed: {e}", flush=True)
        else:
            held_since = None
            if right < RELEASE_RAD and left > -RELEASE_RAD:
                armed = True


if __name__ == "__main__":
    main()
