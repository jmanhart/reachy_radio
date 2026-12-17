import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Status } from "./api";

const POLL_MS = 2000;

export interface LiveStatus {
  /** Last status from the robot; null before the first answer. */
  status: Status | null;
  /** False when the app isn't answering: the page's server lives inside the app process. */
  connected: boolean;
  /** on_air_seconds advanced locally between polls, so the timer ticks every second. */
  onAirSeconds: number | null;
  /** Show a status returned by an action right away instead of waiting for the next poll. */
  apply: (status: Status) => void;
}

export function useStatus(): LiveStatus {
  const [status, setStatus] = useState<Status | null>(null);
  const [connected, setConnected] = useState(true);
  const [receivedAt, setReceivedAt] = useState(0);
  const [, setTick] = useState(0);
  const firstVersion = useRef<number | null>(null);

  const apply = useCallback((next: Status) => {
    // The Reachy Mini app keeps this document alive across app restarts; reload after a deploy.
    if (firstVersion.current === null) firstVersion.current = next.page_version;
    else if (next.page_version !== firstVersion.current) location.reload();
    setStatus(next);
    setReceivedAt(Date.now());
    setConnected(true);
  }, []);

  useEffect(() => {
    let cancelled = false;
    const poll = () =>
      api.status().then(
        (next) => !cancelled && apply(next),
        () => !cancelled && setConnected(false),
      );
    poll();
    const pollTimer = setInterval(poll, POLL_MS);
    const tickTimer = setInterval(() => setTick((n) => n + 1), 1000);
    return () => {
      cancelled = true;
      clearInterval(pollTimer);
      clearInterval(tickTimer);
    };
  }, [apply]);

  const onAirSeconds =
    status?.on_air_seconds == null || status.state !== "playing"
      ? (status?.on_air_seconds ?? null)
      : status.on_air_seconds + (Date.now() - receivedAt) / 1000;

  return { status, connected, onAirSeconds, apply };
}
