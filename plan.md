# Reachy Radio: plan

## Goal
An internet radio for Reachy Mini Wireless that runs unattended on the CM4. Network traffic: the stream itself, plus station-directory (Radio Browser) lookups only when someone searches.

## Step 1 (done): play KEXP
- Stations: starred list + last played in `stations.json` on the robot (`stations.py`); KEXP is the starting favorite.
- KEXP no longer offers MP3 (https://kexp.org/streaming-urls). This uses the 160k AAC-LC stream,
  which is cheaper to decode than the 64k HE-AACv2 one.
- Audio path: `ffmpeg` subprocess → raw float32 mono 16 kHz on stdout → reader thread → gain
  → `reachy_mini.media.push_audio_sample()`.
  - The format comes from the SDK source (`reachy_mini/media/audio_base.py`): float32, 16 kHz,
    2 output channels. Mono `(n,)` arrays get duplicated by the SDK.
  - `push_audio_sample()` doesn't block, so ffmpeg's `-re` flag is what paces playback to real time.
  - Stop = kill ffmpeg. Nothing buffers in the background.

## Later (not started)
1. Antenna controls (play/stop, volume, next station), matching the Pollen radio's `AntennaButton`.
2. Vosk voice commands ("radio …" wake word, restricted grammar). The Wireless has XMOS hardware echo
   cancellation; the sim falls back to software AEC.
3. Beat-synced dancing with `reachy_mini_dances_library`, plus a dance/chill toggle.
4. DEPLOY.md (scp + `/venvs/apps_venv/bin/pip install`, ffmpeg, Vosk model, journalctl, autostart).

## Open questions
- Starting volume and a hard volume cap for a child user?
