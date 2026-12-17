"""Beat tracking on the audio we're about to play, in plain numpy (no librosa on the CM4).

feed() gets every 64 ms block StreamPlayer pushes to the speaker:
1. Onset envelope: log-magnitude spectral flux, one value per 8 ms hop (125 Hz).
2. Every UPDATE_S, over the last WINDOW_S of envelope:
   - clean it: subtract a 0.25 s moving average and keep the positive part, so onsets are peaks;
   - tempo: autocorrelation at each beat period plus half its value at twice the period
     (a real beat repeats), averaged over updates so it doesn't flicker, weighted toward
     ~115 BPM so a track at 120 isn't read as 60 or 240, then refined between integer lags;
   - phase: the offset whose comb of beats (every period) sums the most onset energy;
   - confidence: how far the tempo peak stands above the rest, mapped to 0..1. Measured on
     recordings: house and click tracks score 3.7-5.5, DJ talk 1.8-3.4, noise ~2.

Times are time.monotonic() of when a block was pushed, plus OUTPUT_LATENCY_S: roughly when it
comes out of the speaker.
"""

import threading
import time

import numpy as np

SAMPLE_RATE = 16000
FRAME = 512
HOP = 128
ENV_RATE = SAMPLE_RATE / HOP
WINDOW_S = 8.0
UPDATE_S = 1.0
ACF_SMOOTHING = 0.15  # weight of each new update in the running autocorrelation
MIN_BPM, MAX_BPM = 70.0, 160.0
PREFERRED_BPM = 115.0
# Peak prominence (in standard deviations) mapped to confidence 0 -> 1.
CONFIDENCE_FROM, CONFIDENCE_TO = 3.0, 4.5
# Push -> speaker: GStreamer sink buffer (50 ms, reachy_mini/media/audio_gstreamer.py) plus the
# appsrc queue that the player's real-time pacing keeps short (main.LEAD_S). Tuned by eye on the robot.
OUTPUT_LATENCY_S = 0.15

_WINDOW = np.hanning(FRAME).astype(np.float32)
_LAGS = np.arange(int(ENV_RATE * 60 / MAX_BPM), int(ENV_RATE * 60 / MIN_BPM) + 1)
_PRIOR = np.exp(-0.5 * (np.log2(60 * ENV_RATE / _LAGS / PREFERRED_BPM) / 0.6) ** 2)
_SIZE = int(WINDOW_S * ENV_RATE)
_MEAN_KERNEL = np.ones(int(ENV_RATE * 0.25) | 1) / (int(ENV_RATE * 0.25) | 1)


class BeatTracker:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        """Forget everything (new station, stop): the old tempo says nothing about the next song."""
        with self.lock:
            self._tail = np.zeros(0, dtype=np.float32)  # samples not yet framed
            self._prev_spectrum: np.ndarray | None = None
            self._flux = np.zeros(_SIZE, dtype=np.float32)
            self._times = np.zeros(_SIZE)
            self._filled = 0
            self._next_update = 0.0
            self._acf: np.ndarray | None = None
            self.bpm: float | None = None
            self.confidence = 0.0
            self.beat_time: float | None = None  # monotonic time of a recent beat, as heard

    def feed(self, samples: np.ndarray) -> None:
        heard_at = time.monotonic() + OUTPUT_LATENCY_S
        with self.lock:
            audio = np.concatenate([self._tail, samples])
            n = max(0, (len(audio) - FRAME) // HOP + 1)
            if n == 0:
                self._tail = audio
                return
            idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
            spectra = np.log1p(10 * np.abs(np.fft.rfft(audio[idx] * _WINDOW, axis=1)))
            prev = spectra[:1] if self._prev_spectrum is None else self._prev_spectrum[None, :]
            flux = np.maximum(np.diff(np.vstack([prev, spectra]), axis=0), 0).sum(axis=1)
            self._prev_spectrum = spectra[-1]
            self._tail = audio[n * HOP :]

            # Each frame's center, counted back from the end of the block just pushed.
            centers = np.arange(n) * HOP + FRAME // 2
            self._flux = np.concatenate([self._flux[n:], flux.astype(np.float32)])
            self._times = np.concatenate([self._times[n:], heard_at - (len(audio) - centers) / SAMPLE_RATE])
            self._filled = min(self._filled + n, _SIZE)

            if self._filled == _SIZE and heard_at >= self._next_update:
                self._next_update = heard_at + UPDATE_S
                self._estimate()

    def _estimate(self) -> None:
        env = np.maximum(self._flux - np.convolve(self._flux, _MEAN_KERNEL, "same"), 0)
        centered = env - env.mean()
        energy = float(np.dot(centered, centered))
        if energy <= 1e-9:
            self.confidence = 0.0
            return
        acf = np.array([np.dot(centered[:-lag], centered[lag:]) for lag in range(1, 2 * _LAGS[-1] + 2)]) / energy
        harmonic = acf[_LAGS - 1] + 0.5 * acf[2 * _LAGS - 1]
        self._acf = harmonic if self._acf is None else (1 - ACF_SMOOTHING) * self._acf + ACF_SMOOTHING * harmonic
        avg = self._acf

        best = int(np.argmax(avg * _PRIOR))
        shift = 0.0
        if 0 < best < len(_LAGS) - 1:
            a, b, c = avg[best - 1], avg[best], avg[best + 1]
            if a - 2 * b + c != 0:
                shift = 0.5 * (a - c) / (a - 2 * b + c)
        period = _LAGS[best] + shift

        # Phase: the offset in [0, period) whose beats line up with the most onset energy.
        p = int(round(period))
        positions = len(env) - 1 - np.arange(p)[:, None] - p * np.arange(len(env) // p)[None, :]
        offset = int(np.argmax(env[positions].sum(axis=1)))

        prominence = (avg[best] - np.median(avg)) / (avg.std() + 1e-9)
        self.bpm = 60 * ENV_RATE / period
        self.confidence = float(np.clip((prominence - CONFIDENCE_FROM) / (CONFIDENCE_TO - CONFIDENCE_FROM), 0, 1))
        self.beat_time = float(self._times[len(env) - 1 - offset])

    def snapshot(self) -> tuple[float | None, float | None, float]:
        """(bpm, beat_time, confidence) for the dancer."""
        with self.lock:
            return self.bpm, self.beat_time, self.confidence
