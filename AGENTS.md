# Reachy Radio: agent context

Reachy Mini app that streams internet radio (KEXP) out of the robot's speaker.
Design and roadmap: `plan.md`. Code: `reachy_radio/main.py`.

## Hardware: Reachy Mini **Wireless**

- The app must run **on the robot's CM4**, not the Mac. `request_media_backend = "local"`
  plays audio on whichever machine runs the process; run it on the Mac and it plays from
  the Mac's speakers.
- Host: `reachy-mini.local` (LAN IPv4 seen: `10.0.0.119`; also resolves over IPv6).
- User: `pollen`. Debian aarch64, kernel `6.18.33+rpt-rpi-v8`.
- Python venvs: `/venvs/apps_venv` (apps go here), `/venvs/mini_daemon` (SDK daemon; don't touch).
- SDK on robot: `reachy_mini` 1.16.0.
- Services: `reachy-mini-daemon.service`, `reachy-mini-bluetooth.service`, `gpio-shutdown-daemon.service`.
- `sudo` needs a password. Agents can't install system packages; the user runs those commands in an interactive terminal.

## One-time Mac → robot SSH setup (done 2026-12-15)

Run in the user's own terminal (interactive prompts):

```bash
ssh pollen@reachy-mini.local                         # accept host key, enter robot password, then `exit`
ssh-copy-id pollen@reachy-mini.local                 # installs ~/.ssh/id_ed25519.pub on the robot
ssh-add --apple-use-keychain ~/.ssh/id_ed25519       # key has a passphrase; unlock it into the agent/Keychain
```

The last step lets agents use non-interactive SSH. If `ssh -o BatchMode=yes` fails with
`Permission denied (publickey,password)`, check `ssh-add -l`: the agent has probably lost the key.
Re-run the `ssh-add` line.

## App store (Hugging Face Space `manhart/reachy_radio`)

Published 2026-12-17; the robot's catalog lists it. Publish with `scripts/publish.sh` (bump `version` in
`pyproject.toml` first): it uploads git-tracked files through the Hub API. Don't use
`reachy-mini-app-assistant publish`: on a clean tree its `git commit` fails after creating the Space, it
sets `main`'s upstream to the Space, and HF's git may reject the binary font files without Xet (untested).
Testing a store install on this robot replaces the editable dev install; restore it afterwards with
`/venvs/apps_venv/bin/pip install -e ~/reachy_radio`, or `deploy.sh` changes won't take effect.

## Audio decoding: PyAV, no system ffmpeg

Streams and flourish sounds decode with PyAV (`reachy_radio/decode.py`; FFmpeg's libraries ship inside
the `av` wheel), so a stock robot needs no `apt install`. The wheel's TLS can't find the system CA
store (https streams fail with `[Errno 5] Input/output error`), so `decode.py` passes `certifi`'s bundle
as `ca_file`. The system ffmpeg installed on this robot on 2026-12-15 is no longer used.

## Deploy / update the app (agent can run these)

From the repo root (`~/Developer/reachy/reachy_radio`):

```bash
scripts/deploy.sh   # builds web/, rsyncs (without web/), restarts the app only if it's running
```

First install only (and whenever `pyproject.toml` changes: deps, entry points):

```bash
ssh pollen@reachy-mini.local '/venvs/apps_venv/bin/pip install -q -e ~/reachy_radio'
```

The install is editable (`-e`), so later changes only need `deploy.sh`. pnpm isn't installed globally on
the Mac; the script runs it via `npx -y pnpm@11.10.0`. A restart resets volume to `VOLUME` (0.6): turn it
down again right after a deploy if someone is nearby.

Sanity check (run from `/tmp`; see the `~` gotcha below):

```bash
ssh pollen@reachy-mini.local 'cd /tmp && /venvs/apps_venv/bin/python -c "import reachy_radio.main"'
```

## Run

- First run or debugging: run it in the foreground so `[radio]` logs and decoder errors print:
  ```bash
  ssh -t pollen@reachy-mini.local 'cd /tmp && /venvs/apps_venv/bin/python -m reachy_radio.main'
  ```
  Ctrl-C stops it. Audio should stop within ~1 s.
- Normal use: start it from the Reachy Mini app/dashboard. The `reachy_mini_apps` entry point in
  `pyproject.toml` lists it there as soon as it's pip-installed into `/venvs/apps_venv`.
  Nothing else is needed. Verified 2026-12-15: it shows up, starts, and stops from the app.
- Daemon HTTP API (port 8000), useful for scripted tests:
  ```bash
  H=http://reachy-mini.local:8000/api/apps
  curl -s $H/list-available/installed      # reachy_radio should be listed
  curl -s -X POST $H/start-app/reachy_radio
  curl -s $H/current-app-status
  curl -s -X POST $H/stop-current-app
  ```
  Only one app runs at a time through the daemon. A manual `python -m` run is outside the daemon and
  can overlap with a daemon-started copy (two streams at once). Stop one before starting the other.

