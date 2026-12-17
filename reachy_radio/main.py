"""Reachy Radio: streams an internet radio station out of Reachy Mini's speaker.

Start the app -> the last station played (KEXP the first time) plays. Stop the app -> it stops.
Stations are starred and switched from the page; see stations.py.

Audio path:
    PyAV (decode.py)  --16 kHz mono float32-->  decoder thread  --pace + gain-->  push_audio_sample()

PyAV (FFmpeg's libraries inside the `av` wheel) does the network, decoding and resampling, so
no system ffmpeg is needed. "Stop" ends the decoder thread and closes the connection.
"""

import threading
import time
import urllib.request
from pathlib import Path

import av
import numpy as np
from reachy_mini import ReachyMini, ReachyMiniApp

from fastapi import HTTPException

from reachy_radio import directory
from reachy_radio.beat import BeatTracker
from reachy_radio.dance import Dancer
from reachy_radio.decode import SAMPLE_RATE, open_stream, stream_samples
from reachy_radio.flourish import Flourishes
from reachy_radio.stations import StationStore, clean

# Software gain applied to every sample (1.0 = stream's own level). Starting value;
# the status page can change it while the app runs, between 0 and MAX_VOLUME.
VOLUME = 0.6
MAX_VOLUME = 1.0

# Format push_audio_sample() expects (reachy_mini.media.audio_base.AudioBase):
# float32, 16 kHz (decode.SAMPLE_RATE). Mono (n,) arrays are duplicated to the 2 output channels.
BLOCK_SAMPLES = 1024  # 64 ms per push
BLOCK_S = BLOCK_SAMPLES / SAMPLE_RATE
# push_audio_sample() doesn't block, so the decoder thread paces itself to real time, staying this
# far ahead of the speaker. Same as ffmpeg -re's default initial burst, which this replaced: the
# dance sync (beat.OUTPUT_LATENCY_S) was tuned against it.
LEAD_S = 0.5

# The daemon's own app API. "Disconnect" goes through it so the daemon's app state stays correct.
DAEMON_STOP_APP_URL = "http://127.0.0.1:8000/api/apps/stop-current-app"


# Status page served by the SDK from ./static. Its mtime tells open pages to reload after a deploy:
# the Reachy Mini app keeps the panel's document alive, so old JS would keep polling new data otherwise.
# Absent in a checkout where the page hasn't been built yet (web/ builds into static/).
PAGE_FILE = Path(__file__).parent / "static" / "index.html"
PAGE_VERSION = int(PAGE_FILE.stat().st_mtime) if PAGE_FILE.exists() else 0


class _Session:
    """One decoder thread for one station. `stop` asks it to end; it checks between chunks."""

    def __init__(self, url: str):
        self.url = url
        self.stop = threading.Event()
        self.thread: threading.Thread | None = None

    @property
    def live(self) -> bool:
        return self.thread is not None and self.thread.is_alive() and not self.stop.is_set()


