"""Station search via Radio Browser (https://www.radio-browser.info), a free open directory.

Only called when someone searches. Results are filtered to streams the robot plays well:
no HLS, at most MAX_BITRATE kbps, and passing Radio Browser's last health check.
"""

import json
import random
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

USER_AGENT = "reachy_radio/0.1 (+https://github.com/jmanhart/reachy_radio)"
SERVER_LIST_URL = "https://all.api.radio-browser.info/json/servers"
FALLBACK_SERVERS = ["de1.api.radio-browser.info", "fi1.api.radio-browser.info"]
MAX_BITRATE = 192  # kbps; 0 = unknown, allowed (the decoder copes; most small stations don't report it)
LIMIT = 40
TIMEOUT_S = 4

_servers: list[str] = []


def _get(url: str) -> list[dict]:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
        return json.load(response)


def _server_hosts() -> list[str]:
    """Radio Browser asks clients to discover mirrors and spread load across them."""
    global _servers
    if not _servers:
        try:
            _servers = sorted({s["name"] for s in _get(SERVER_LIST_URL)})
        except OSError:
            return FALLBACK_SERVERS
    hosts = list(_servers)
    random.shuffle(hosts)
    return hosts


def _query(params: dict) -> list[dict]:
    query = urllib.parse.urlencode(
        {**params, "hidebroken": "true", "order": "clickcount", "reverse": "true", "limit": LIMIT}
    )
    error: OSError | None = None
    for host in _server_hosts()[:3]:
        try:
            return _get(f"https://{host}/json/stations/search?{query}")
        except OSError as e:
            error = e
    raise error or OSError("no Radio Browser server reachable")


def _playable(raw: dict) -> bool:
    return (
        raw.get("lastcheckok") == 1
        and not raw.get("hls")
        and (raw.get("bitrate") or 0) <= MAX_BITRATE
        and bool(raw.get("url_resolved"))
    )


def _station(raw: dict) -> dict:
    return {
        "id": raw["stationuuid"],
        "name": raw["name"].strip(),
        "url": raw["url_resolved"],
        "favicon": raw.get("favicon") or None,
        "codec": raw.get("codec") or None,
        "bitrate": raw.get("bitrate") or None,
        "country": raw.get("countrycode") or None,
    }


def search(text: str) -> list[dict]:
    """Stations whose name or a tag (genre) matches `text`, most-listened first."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        by_name, by_tag = pool.map(_query, [{"name": text}, {"tag": text.lower()}])
    seen: set[str] = set()
    results = []
    # Name matches first: someone typing "kexp" wants KEXP before stations tagged "kexp".
    for group in (by_name, by_tag):
        for raw in sorted(filter(_playable, group), key=lambda r: -(r.get("clickcount") or 0)):
            station = _station(raw)
            if station["url"] in seen:
                continue  # the directory lists many duplicate entries for the same stream
            seen.add(station["url"])
            results.append(station)
    return results[:LIMIT]
