import { useEffect, useRef, useState } from "react";
import { api, type Station } from "./api";
import { DanceCard } from "./DanceCard";
import { NowPlaying } from "./NowPlaying";
import { PowerButton, usePower } from "./PowerButton";
import { ReachyFigure } from "./ReachyFigure";
import { SleepCard, WAKE_MS } from "./SleepCard";
import { StationBrowser } from "./StationBrowser";
import { useStatus } from "./useStatus";

export function App() {
  const { status, connected, onAirSeconds, apply } = useStatus();
  const [favorites, setFavorites] = useState<Station[]>([]);

  useEffect(() => {
    if (connected) api.favorites().then(setFavorites);
  }, [connected]);

  const favoriteIds = new Set(favorites.map((f) => f.id));
  const toggleStar = (station: Station) =>
    (favoriteIds.has(station.id) ? api.unstar(station.id) : api.star(station)).then(setFavorites);
  const listProps = {
    currentId: status?.station.id,
    favoriteIds,
    onPlay: (station: Station) => api.tune(station).then(apply),
    onToggleStar: toggleStar,
  };

  const power = usePower(connected);

  // Off → on: keep the sleeping card up a moment while Reachy wakes, then bring the player in.
  const [waking, setWaking] = useState(false);
  const wasConnected = useRef(connected);
  useEffect(() => {
    const cameOnline = connected && !wasConnected.current;
    wasConnected.current = connected;
    if (!connected) setWaking(false); // dropped mid-wake: back to sleeping, not stuck waking
    if (!cameOnline) return;
    setWaking(true);
    const timer = setTimeout(() => setWaking(false), WAKE_MS);
    return () => clearTimeout(timer);
  }, [connected]);
  const awake = connected && !waking;

  return (
    <div className="app">
      <header className="app__header">
        <h1 className="app__title">
          <ReachyFigure
            variant="head"
            asleep={!connected}
            className={`app__mascot${connected ? "" : " app__mascot--asleep"}${waking ? " reachy--waking" : ""}`}
          />
          <span className="app__title-text">Reachy Radio</span>
        </h1>
        <PowerButton power={power} />
      </header>

      {!awake && <SleepCard power={power} waking={waking} />}

      {awake && status && (
        <NowPlaying
          status={status}
          onAirSeconds={onAirSeconds}
          starred={favoriteIds.has(status.station.id)}
          onStatus={apply}
          onToggleStar={() => toggleStar(status.station)}
        >
          <StationBrowser favorites={favorites} {...listProps} />
        </NowPlaying>
      )}

      {awake && status && <DanceCard status={status} onStatus={apply} />}
    </div>
  );
}
