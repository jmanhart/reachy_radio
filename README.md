---
title: Reachy Radio
emoji: 📻
colorFrom: red
colorTo: blue
sdk: static
pinned: false
short_description: Internet radio through Reachy Mini's speaker, with dancing
tags:
 - reachy_mini
 - reachy_mini_python_app
---

<p align="center">
  <img src="docs/logo.svg" width="112" alt="Reachy Radio logo: Reachy Mini's head">
</p>

<h1 align="center">Reachy Radio</h1>

<p align="center">Internet radio out of your Reachy Mini's speaker, and a robot that dances to it.</p>

## What it does

- **Plays any internet radio station** through the robot's speaker. Starts on KEXP; search
  thousands more (via [Radio Browser](https://www.radio-browser.info)) and save your favorites.
- **Dances in time with the music.** Gentle (antennas only), Groove (head and antennas) or
  Lively (a bit more, still mellow). It listens for the beat and holds still during talk.
- **Controls from any browser:** the Reachy Mini app's panel, or your phone on the same Wi-Fi.
  Play/pause, stop, volume, search, saved stations, dance level.
- **Antenna gesture (optional):** hold both antennas toward the center for 3 seconds to turn the
  radio on or off without a screen.

## Install

Built for the **Reachy Mini Wireless**: the app runs on the robot itself, so audio comes out of
its speaker.

**From the app store:** in the Reachy Mini app, open **Applications → Discover apps**, find
**reachy_radio** ([Space](https://huggingface.co/spaces/manhart/reachy_radio)) and install it.

**From source** (to hack on it): you need SSH access to the robot (`pollen@reachy-mini.local`) and,
on your computer, Node 20.19+ to build the page.

```bash
# 1. Get the code, build the page and copy it to the robot
git clone https://github.com/jmanhart/reachy_radio.git
cd reachy_radio
scripts/deploy.sh

# 2. Install it into the robot's apps environment (first time only)
ssh pollen@reachy-mini.local '/venvs/apps_venv/bin/pip install -e ~/reachy_radio'
```

If `reachy-mini.local` doesn't resolve, use the robot's IP: `ROBOT=pollen@<ip> scripts/deploy.sh`.

## Use it

1. Open the **Reachy Mini app**, find **reachy_radio** under Applications and press **Start**.
2. Click it to open the controls in the side panel, or go to **http://reachy-mini.local:8043/**
   on your phone.
3. Search for a station, tap it to play, tap ☆ to save it. Flip the Dance switch for moves.

It starts at 60% volume, so you may want to turn it down first.

### Optional: antenna on/off

A separate background service, not part of the app, so installing the app doesn't set it up.
Run on the robot once (the last line needs `sudo`):

```bash
mkdir -p ~/.config/systemd/user
ln -sf ~/reachy_radio/service/reachy-radio-antenna.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user enable --now reachy-radio-antenna
sudo loginctl enable-linger pollen   # keeps it running after logout and across reboots
```

## Update

Store installs: **Update** in the Reachy Mini app. From source:

```bash
git pull && scripts/deploy.sh   # rebuilds, copies, and restarts the app if it's running
```

## Publish a new version

```bash
scripts/publish.sh   # uploads the committed repo to the Hugging Face Space (needs `hf auth login`)
```

## Develop

- `reachy_radio/`: the Python app (player, station directory, beat tracking, dancing, HTTP API).
- `web/`: the control page (React + TypeScript + Vite, styled with
  [manhart-ui](https://github.com/jmanhart/manhart-ui)). `pnpm -C web build` writes
  `reachy_radio/static/` (committed, so store installs get the page), which the app serves on port 8043.
- `service/`: the antenna on/off watcher.
