"""Reachy Radio: streams an internet radio station out of Reachy Mini's speaker.

Step 1 (current): start the app -> KEXP plays. Stop the app -> it stops.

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

from reachy_radio.antenna import AntennaButton
from reachy_radio.mic import MicCapture

# -----------------------------------------------------------------------------
# Stations. Add more entries here later; `keyword` is reserved for voice control.
# KEXP official URLs: https://kexp.org/streaming-urls (no MP3 offered anymore).
# AAC-LC 160k is cheaper to decode than the 64k HE-AACv2 stream (no SBR/PS).
# -----------------------------------------------------------------------------
STATIONS = [
    {"name": "KEXP", "keyword": "kexp", "url": "https://kexp.streamguys1.com/kexp160.aac"},
]

# Software gain applied to every sample (1.0 = stream's own level). Starting value;
# the status page can change it while the app runs, between 0 and MAX_VOLUME.
VOLUME = 0.6
MAX_VOLUME = 1.0

# Antenna press = "listening": the radio drops to DUCK_GAIN of its volume for LISTEN_SECONDS so a
# voice command can be heard (voice recognition comes later). Another press restarts the window.
DUCK_GAIN = 0.25
LISTEN_SECONDS = 8.0

# Format push_audio_sample() expects (reachy_mini.media.audio_base.AudioBase):
# float32, 16 kHz. Mono (n,) arrays are duplicated to the 2 output channels by the SDK.
SAMPLE_RATE = 16000
BLOCK_SAMPLES = 1024  # 64 ms per push
BLOCK_BYTES = BLOCK_SAMPLES * 4  # float32 = 4 bytes

# The daemon's own app API. "Disconnect" goes through it so the daemon's app state stays correct.
DAEMON_STOP_APP_URL = "http://127.0.0.1:8000/api/apps/stop-current-app"


# Status page served by the SDK from ./static. Its mtime tells open pages to reload after a deploy:
# the Reachy Mini app keeps the panel's document alive, so old JS would keep polling new data otherwise.
PAGE_FILE = Path(__file__).parent / "static" / "index.html"
PAGE_VERSION = int(PAGE_FILE.stat().st_mtime)


class StreamPlayer:
    """Runs one ffmpeg decoder for one station and feeds the robot speaker.

    States: stopped -> connecting -> playing <-> paused.
    - pause: the decoder keeps running but samples are dropped, so resume is instant and live.
    - stop: the decoder is killed (no network traffic); play starts a fresh one.
    """

    def __init__(self, reachy_mini: ReachyMini, url: str):
        self.reachy_mini = reachy_mini
        self.url = url
        self.volume = VOLUME
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        self.lock = threading.Lock()  # web requests and the app thread both call play/stop
        self.paused = False
        self.listen_until = 0.0  # time.time() deadline; 0 = not listening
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
            self.proc = subprocess.Popen(
                [
                    "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                    # Survive short network drops instead of ending the stream.
                    "-reconnect", "1", "-reconnect_streamed", "1", "-reconnect_delay_max", "5",
                    # -re: read at real-time speed. push_audio_sample() does not block,
                    # so ffmpeg's pacing is what keeps us from flooding the speaker queue.
                    "-re",
                    "-i", self.url,
                    "-vn", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1",
                ],
                stdout=subprocess.PIPE,
            )
            self.thread = threading.Thread(target=self._pump, args=(self.proc,), daemon=True)
            self.thread.start()

    def pause(self) -> None:
        with self.lock:
            if self.proc and self.proc.poll() is None:
                self.paused = True
                self.state = "paused"

    def set_volume(self, value: float) -> None:
        self.volume = min(max(value, 0.0), MAX_VOLUME)

    def start_listening(self) -> None:
        self.listen_until = time.time() + LISTEN_SECONDS

    def listening_seconds_left(self) -> float:
        return max(0.0, self.listen_until - time.time())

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
            gain = self.volume * (DUCK_GAIN if time.time() < self.listen_until else 1.0)
            self.reachy_mini.media.push_audio_sample(np.clip(samples * gain, -1.0, 1.0))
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

        station = STATIONS[0]
        reachy_mini.media.start_playing()
        player = StreamPlayer(reachy_mini, station["url"])
        api = self.settings_app

        @api.get("/api/status")
        def status() -> dict:
            return {
                "station": station["name"],
                "state": player.state,
                # Seconds, not a timestamp: the browser's clock isn't the robot's.
                "on_air_seconds": None if player.playing_since is None else time.time() - player.playing_since,
                "volume": player.volume,
                "max_volume": MAX_VOLUME,
                "listening_seconds": player.listening_seconds_left(),
                # Changes on every deploy; an open page reloads itself when it sees a new value.
                "page_version": PAGE_VERSION,
            }

        @api.post("/api/play")
        def play() -> dict:
            player.play()
            return status()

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

        @api.post("/api/disconnect")
        def disconnect() -> dict:
            # Respond first; the daemon then stops this process, which ends the page's server too.
            threading.Thread(target=self._stop_via_daemon, daemon=True).start()
            return {"ok": True}

        mic = MicCapture(reachy_mini)

        def on_antenna_press() -> None:
            player.start_listening()
            mic.capture(LISTEN_SECONDS)

        antenna = AntennaButton(reachy_mini, on_press=on_antenna_press)

        print(f"[radio] playing {station['name']} ({station['url']})")
        player.play()
        mic.start()
        antenna.start()
        try:
            stop_event.wait()
        finally:
            antenna.stop()
            mic.stop()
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
