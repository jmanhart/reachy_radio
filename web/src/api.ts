// The app's HTTP API (reachy_radio/main.py). Same origin: the robot serves this page.

export interface Station {
  id: string;
  name: string;
  url: string;
  favicon: string | null;
  codec: string | null;
  bitrate: number | null;
  country: string | null;
}

export type PlayerState = "stopped" | "connecting" | "playing" | "paused";

export type DanceLevel = "off" | "gentle" | "groove" | "lively";
export type DancePattern = "constant" | "now_and_then";

export interface DanceStatus {
  level: DanceLevel;
  pattern: DancePattern;
  /** Detected tempo; null until ~8 s of audio has been heard. */
  bpm: number | null;
  /** 0..1: how clear the beat is. Talk and ambient read low, and the robot holds still. */
  confidence: number;
  /** True while any part of the robot is moving to the music. */
  moving: boolean;
  /** Pollen dance move the head is doing now (snake_case), null at Gentle or when still. */
  move: string | null;
  /** Emotion clip playing during dead air (Lively only), e.g. "cheerful1". */
  flourish: string | null;
}

export interface Status {
  station: Station;
  state: PlayerState;
  /** Seconds since audio started; null when not on air. Seconds, not a timestamp: clocks differ. */
  on_air_seconds: number | null;
  volume: number;
  max_volume: number;
  dance: DanceStatus;
  /** Changes on every deploy; the page reloads itself when it sees a new value. */
  page_version: number;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json" } : undefined,
  });
  if (!response.ok) throw new Error(`${init?.method ?? "GET"} ${path}: ${response.status}`);
  return response.json();
}

const post = <T>(path: string, body?: unknown) =>
  request<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  status: () => request<Status>("/api/status"),
  play: () => post<Status>("/api/play"),
  pause: () => post<Status>("/api/pause"),
  stop: () => post<Status>("/api/stop"),
  volume: (value: number) => post<Status>("/api/volume", { value }),
  tune: (station: Station) => post<Status>("/api/tune", station),
  disconnect: () => post<{ ok: boolean }>("/api/disconnect"),
  dance: (settings: { level?: DanceLevel; pattern?: DancePattern }) => post<Status>("/api/dance", settings),
  favorites: () => request<{ favorites: Station[] }>("/api/stations").then((r) => r.favorites),
  star: (station: Station) => post<{ favorites: Station[] }>("/api/stations", station).then((r) => r.favorites),
  unstar: (id: string) =>
    request<{ favorites: Station[] }>(`/api/stations/${encodeURIComponent(id)}`, { method: "DELETE" }).then(
      (r) => r.favorites,
    ),
  search: (q: string, signal: AbortSignal) =>
    request<{ results: Station[] }>(`/api/search?q=${encodeURIComponent(q)}`, { signal }).then((r) => r.results),
};
