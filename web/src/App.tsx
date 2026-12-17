import { useEffect, useState } from "react";
import { Button, MANHART_THEME_ICONS, SegmentedControl, ThemeToggle } from "manhart-ui";
import { api, type Station } from "./api";
import { DanceCard } from "./DanceCard";
import { NowPlaying } from "./NowPlaying";
import { SearchPanel } from "./SearchPanel";
import { StationList } from "./StationList";
import { useStatus } from "./useStatus";

type Tab = "starred" | "search";

export function App() {
  const { status, connected, onAirSeconds, apply } = useStatus();
  const [favorites, setFavorites] = useState<Station[]>([]);
  const [tab, setTab] = useState<Tab>("starred");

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
        <span className="app__title">Reachy Radio</span>
        <ThemeToggle icons={MANHART_THEME_ICONS} />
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
          <SegmentedControl<Tab>
            aria-label="Stations"
            fullWidth
            value={tab}
            onChange={setTab}
            options={[
              { value: "starred", label: `Starred (${favorites.length})` },
              { value: "search", label: "Search" },
            ]}
          />
          {tab === "starred" ? (
            <div className="stations-scroll">
              {favorites.length ? (
                <StationList stations={favorites} {...listProps} />
              ) : (
                <p className="panel__hint">No starred stations yet. Find one in Search and tap ☆.</p>
              )}
            </div>
          ) : (
            <SearchPanel {...listProps} />
          )}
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
