import { useEffect, useState } from "react";
import { Button, MANHART_THEME_ICONS, ThemeToggle } from "manhart-ui";
import { api, type Station } from "./api";
import { NowPlaying } from "./NowPlaying";
import { useStatus } from "./useStatus";

export function App() {
  const { status, connected, onAirSeconds, apply } = useStatus();
  const [favorites, setFavorites] = useState<Station[]>([]);

  useEffect(() => {
    if (connected) api.favorites().then(setFavorites);
  }, [connected]);

  const starred = status != null && favorites.some((f) => f.id === status.station.id);

  return (
    <div className="app">
      <header className="app__header">
        <span className="app__title">Reachy Radio</span>
        <ThemeToggle icons={MANHART_THEME_ICONS} />
      </header>

      {status && (
        <NowPlaying
          status={status}
          connected={connected}
          onAirSeconds={onAirSeconds}
          starred={starred}
          onStatus={apply}
          onToggleStar={() =>
            (starred ? api.unstar(status.station.id) : api.star(status.station)).then(setFavorites)
          }
        />
      )}

      {connected && status && (
        <footer className="app__footer">
          <Button variant="tertiary" size="small" onClick={() => api.disconnect()}>
            Turn off radio app
          </Button>
        </footer>
      )}
    </div>
  );
}
