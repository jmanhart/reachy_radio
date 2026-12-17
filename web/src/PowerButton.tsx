import { useEffect, useState } from "react";
import { Button } from "manhart-ui";
import { api } from "./api";
import { PowerIcon } from "./icons";

/** The robot's daemon (it starts and stops apps) listens on this port of the same host. */
const DAEMON = `http://${location.hostname}:8000`;

type Pending = "starting" | "stopping" | null;

/**
 * One button for the app's lifecycle. Off: "Power up". On: shows "Connected", and "Stop" on
 * hover/focus. The page keeps running after the app stops (the Reachy Mini app and browsers keep
 * the loaded page), so it can start the app again through the daemon.
 */
export function PowerButton({ connected }: { connected: boolean }) {
  const [pending, setPending] = useState<Pending>(null);

  // A pending action is done once the connection flips the way it was heading.
  useEffect(() => {
    if ((pending === "starting" && connected) || (pending === "stopping" && !connected)) setPending(null);
  }, [connected, pending]);

  if (!connected || pending === "starting") {
    const start = () => {
      setPending("starting");
      // The daemon only allows CORS from localhost origins, so this is a no-cors "simple" POST:
      // the request runs, the page just can't read the reply. useStatus sees the app come back.
      fetch(`${DAEMON}/api/apps/start-app/reachy_radio`, { method: "POST", mode: "no-cors" }).catch(() =>
        setPending(null),
      );
    };
    return (
      <Button
        className="power power--off"
        variant="primary"
        size="small"
        iconLeft={<PowerIcon />}
        loading={pending === "starting"}
        disabled={pending === "starting"}
        onClick={start}
      >
        {pending === "starting" ? "Starting…" : "Power up"}
      </Button>
    );
  }

  return (
    <Button
      className="power power--on"
      variant="secondary"
      size="small"
      aria-label="Connected. Stop the radio app"
      loading={pending === "stopping"}
      disabled={pending === "stopping"}
      onClick={() => {
        setPending("stopping");
        api.disconnect().catch(() => setPending(null));
      }}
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