class StreamPlayer:
    """Runs one decoder thread for one station and feeds the robot speaker.

    States: stopped -> connecting -> playing <-> paused.
    - pause: the decoder keeps running but samples are dropped, so resume is instant and live.
    - stop: the decoder ends and closes the connection; play starts a fresh one.
    """

    def __init__(self, reachy_mini: ReachyMini, station: dict, tracker: BeatTracker):
        self.reachy_mini = reachy_mini
        self.station = station
        self.tracker = tracker  # hears every block we play (pre-volume, so volume 0 still dances)
        self.overlay = np.zeros(0, dtype=np.float32)  # flourish sounds, mixed over the radio
        self.volume = VOLUME
        self.session: _Session | None = None
        self.lock = threading.Lock()  # web requests and the app thread both call play/stop
        self.paused = False
        # Read by the status page. "connecting" until the first audio block arrives.
        self.state = "stopped"
        self.playing_since: float | None = None

    def play(self) -> None:
        with self.lock:
            if self.session and self.session.live:
                self.paused = False
                if self.playing_since is not None:
                    self.state = "playing"
                return
            self.paused = False
            self.playing_since = None
            self.state = "connecting"
            self.tracker.reset()  # new stream: the old tempo means nothing
            session = _Session(self.station["url"])
            session.thread = threading.Thread(target=self._pump, args=(session,), daemon=True)
            self.session = session
            session.thread.start()

    def tune(self, station: dict) -> None:
        """Switch to another station and play it (also from paused or stopped)."""
        self.stop()
        self.station = station
        self.play()

    def pause(self) -> None:
        with self.lock:
            if self.session and self.session.live:
                self.paused = True
                self.state = "paused"

    def set_overlay(self, audio: np.ndarray) -> None:
        """Mix `audio` (16 kHz mono float32) over the radio from the next block; replaces any pending."""
        self.overlay = audio

    def set_volume(self, value: float) -> None:
        self.volume = min(max(value, 0.0), MAX_VOLUME)

    def _pump(self, session: _Session) -> None:
        reason = "stopped"
        try:
            with open_stream(session.url) as container:
                pending = np.zeros(0, dtype=np.float32)
                started: float | None = None
                sent = 0  # blocks pushed (or dropped while paused) since the stream started
                for chunk in stream_samples(container):
                    if session.stop.is_set():
                        break
                    pending = np.concatenate([pending, chunk])
                    while len(pending) >= BLOCK_SAMPLES:
                        block, pending = pending[:BLOCK_SAMPLES], pending[BLOCK_SAMPLES:]
                        if started is None:
                            started = time.monotonic()
                        # Real-time pacing: wait until this block is within LEAD_S of being heard.
                        # Paused blocks are paced and dropped too, so resume is live, not caught up.
                        wait = started + sent * BLOCK_S - LEAD_S - time.monotonic()
                        if wait > 0 and session.stop.wait(wait):
                            break
                        sent += 1
                        self._play_block(block)
                    if session.stop.is_set():
                        break
                else:
                    reason = "stream ended"
        except av.FFmpegError as e:
            reason = f"stream failed: {e}"
        print(f"[radio] decoder ended ({reason})")
        with self.lock:
            if self.session is session:  # a newer play() may already have replaced it
                self.state = "stopped"
                self.playing_since = None

    def _play_block(self, samples: np.ndarray) -> None:
        if self.playing_since is None:
            self.playing_since = time.time()
            if not self.paused:
                self.state = "playing"
        if self.paused:
            return  # keep the decoder live; just don't play it
        out = samples * self.volume
        overlay = self.overlay
        if len(overlay):
            n = min(len(overlay), len(out))
            out[:n] += overlay[:n] * self.volume
            self.overlay = overlay[n:]
        self.reachy_mini.media.push_audio_sample(np.clip(out, -1.0, 1.0))
        self.tracker.feed(samples)

    def stop(self) -> None:
        with self.lock:
            session = self.session
            if session:
                session.stop.set()
                self.state = "stopped"  # right away, even if a stalled read keeps the thread a while
                self.playing_since = None
        # A stalled network read only notices after STREAM_TIMEOUT; don't hold the caller that long.
        if session and session.thread:
            session.thread.join(timeout=2)


class ReachyRadio(ReachyMiniApp):
    # Status page (reachy_radio/static/index.html), shown when the app is opened in the Reachy Mini app.
    # 8042 is taken by Pollen's reachy_mini_radio.
    custom_app_url: str | None = "http://0.0.0.0:8043"
    # "local" = GStreamer audio in this process (the SDK 1.16+ name; the older
    # "gstreamer_no_video" is deprecated). We never read camera frames.
    request_media_backend: str | None = "local"

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event):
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
            player.stop()
            reachy_mini.media.stop_playing()  # tears down the pipeline, dropping queued audio
            dancer.stop()  # music is already off; the robot eases out and settles (~2.5 s)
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
