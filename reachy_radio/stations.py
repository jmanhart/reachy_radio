"""Starred stations, the last station played, and dance settings, kept in one JSON file on the robot.

A station is a plain dict, the shape the page and /api/tune use:
    {"id", "name", "url", "favicon", "codec", "bitrate", "country"}
`id` is the Radio Browser stationuuid, so a station starred from search matches the same
station in later results. Each starred entry is a full copy, so favorites keep working when
the directory is unreachable.
"""

import json
import threading
from pathlib import Path

STORE_PATH = Path.home() / ".local" / "share" / "reachy_radio" / "stations.json"

# Starting favorite. KEXP official URLs: https://kexp.org/streaming-urls (no MP3 anymore).
# AAC-LC 160k is cheaper to decode than the 64k HE-AACv2 stream (no SBR/PS).
KEXP = {
    "id": "dd02972f-8d91-449d-8d64-bd636a4a9ed0",
    "name": "KEXP",
    "url": "https://kexp.streamguys1.com/kexp160.aac",
    "favicon": "https://www.kexp.org/favicon.ico",
    "codec": "AAC",
    "bitrate": 160,
    "country": "US",
}

FIELDS = ("id", "name", "url", "favicon", "codec", "bitrate", "country")

DEFAULT_DANCE = {"level": "gentle", "pattern": "constant"}


def clean(station: dict) -> dict:
    """Keep only the known fields; the page may send extra ones."""
    return {key: station.get(key) for key in FIELDS}


class StationStore:
    def __init__(self, path: Path = STORE_PATH):
        self.path = path
        self.lock = threading.Lock()
        if path.exists():
            data = json.loads(path.read_text())
            self.favorites: list[dict] = data["favorites"]
            self.last: dict | None = data["last"]
            # Files written before dancing existed have no "dance" key.
            self.dance: dict = data.get("dance", DEFAULT_DANCE)
        else:
            self.favorites = [KEXP]
            self.last = None
            self.dance = DEFAULT_DANCE

    def current(self) -> dict:
        """Station to play on app start: the last one played, else the first favorite, else KEXP."""
        return self.last or (self.favorites[0] if self.favorites else KEXP)

    def set_last(self, station: dict) -> None:
        with self.lock:
            self.last = clean(station)
            self._save()

    def set_dance(self, level: str, pattern: str) -> None:
        with self.lock:
            self.dance = {"level": level, "pattern": pattern}
            self._save()

    def add(self, station: dict) -> list[dict]:
        with self.lock:
            if all(fav["id"] != station["id"] for fav in self.favorites):
                self.favorites.append(clean(station))
                self._save()
            return list(self.favorites)

    def remove(self, station_id: str) -> list[dict]:
        with self.lock:
            self.favorites = [fav for fav in self.favorites if fav["id"] != station_id]
            self._save()
            return list(self.favorites)

    def _save(self) -> None:
        # Write-then-rename, so a power cut mid-write (it has happened) can't leave a half file.
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"favorites": self.favorites, "last": self.last, "dance": self.dance}, indent=2))
        tmp.replace(self.path)