## The page (web/) and its API

`custom_app_url = "http://0.0.0.0:8043"` makes the SDK start a FastAPI server while the app runs. It serves
`reachy_radio/static/index.html` at `/` and everything else in `static/` **only under `/static/`**, so the
Vite build uses `base: "/static/"`. No other routes exist: the page switches tabs in state, never in the URL.

`web/` is Vite + React + TS on [manhart-ui](https://github.com/jmanhart/manhart-ui) (tokens + components,
light theme only). `pnpm -C web build` writes `reachy_radio/static/`, which **is committed**: a store install
(pip from the Hugging Face Space) never builds `web/`, so the built page must be in the repo. `deploy.sh`
rebuilds it; commit `reachy_radio/static/` together with any `web/` change.
`pnpm -C web dev` serves the page on the Mac and proxies `/api` to the robot (`ROBOT_URL` overrides).
manhart-ui has no slider and no play/pause/stop/star icons yet; those are local (`web/src/icons.tsx`,
native range input in `styles.css`).

`run()` adds these routes:
- `GET /api/status`: `station` (object, below), `state` (connecting/playing/paused/stopped), `on_air_seconds`,
  `volume`, `max_volume`, `page_version`.
- `POST /api/tune {station}`: switch stream and play; remembered as the last station.
- `GET /api/stations` / `POST /api/stations {station}` / `DELETE /api/stations/{id}`: starred list.
- `GET /api/search?q=`: Radio Browser (`directory.py`) by name and tag. Hidden as unplayable: HLS streams
  (e.g. BBC Radio 6 Music), over 192 kbps, failed last health check. 502 if the directory is unreachable.
- `POST /api/play` | `/api/pause` | `/api/stop`: each returns the new status. Pause keeps the decoder running and drops
  samples (resume is instant and live). Stop ends the decoder thread and closes the connection.
- `POST /api/volume {"value": 0..1}`: runtime gain, clamped to `MAX_VOLUME`. Resets to `VOLUME` on app restart.
- `POST /api/disconnect`: asks the daemon (`127.0.0.1:8000/api/apps/stop-current-app`) to stop the app, so
  the daemon's state stays correct. Falls back to `self.stop()` if the daemon can't be reached.

A station is `{id, name, url, favicon, codec, bitrate, country}`; `id` is the Radio Browser `stationuuid`.
Starred stations and the last station played live in `~/.local/share/reachy_radio/stations.json` on the
robot (`stations.py`, write-then-rename). The app starts on the last station played (KEXP the first time),
including when the antenna gesture starts it.

Open it at
`http://reachy-mini.local:8043/` or by clicking the app in the Reachy Mini app. Don't use 8042: Pollen's radio uses it.

## Dancing to the music

- `beat.py` (`BeatTracker`): fed every block `StreamPlayer._pump` plays, before volume gain, so volume 0
  still dances. Spectral-flux onsets at 125 Hz, tempo from an averaged autocorrelation (70-160 BPM,
  leaning toward ~115), phase from a comb filter, confidence from how much the tempo peak stands out.
  Reset on every new stream. About 2% of one CM4 core. Click tracks: tempo within 0.3%, phase within 60 ms.
  DJ talk (KEXP airbreak) and noise read low confidence, so the robot holds still.
- `OUTPUT_LATENCY_S` (0.15 s) is the guessed delay from push to speaker. If moves land early or late
  against what you hear, this is the knob.
