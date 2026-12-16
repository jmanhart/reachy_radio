"""Always-on right-antenna switch for Reachy Radio (runs outside the app, stdlib only).

Right antenna pushed right -> start reachy_radio (only if no app is running).
Right antenna pushed left  -> stop reachy_radio (only if it's the running app).

It has to live outside the app: nothing in the app runs while the app is stopped.
Talks to the daemon over HTTP on localhost. Installed as a systemd user service;
see service/reachy-radio-antenna.service and AGENTS.md.

The antenna's resting angle depends on who holds it (the daemon parks it at ~-0.175 rad,
the app holds it at 0), so pushes are measured from a learned baseline: the angle it has
held steady for STABLE_S.

A push counts only when the antenna comes back to the baseline within MAX_PUSH_S
(push-and-release). A motor moving the antenna to a new rest (app start/stop, other apps)
never comes back, so it's never mistaken for a push; the baseline just moves to the new rest.
"""

import json
import time
import urllib.request

DAEMON = "http://127.0.0.1:8000"
APP = "reachy_radio"
RIGHT = 0  # index into present_antenna_joint_positions (0 = right antenna)
PRESS_RAD = 0.1  # push distance from baseline; right = negative (calibrated 2026-12-15)
RELEASE_RAD = 0.04
STEADY_RAD = 0.02
STABLE_S = 1.0
MAX_PUSH_S = 3.0
POLL_S = 0.05


def get(path: str):
    with urllib.request.urlopen(DAEMON + path, timeout=2) as r:
        return json.load(r)


def post(path: str) -> None:
    urllib.request.urlopen(urllib.request.Request(DAEMON + path, method="POST"), timeout=10).close()


def current_app() -> str | None:
    status = get("/api/apps/current-app-status")
    return status["info"]["name"] if status else None


def act(direction: str) -> None:
    running = current_app()
    if direction == "right" and running is None:
        print(f"[antenna] right push: starting {APP}", flush=True)
        post(f"/api/apps/start-app/{APP}")
    elif direction == "left" and running == APP:
        print(f"[antenna] left push: stopping {APP}", flush=True)
        post("/api/apps/stop-current-app")
    else:
        print(f"[antenna] {direction} push ignored (running app: {running})", flush=True)


def main() -> None:
    baseline: float | None = None
    anchor, anchor_t = None, 0.0
    pushed_at: float | None = None  # when the current push went past PRESS_RAD
    push_dir = ""
    while True:
        time.sleep(POLL_S)
        try:
            pos = get("/api/state/present_antenna_joint_positions")[RIGHT]
        except (OSError, ValueError):
            baseline, anchor, pushed_at = None, None, None  # daemon restarting; relearn once it's back
            time.sleep(1)
            continue

        now = time.monotonic()
        if anchor is None or abs(pos - anchor) > STEADY_RAD:
            anchor, anchor_t = pos, now
        elif now - anchor_t >= STABLE_S and (baseline is None or abs(anchor - baseline) > RELEASE_RAD):
            baseline, pushed_at = anchor, None  # settled at a (new) rest position

        if baseline is None:
            continue
        d = pos - baseline
        if pushed_at is None:
            if abs(d) > PRESS_RAD:
                pushed_at, push_dir = now, ("right" if d < 0 else "left")
        elif abs(d) < RELEASE_RAD:
            pushed_at = None
            try:
                act(push_dir)
            except (OSError, ValueError) as e:
                print(f"[antenna] daemon call failed: {e}", flush=True)
        elif now - pushed_at > MAX_PUSH_S:
            pushed_at = None  # never came back: a motor move, not a push


if __name__ == "__main__":
    main()
