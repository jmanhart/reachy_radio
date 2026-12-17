import { useEffect, useState } from "react";
import { Button } from "manhart-ui";
import { api, type Station } from "./api";
import { DanceCard } from "./DanceCard";
import { NowPlaying } from "./NowPlaying";
import { ReachyFigure } from "./ReachyFigure";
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

  return (
    <div className="app">
      <header className="app__header">
        <h1 className="app__title">
          <ReachyFigure variant="head" className="app__mascot" />
          <span className="app__title-text">Reachy Radio</span>
        </h1>
      </header>

      {status && (
        <NowPlaying
          status={status}
          connected={connected}
          onAirSeconds={onAirSeconds}
          starred={favoriteIds.has(status.station.id)}
          onStatus={apply}
          onToggleStar={() => toggleStar(status.station)}
        >
          <StationBrowser favorites={favorites} {...listProps} />
        </NowPlaying>
      )}

      {connected && status && (
        <>
          <DanceCard status={status} onStatus={apply} />

          <footer className="app__footer">
            <Button variant="tertiary" size="small" onClick={() => api.disconnect()}>
              Turn off radio app
            </Button>
          </footer>
        </>
      )}
    </div>
  );
}
