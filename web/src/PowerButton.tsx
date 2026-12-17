import { useEffect, useState } from "react";
import { Button } from "manhart-ui";
import { api } from "./api";
import { PowerIcon } from "./icons";

/** The robot's daemon (it starts and stops apps) listens on this port of the same host. */
const DAEMON = `http://${location.hostname}:8000`;

export interface Power {
  connected: boolean;
  pending: "starting" | "stopping" | null;
  start: () => void;
  stop: () => void;
}

/**
 * Start/stop the app. The page keeps running after the app stops (the Reachy Mini app and
 * browsers keep the loaded page), so it can start the app again through the daemon.
 */
export function usePower(connected: boolean): Power {
  const [pending, setPending] = useState<Power["pending"]>(null);

  // A pending action is done once the connection flips the way it was heading.
  useEffect(() => {
    if ((pending === "starting" && connected) || (pending === "stopping" && !connected)) setPending(null);
  }, [connected, pending]);

  return {
    connected,
    pending,
    start: () => {
      setPending("starting");
      // The daemon only allows CORS from localhost origins, so this is a no-cors "simple" POST:
      // the request runs, the page just can't read the reply. useStatus sees the app come back.
      fetch(`${DAEMON}/api/apps/start-app/reachy_radio`, { method: "POST", mode: "no-cors" }).catch(() =>
        setPending(null),
      );
    },
    stop: () => {
      setPending("stopping");
      api.disconnect().catch(() => setPending(null));
    },
  };
}

/** "Power up" for the sleeping card. */
export function PowerUpButton({ power, className, size }: { power: Power; className: string; size: "small" | "medium" }) {
  const starting = power.pending === "starting";
  return (
    <Button
      className={className}
      variant="primary"
      size={size}
      iconLeft={<PowerIcon />}
      loading={starting}
      disabled={starting}
      onClick={power.start}
    >
      {starting ? "Starting…" : "Power up"}
    </Button>
  );
}

/**
 * Header control. Off: a plain "Offline" status (the sleeping card holds the only Power up).
 * On: "Connected", turning into "Stop" on hover/focus.
 */
export function PowerButton({ power }: { power: Power }) {
  if (!power.connected)
    return (
      <span className="power power--offline" role="status">
        <span className="power__dot" aria-hidden="true" />
        Offline
      </span>
    );
  return (
    <Button
      className="power power--on"
      variant="secondary"
      size="small"
      aria-label="Connected. Stop the radio app"
      loading={power.pending === "stopping"}
      disabled={power.pending === "stopping"}
      onClick={power.stop}
    >
      <span className="power__dot" aria-hidden="true" />
      <span className="power__connected" aria-hidden="true">
        Connected
      </span>
      <span className="power__stop" aria-hidden="true">
        Stop
      </span>
    </Button>
  );
}
