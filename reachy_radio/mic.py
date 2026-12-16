"""Microphone capture for the antenna "listening" window.

The SDK records and plays in one GStreamer pipeline, so the mic is already live once
media.start_playing() runs. A reader thread drains get_audio_sample() all the time (so
the appsink never backs up) and keeps the samples only while a capture window is open.

For now each window is saved to RECORDINGS_DIR as a WAV so we can hear what the mic
actually picked up over the radio. Voice recognition will consume the same samples later.
"""

import threading
import time
import wave
from pathlib import Path

import numpy as np
from reachy_mini import ReachyMini

RECORDINGS_DIR = Path("/tmp/reachy_radio")
KEEP_RECORDINGS = 10


class MicCapture:
    def __init__(self, reachy_mini: ReachyMini):
        self.media = reachy_mini.media
        self.rate = self.media.get_input_audio_samplerate()
        self.stop_event = threading.Event()
        self.thread: threading.Thread | None = None
        self.lock = threading.Lock()
        self.until = 0.0
        self.chunks: list[np.ndarray] = []

    def start(self) -> None:
        RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def capture(self, seconds: float) -> None:
        """Open (or extend) a capture window; it's saved when the window closes."""
        with self.lock:
            self.until = time.time() + seconds

    def _read(self) -> None:
        while not self.stop_event.is_set():
            sample = self.media.get_audio_sample()  # (n, 2) float32, waits up to 20 ms
            with self.lock:
                open_ = time.time() < self.until
                if open_ and sample is not None:
                    self.chunks.append(sample)
                if not open_ and self.chunks:
                    chunks, self.chunks = self.chunks, []
                else:
                    chunks = None
            if chunks:
                self._save(np.concatenate(chunks))
            if sample is None:
                time.sleep(0.01)

    def _save(self, audio: np.ndarray) -> None:
        path = RECORDINGS_DIR / time.strftime("listen-%Y%m%d-%H%M%S.wav")
        pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
        with wave.open(str(path), "wb") as f:
            f.setnchannels(audio.shape[1])
            f.setsampwidth(2)
            f.setframerate(self.rate)
            f.writeframes(pcm.tobytes())
        peak = float(np.abs(audio).max())
        print(f"[radio] saved {path} ({len(audio) / self.rate:.1f} s, peak {peak:.2f})")
        for old in sorted(RECORDINGS_DIR.glob("listen-*.wav"))[:-KEEP_RECORDINGS]:
            old.unlink()

    def stop(self) -> None:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=1)
