"""Audio decoding with PyAV (FFmpeg's libraries, shipped inside the `av` wheel).

No system ffmpeg is needed, so an app-store install works on a stock robot.
Everything comes out as 16 kHz mono float32, the format push_audio_sample() expects.
"""

from collections.abc import Iterator
from pathlib import Path

import av
import certifi
import numpy as np

SAMPLE_RATE = 16000

# The wheel's TLS can't find the system CA store on its own (https streams fail with EIO), so
# point it at certifi's bundle. Reconnect lets short network drops resume instead of ending the stream.
STREAM_OPTIONS = {
    "ca_file": certifi.where(),
    "reconnect": "1",
    "reconnect_streamed": "1",
    "reconnect_delay_max": "5",
}
# Seconds to connect, then seconds a read may stall before the stream counts as dead.
STREAM_TIMEOUT = (10.0, 10.0)


def _resampler() -> av.AudioResampler:
    return av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)


def decode_file(path: Path) -> np.ndarray:
    """A whole (short) file as 16 kHz mono float32."""
    resampler = _resampler()
    chunks = []
    with av.open(str(path)) as container:
        for frame in container.decode(audio=0):
            chunks.extend(out.to_ndarray()[0] for out in resampler.resample(frame))
    chunks.extend(out.to_ndarray()[0] for out in resampler.resample(None))  # flush
    return np.concatenate(chunks) if chunks else np.zeros(0, dtype=np.float32)


def stream_samples(container: av.container.InputContainer) -> Iterator[np.ndarray]:
    """Decoded 16 kHz mono float32 chunks from an opened stream, as fast as the network delivers."""
    resampler = _resampler()
    for frame in container.decode(audio=0):
        for out in resampler.resample(frame):
            yield out.to_ndarray()[0]


def open_stream(url: str) -> av.container.InputContainer:
    return av.open(url, options=STREAM_OPTIONS, timeout=STREAM_TIMEOUT)