- `dance.py` (`Dancer`): 50 Hz `set_target(head, antennas, body_yaw)` as offsets from a **fixed** center
  (`HOME_HEAD` = SDK `INIT_HEAD_POSE`, body 0, antennas 0). Fades over 1.5 s; dances only while
  `playing` and in proportion to beat confidence.
  - **Zeroing**: a 1 s min-jerk `goto_target` to center on app start, on every level or pattern change,
    whenever dancing comes to rest (song break, Off, pause, flourish end) and on app stop.
  - Never read center from the sensors: an earlier version captured `get_current_head_pose()` as center
    each time motion started, and gravity sag plus mid-dance restarts walked it to 20° roll / 12° down.
  - Head: a shuffled sequence of *phrases*, each one move from Pollen's `reachy_mini_dances_library`
    (pinned in `pyproject.toml`, already in the robot's apps venv) with random length (4-16 beats),
    mirror, size (80-120%) and sometimes half speed; no move twice in a row; 1-beat crossfades.
    Only calm moves (see `GROOVE_MOVES` / `LIVELY_MOVES`); sharp ones were measured at 135-2000
    deg/beat at Pollen's sizes and left out. Scaled to 35% (Groove) / 50% (Lively), plus a slow
    organic drift, then clamped (6° / 9°, 15 mm) and rate-limited (90°/s, 80 mm/s).
  - Antennas: per-phrase style (sway, slow sway, bounce) plus a small independent wobble per antenna.
    Sent as shared ± spread with inward spread capped at 0.06 rad, so both can never point inward
    (needs spread > 0.08): the on/off gesture can't fire from dancing. Gentle = antennas only.
  - Lively also sways the body (±5°) on some phrases.
- `flourish.py`: Lively only. After 4 s of dead air (beat confidence < 0.2 while playing: DJ talk,
  between songs), at most every 3-6 min, plays a short happy clip from Pollen's emotions library
  (cached HF dataset on the robot) at 60% size with its boops mixed into the radio at radio volume.
- Patterns: `constant`, or `now_and_then` (10 s every 45-75 s, random).
- `POST /api/dance {level?, pattern?}`; `status.dance` has level, pattern, bpm, confidence, moving,
  move (current Pollen move), flourish (current clip).
  Saved in `stations.json` under `dance`; Gentle + Constant by default.
- The mic can't be recorded outside the app (the daemon holds the ALSA device), so motor noise is judged
  by ear.

## Antenna controls (no voice control: dropped on purpose)

| Gesture | Does | Handled by |
|---|---|---|
| **Both** antennas held toward the center for 3 s | Toggle the app: start it if no app is running, stop it if reachy_radio is running. Another app running: ignored. Let go to re-arm. | `service/antenna_service.py` |
| ~~Left antenna held left / right~~ | **Disabled** while the antennas dance (it reads any angle as a push). Code kept in `reachy_radio/antenna.py`; `main.py` no longer starts it. | – |

- Direction convention, from a calibration run: for **both** antennas a push to the user's right reads negative
  and a push to the left reads positive. Index 0 of `present_antenna_joint_positions` is the right antenna.
- Rest angle: with no app running, the daemon parks the antennas at about ±0.175 rad. The app holds them at 0.
  A firm push only gets about 0.17–0.2 rad from rest, so thresholds are 0.1 rad.
- On/off has to run outside the app, because nothing in the app runs while it's stopped. It's a
  stdlib-only script polling the daemon over HTTP, run as a systemd **user** service:
  ```bash
  mkdir -p ~/.config/systemd/user
  ln -sf ~/reachy_radio/service/reachy-radio-antenna.service ~/.config/systemd/user/
  systemctl --user daemon-reload && systemctl --user enable --now reachy-radio-antenna
  sudo loginctl enable-linger pollen   # user runs this one (sudo). Without it the service dies at logout and won't start at boot.
  ```
  Log: `~/.cache/reachy-radio-antenna.log`. The robot has no persistent user journal.
- The gesture uses **absolute** angles (right > +0.08, left < -0.08), with no learned baseline. Measured 2026-12-15:
  - Motor moves between the two rests never cross center: on stop the antennas go 0 → parked about 0.5 s after the
    status reads `null`; on start, parked → 0 about 4 s after `running`.
  - A person pushing inward reaches right +0.12 / left -0.13 from parked, and +0.19 / -0.21 from 0.
  - Two earlier designs failed. Triggering on push alone stopped the app right after starting it (the start move
    looked like a push). A learned baseline can't tell a motor move from a person holding, because both are
    steady within 0.002 rad.

## Gotchas hit so far

- **Power loss right after an install leaves empty files.** The robot lost power during an apt run.
  After reboot, the editable install's `.pth` and `top_level.txt` were empty, which gives
  `No module named reachy_radio`. Fix: `cd ~/reachy_radio && rm -rf reachy_radio.egg-info build &&
  /venvs/apps_venv/bin/pip install --force-reinstall --no-deps -e .`. Keep the robot on power for installs.
- **Don't `python -m reachy_radio.main` from `~`.** The repo folder `~/reachy_radio` shadows the package
  as a namespace package. Run from `/tmp` (or anywhere else).
- **Ctrl-C prints `RuntimeError: release unlocked lock`.** This is a SIGINT landing inside
  `stop_event.wait()`. Cleanup still runs. Cosmetic only.
- Measured on CM4 while playing and dancing (PyAV decoding in-process): radio app ~33% of one core,
  ~125 MB RSS. The daemon itself idles at ~90%.
- Pollen's own `reachy_mini_radio` app is also installed in the apps venv. It's a separate app; don't confuse the two.

## What to check on hardware

- Volume: `VOLUME = 0.6` in `main.py` hasn't been checked on the real speaker. Start low (child user; cap still an open question in `plan.md`).
- Stutter or gaps: the player's real-time pacing (`LEAD_S` in `main.py`) isn't keeping the SDK queue fed. Raise `LEAD_S`.
- `[radio] decoder ended (stream failed: …)` while it should be playing: the stream or network failed; the reason is in the line.
- CPU: watch `top` on the CM4 while it plays (AAC-LC 160k was chosen to keep decode cheap).
