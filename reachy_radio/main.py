"""Reachy Radio: streams an internet radio station out of Reachy Mini's speaker.

Start the app -> the last station played (KEXP the first time) plays. Stop the app -> it stops.
Stations are starred and switched from the page; see stations.py.

Audio path:
    ffmpeg (subprocess)  --raw float32 PCM-->  reader thread  --gain-->  push_audio_sample()

ffmpeg does the network + AAC decoding + resampling in its own process, so the
Python side only moves bytes. Killing that process is how "stop" works: nothing
keeps buffering in the background.
"""

import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
from reachy_mini import ReachyMini, ReachyMiniApp

from fastapi import HTTPException

from reachy_radio import directory
from reachy_radio.beat import BeatTracker
from reachy_radio.dance import Dancer
from reachy_radio.flourish import Flourishes
from reachy_radio.stations import StationStore, clean

# Software gain applied to every sample (1.0 = stream's own level). Starting value;
# the status page can change it while the app runs, between 0 and MAX_VOLUME.
VOLUME = 0.6
MAX_VOLUME = 1.0

# Format push_audio_sample() expects (reachy_mini.media.audio_base.AudioBase):
# float32, 16 kHz. Mono (n,) arrays are duplicated to the 2 output channels by the SDK.
SAMPLE_RATE = 16000
BLOCK_SAMPLES = 1024  # 64 ms per push
BLOCK_BYTES = BLOCK_SAMPLES * 4  # float32 = 4 bytes

# The daemon's own app API. "Disconnect" goes through it so the daemon's app state stays correct.
DAEMON_STOP_APP_URL = "http://127.0.0.1:8000/api/apps/stop-current-app"


# Status page served by the SDK from ./static. Its mtime tells open pages to reload after a deploy:
# the Reachy Mini app keeps the panel's document alive, so old JS would keep polling new data otherwise.
# Absent in a checkout where the page hasn't been built yet (web/ builds into static/).
PAGE_FILE = Path(__file__).parent / "static" / "index.html"
PAGE_VERSION = int(PAGE_FILE.stat().st_mtime) if PAGE_FILE.exists() else 0


class StreamPlayer:
    """Runs one ffmpeg decoder for one station and feeds the robot speaker.

    States: stopped -> connecting -> playing <-> paused.
    - pause: the decoder keeps running but samples are dropped, so resume is instant and live.
    - stop: the decoder is killed (no network traffic); play starts a fresh one.
    """

    def __init__(self, reachy_mini: ReachyMini, station: dict, tracker: BeatTracker):
        self.reachy_mini = reachy_mini
        self.station = station
        self.tracker = tracker  # hears every block we play (pre-volume, so volume 0 still dances)
        self.overlay = np.zeros(0, dtype=np.float32)  # flourish sounds, mixed over the radio
        self.volume = VOLUME
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self.lock = threading.Lock()  # web requests and the app thread both call play/stop
        self.paused = False
        # Read by the status page. "connecting" until the first audio block arrives.
        self.state = "stopped"
        self.playing_since: float | None = None

    def play(self) -> None:
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.paused = False
                if self.playing_since is not None:
                    self.state = "playing"
                return
            self.paused = False
            self.playing_since = None
            self.state = "connecting"
            self.tracker.reset()  # new stream: the old tempo means nothing
            self.proc = subprocess.Popen(
                [
                    "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                    # Survive short network drops instead of ending the stream.
                    "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
                    # -re: read at real-time speed. push_audio_sample() does not block,
                    # so ffmpeg's pacing is what keeps us from flooding the speaker queue.
                    "-re",
                    "-i", self.station["url"],
                    "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1",
                ],
                stdout=subprocess.PIPE,
            )
            self.thread = threading.Thread(target=self._pump, args=(self.proc,), daemon=True)
            self.thread.start()

    def tune(self, station: dict) -> None:
        """Switch to another station and play it (also from paused or stopped)."""
        self.stop()
        self.station = station
        self.play()

    def pause(self) -> None:
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.paused = True
                self.state = "paused"

    def set_overlay(self, audio: np.ndarray) -> None:
        """Mix `audio` (16 kHz mono float32) over the radio from the next block; replaces any pending."""
        self.overlay = audio

    def set_volume(self, value: float) -> None:
        self.volume = min(max(value, 0.0), MAX_VOLUME)

    def _pump(self, proc: subprocess.Popen) -> None:
        assert proc.stdout
        while True:
            raw = proc.stdout.read(BLOCK_BYTES)  # blocks until ffmpeg has 64 ms ready
            if len(raw) < 4:
                break  # ffmpeg exited (stopped, or the stream failed)
            if self.playing_since is None:
                self.playing_since = time.time()
                if not self.paused:
                    self.state = "playing"
            if self.paused:
                continue  # keep draining so ffmpeg stays live; just don't play it
            samples = np.frombuffer(raw[: len(raw) - len(raw) % 4], dtype=np.float32)
            out = samples * self.volume
            overlay = self.overlay
            if len(overlay):
                n = min(len(overlay), len(out))
                out[:n] += overlay[:n] * self.volume
                self.overlay = overlay[n:]
            self.reachy_mini.media.push_audio_sample(np.clip(out, -1.0, 1.0))
            self.tracker.feed(samples)
        print(f"[radio] decoder ended (exit code {proc.poll()})")
        with self.lock:
            if self.proc is proc:  # a newer play() may already have replaced it
                self.state = "stopped"
                self.playing_since = None

    def stop(self) -> None:
        with self.lock:
            proc, thread = self.proc, self.thread
            if proc and proc.poll() is None:
                proc.kill()  # closes stdout, which ends _pump
                proc.wait()
        if thread:
            thread.join(timeout=2)


