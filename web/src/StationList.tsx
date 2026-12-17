import type { KeyboardEvent } from "react";
import { List, ListRow } from "manhart-ui";
import type { Station } from "./api";
import { StarIcon } from "./icons";
import { StationLogo } from "./StationLogo";

interface Props {
  stations: Station[];
  currentId: string | undefined;
  favoriteIds: Set<string>;
  onPlay: (station: Station) => void;
  onToggleStar: (station: Station) => void;
}

/** Tap a row to play it; the star on the right saves or removes it. */
export function StationList({ stations, currentId, favoriteIds, onPlay, onToggleStar }: Props) {
  return (
    <List className="stations">
      {stations.map((station) => {
        const starred = favoriteIds.has(station.id);
        const details = [station.country, station.codec, station.bitrate && `${station.bitrate} kbps`]
          .filter(Boolean)
          .join(" · ");
        return (
          <ListRow
            key={station.id}
            variant="detailed"
            className="stations__row"
            active={station.id === currentId}
            role="button"
            tabIndex={0}
            aria-label={`Play ${station.name}`}
            onClick={() => onPlay(station)}
            onKeyDown={(e: KeyboardEvent) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onPlay(station);
              }
            }}
            start={<StationLogo station={station} />}
            title={station.name}
            description={details || undefined}
            end={
              <button
                type="button"
                className="star-button"
                aria-pressed={starred}
                aria-label={starred ? `Unstar ${station.name}` : `Star ${station.name}`}
                onClick={(e) => {
                  e.stopPropagation();
                  onToggleStar(station);
                }}
                onKeyDown={(e) => e.stopPropagation()}
              >
                <StarIcon filled={starred} size={20} />
              </button>
            }
          />
        );
      })}
    </List>
  );
}
