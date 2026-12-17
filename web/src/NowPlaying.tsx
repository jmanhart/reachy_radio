import type { CSSProperties, ReactNode } from "react";
import { Button, Card } from "manhart-ui";
import { api, type Status } from "./api";
import { PauseIcon, PlayIcon, StarIcon, StopIcon, VolumeHighIcon, VolumeLowIcon } from "./icons";
import { StationLogo } from "./StationLogo";

const STATE_TEXT: Record<Status["state"], string> = {
  connecting: "Connecting",
  playing: "Live",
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
  /** Station browser (starred / search), shown under the controls while the app is running. */
  children?: ReactNode;
}

export function NowPlaying({ status, connected, onAirSeconds, starred, onStatus, onToggleStar, children }: Props) {
  const { station, state } = status;
  const details = [station.codec, station.bitrate && `${station.bitrate} kbps`, station.country]
    .filter(Boolean)
    .join(" · ");
  const shownState = connected ? state : "disconnected";
  const label = connected ? STATE_TEXT[state] : "App stopped";
  const time = connected && state === "playing" && onAirSeconds != null ? ` ${onAir(onAirSeconds)}` : "";
  const playing = state === "playing";
  const volume = Math.round(status.volume * 100);
  const maxVolume = Math.round(status.max_volume * 100);

  return (
    <Card className="now-playing" role="region" aria-label="Now playing">
      <div className="now-playing__station">
        <StationLogo station={station} size={64} />
        <div className="now-playing__text">
          <div className="now-playing__title">
            <h1 className="now-playing__name">{station.name}</h1>
            <button
              type="button"
              className="star-button"
              aria-pressed={starred}
              aria-label={starred ? `Unstar ${station.name}` : `Star ${station.name}`}
              onClick={onToggleStar}
              disabled={!connected}
            >
              <StarIcon filled={starred} size={20} />
            </button>
          </div>
          <p className="now-playing__details">
            <span className="now-playing__state">
              <span className={`dot dot--${shownState}`} />
              {label}
              {time}
            </span>
            {details && <span>{details}</span>}
          </p>
        </div>
      </div>

      {connected ? (
        <div className="controls">
          <Button
            className="transport__main"
            variant="primary"
            aria-label={playing ? "Pause" : "Play"}
            loading={state === "connecting"}
            disabled={state === "connecting"}
            onClick={() => (playing ? api.pause() : api.play()).then(onStatus)}
          >
            {playing ? <PauseIcon size={20} /> : <PlayIcon size={20} />}
          </Button>
          <Button
            className="transport__stop"
            variant="tertiary"
            aria-label="Stop"
            disabled={state === "stopped"}
            onClick={() => api.stop().then(onStatus)}
          >
            <StopIcon size={16} />
          </Button>
          <label className="volume">
            <VolumeLowIcon size={20} />
            <input
              type="range"
              aria-label="Volume"
              min={0}
              max={maxVolume}
              value={volume}
              style={{ "--fill": `${(volume / maxVolume) * 100}%` } as CSSProperties}
              onChange={(e) => api.volume(Number(e.target.value) / 100).then(onStatus)}
            />
            <VolumeHighIcon size={20} />
          </label>
        </div>
      ) : (
        <p className="now-playing__hint">Start it from the Reachy Mini app, or hold both antennas in for 3 seconds.</p>
      )}
      {connected && children && <div className="now-playing__browser">{children}</div>}
    </Card>
  );
}