class ReachyRadio(ReachyMiniApp):
    # Status page (reachy_radio/static/index.html), shown when the app is opened in the Reachy Mini app.
    # 8042 is taken by Pollen's reachy_mini_radio.
    custom_app_url: str | None = "http://0.0.0.0:8043"
    # "local" = GStreamer audio in this process (the SDK 1.16+ name; the older
    # "gstreamer_no_video" is deprecated). We never read camera frames.
    request_media_backend: str | None = "local"

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event):
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg not found on PATH; install it (apt install ffmpeg / brew install ffmpeg)")

        store = StationStore()
        reachy_mini.media.start_playing()
        tracker = BeatTracker()
        player = StreamPlayer(reachy_mini, store.current(), tracker)
        dancer = Dancer(
            reachy_mini,
            tracker,
            is_playing=lambda: player.state == "playing",
            flourishes=Flourishes(set_overlay=player.set_overlay),
        )
        dancer.configure(**store.dance)
        api = self.settings_app

        @api.get("/api/status")
        def status() -> dict:
            return {
                "station": player.station,
                "state": player.state,
                # Seconds, not a timestamp: the browser's clock isn't the robot's.
                "on_air_seconds": None if player.playing_since is None else time.time() - player.playing_since,
                "volume": player.volume,
                "max_volume": MAX_VOLUME,
                "dance": dancer.status(),
                # Changes on every deploy; an open page reloads itself when it sees a new value.
                "page_version": PAGE_VERSION,
            }

        @api.post("/api/play")
        def play() -> dict:
            player.play()
            return status()

        @api.post("/api/tune")
        def tune(body: dict) -> dict:
            station = clean(body)
            player.tune(station)
            store.set_last(station)
            return status()

        @api.get("/api/stations")
        def stations() -> dict:
            return {"favorites": store.favorites}

        @api.post("/api/stations")
        def star(body: dict) -> dict:
            return {"favorites": store.add(clean(body))}

        @api.delete("/api/stations/{station_id}")
        def unstar(station_id: str) -> dict:
            return {"favorites": store.remove(station_id)}

        @api.get("/api/search")
        def search(q: str) -> dict:
            text = q.strip()
            if len(text) < 2:
                return {"results": []}
            try:
                return {"results": directory.search(text)}
            except OSError as e:
                raise HTTPException(status_code=502, detail=f"station directory unreachable: {e}")

        @api.post("/api/pause")
        def pause() -> dict:
            player.pause()
            return status()

        @api.post("/api/stop")
        def stop() -> dict:
            player.stop()
            return status()

        @api.post("/api/volume")
        def volume(body: dict) -> dict:
            player.set_volume(float(body["value"]))
            return status()

        @api.post("/api/dance")
        def dance(body: dict) -> dict:
            try:
                dancer.configure(level=body.get("level"), pattern=body.get("pattern"))
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))
            store.set_dance(dancer.level, dancer.pattern)
            return status()

        @api.post("/api/disconnect")
        def disconnect() -> dict:
            # Respond first; the daemon then stops this process, which ends the page's server too.
            threading.Thread(target=self._stop_via_daemon, daemon=True).start()
            return {"ok": True}

        # Left-antenna volume (antenna.AntennaVolume) is off while the antennas dance: it reads any
        # antenna angle as a push. Kept for later; re-enable by starting it here instead of dancing.

        print(f"[radio] playing {player.station['name']} ({player.station['url']})")
        player.play()
        dancer.start()
        try:
            stop_event.wait()
        finally:
            dancer.stop()
            player.stop()
            reachy_mini.media.stop_playing()  # tears down the pipeline, dropping queued audio
            print("[radio] stopped")

    def _stop_via_daemon(self) -> None:
        time.sleep(0.3)
        try:
            urllib.request.urlopen(urllib.request.Request(DAEMON_STOP_APP_URL, method="POST"), timeout=5)
        except OSError as e:
            # Run by hand (python -m), not by the daemon: stop ourselves.
            print(f"[radio] daemon stop failed ({e}); stopping locally")
            self.stop()


if __name__ == "__main__":
    app = ReachyRadio()
    try:
        app.wrapped_run()
    except KeyboardInterrupt:
        app.stop()
