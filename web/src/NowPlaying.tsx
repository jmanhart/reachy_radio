import { Button } from "manhart-ui";
import { api, type Status } from "./api";
import { PauseIcon, PlayIcon, StarIcon, StopIcon } from "./icons";
import { StationLogo } from "./StationLogo";

const STATE_TEXT: Record<Status["state"], string> = {
  connecting: "Connecting…",
  playing: "Playing",
  paused: "Paused",
  stopped: "Stopped",
};

function onAir(seconds: number) {
  const s = Math.floor(seconds);
  const hh = Math.floor(s / 3600);
  const mm = String(Math.floor((s % 3600) / 60)).padStart(hh ? 2 : 1, "0");
  return `${hh ? hh + ":" : ""}${mm}:${String(s % 60).padStart(2, "0")}`;
}

interface Props {
  status: Status;
  connected: boolean;
  onAirSeconds: number | null;
  starred: boolean;
  onStatus: (status: Status) => void;
  onToggleStar: () => void;
}

export function NowPlaying({ status, connected, onAirSeconds, starred, onStatus, onToggleStar }: Props) {
  const { station, state } = status;
  const details = [station.codec, station.bitrate && `${station.bitrate} kbps`, station.country]
    .filter(Boolean)
    .join(" · ");
  const shownState = connected ? state : "disconnected";

  return (
    <section className="now-playing" aria-label="Now playing">
      <div className="now-playing__station">
        <StationLogo station={station} size={56} />
        <div className="now-playing__text">
          <h1 className="now-playing__name">{station.name}</h1>
          {details && <p className="now-playing__details">{details}</p>}
        </div>
        <button
          type="button"
          className="star-button"
          aria-pressed={starred}
          aria-label={starred ? `Unstar ${station.name}` : `Star ${station.name}`}
          onClick={onToggleStar}
          disabled={!connected}
        >
          <StarIcon filled={starred} size={22} />
        </button>
      </div>

      <p className="now-playing__state">
        <span className={`dot dot--${shownState}`} />
        {connected ? STATE_TEXT[state] : "App stopped"}
        {connected && onAirSeconds != null && <span className="now-playing__time">On air {onAir(onAirSeconds)}</span>}
      </p>

      {connected ? (
        <>
          <div className="transport">
            <Button
              variant="secondary"
              size="medium"
              iconLeft={<PlayIcon />}
              disabled={state === "playing" || state === "connecting"}
              onClick={() => api.play().then(onStatus)}
            >
              Play
            </Button>
            <Button
              variant="secondary"
              size="medium"
              iconLeft={<PauseIcon />}
              disabled={state !== "playing"}
              onClick={() => api.pause().then(onStatus)}
            >
              Pause
            </Button>
            <Button
              variant="secondary"
              size="medium"
              iconLeft={<StopIcon />}
              disabled={state === "stopped"}
              onClick={() => api.stop().then(onStatus)}
            >
              Stop
            </Button>
          </div>

          <label className="volume">
            <span>Volume</span>
            <input
              type="range"
              min={0}
              max={Math.round(status.max_volume * 100)}
              value={Math.round(status.volume * 100)}
              onChange={(e) => api.volume(Number(e.target.value) / 100).then(onStatus)}
            />
            <output>{Math.round(status.volume * 100)}</output>
          </label>
        </>
      ) : (
        <p className="now-playing__hint">Start it from the Reachy Mini app, or hold both antennas in for 3 seconds.</p>
      )}
    </section>
  );
}
