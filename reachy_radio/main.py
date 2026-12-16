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

import numpy as np
from reachy_mini import ReachyMini, ReachyMiniApp

# -----------------------------------------------------------------------------
# Stations. Add more entries here later; `keyword` is reserved for voice control.
# KEXP official URLs: https://kexp.org/streaming-urls (no MP3 offered anymore).
# AAC-LC 160k is cheaper to decode than the 64k HE-AACv2 stream (no SBR/PS).
# -----------------------------------------------------------------------------
STATIONS = [
    {"name": "KEXP", "keyword": "kexp", "url": "https://kexp.streamguys1.com/kexp160.aac"},
]

# Software gain applied to every sample (1.0 = stream's own level).
VOLUME = 0.6

# Format push_audio_sample() expects (reachy_mini.media.audio_base.AudioBase):
# float32, 16 kHz. Mono (n,) arrays are duplicated to the 2 output channels by the SDK.
SAMPLE_RATE = 16000
BLOCK_SAMPLES = 1024  # 64 ms per push
BLOCK_BYTES = BLOCK_SAMPLES * 4  # float32 = 4 bytes


class StreamPlayer:
    """Runs one ffmpeg decoder for one station and feeds the robot speaker."""

    def __init__(self, reachy_mini: ReachyMini, url: str):
        self.reachy_mini = reachy_mini
        self.url = url
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None
        # Read by the status page. "connecting" until the first audio block arrives.
        self.state = "stopped"
        self.playing_since: float | None = None

    def start(self) -> None:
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
        self.thread = threading.Thread(target=self._pump, daemon=True)
        self.thread.start()

    def _pump(self) -> None:
        assert self.proc and self.proc.stdout
        stdout = self.proc.stdout
        while True:
            raw = stdout.read(BLOCK_BYTES)  # blocks until ffmpeg has 64 ms ready
            if len(raw) < 4:
                break  # ffmpeg exited (stopped, or the stream failed)
            if self.playing_since is None:
                self.playing_since = time.time()
                self.state = "playing"
            samples = np.frombuffer(raw[: len(raw) - len(raw) % 4], dtype=np.float32)
            self.reachy_mini.media.push_audio_sample(np.clip(samples * VOLUME, -1.0, 1.0))
        print(f"[radio] decoder ended (exit code {self.proc.poll()})")
        self.state = "stopped"
        self.playing_since = None

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.kill()  # closes stdout, which ends _pump
            self.proc.wait()
        if self.thread:
            self.thread.join(timeout=2)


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

        @self.settings_app.get("/api/status")
        def status() -> dict:
            return {
                "station": station["name"],
                "state": player.state,
                # Seconds, not a timestamp: the browser's clock isn't the robot's.
                "on_air_seconds": None if player.playing_since is None else time.time() - player.playing_since,
                "volume": VOLUME,
            }

        print(f"[radio] playing {station['name']} ({station['url']})")
        player.start()
        try:
            stop_event.wait()
        finally:
            player.stop()
            reachy_mini.media.stop_playing()  # tears down the pipeline, dropping queued audio
            print("[radio] stopped")


if __name__ == "__main__":
    app = ReachyRadio()
    try:
        app.wrapped_run()
    except KeyboardInterrupt:
        app.stop()
