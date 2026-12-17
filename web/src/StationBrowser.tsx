import { useEffect, useState } from "react";
import { SearchBar, Skeleton } from "manhart-ui";
import { api, type Station } from "./api";
import { StationList } from "./StationList";

const DEBOUNCE_MS = 350;

type Props = Omit<Parameters<typeof StationList>[0], "stations"> & { favorites: Station[] };

type Result =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "done"; stations: Station[] }
  | { kind: "error" };

/** Search is always shown; the Saved button beside it swaps the list for your starred stations. */
export function StationBrowser({ favorites, ...listProps }: Props) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<Result>({ kind: "idle" });
  const [showSaved, setShowSaved] = useState(false);

  useEffect(() => {
    const text = query.trim();
    if (text.length < 2) {
      setResult({ kind: "idle" });
      return;
    }
    setResult({ kind: "loading" });
    const controller = new AbortController();
    const timer = setTimeout(() => {
      api.search(text, controller.signal).then(
        (stations) => setResult({ kind: "done", stations }),
        () => {
          if (!controller.signal.aborted) setResult({ kind: "error" });
        },
      );
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query]);

  const search = (text: string) => {
    setQuery(text);
    setShowSaved(false); // typing always brings back the results
  };

  return (
    <div className="browser">
      <div className="browser__bar">
        <SearchBar value={query} onValueChange={search} placeholder="Station name or genre" size="medium" />
        <button
          type="button"
          className="browser__saved"
          aria-pressed={showSaved}
          onClick={() => setShowSaved(!showSaved)}
        >
          Saved ({favorites.length})
        </button>
      </div>
      {/* Nothing below the bar until there's something to show: saved list, a search, or its outcome. */}
      {(showSaved || result.kind !== "idle") && (
        <div className="stations-scroll">
          {showSaved ? (
            favorites.length ? (
              <StationList stations={favorites} {...listProps} />
            ) : (
              <p className="panel__hint">Nothing saved yet. Search for a station and tap ☆.</p>
            )
          ) : (
            <>
              {result.kind === "loading" && (
                <div className="panel__loading" aria-label="Searching">
                  {[0, 1, 2, 3].map((i) => (
                    <Skeleton key={i} height={56} radius="var(--radius-md)" />
                  ))}
                </div>
              )}
              {result.kind === "error" && <p className="panel__hint">Couldn’t reach the station directory. Try again.</p>}
              {result.kind === "done" &&
                (result.stations.length ? (
                  <StationList stations={result.stations} {...listProps} />
                ) : (
                  <p className="panel__hint">No stations found for “{query.trim()}”.</p>
                ))}
            </>
          )}
        </div>
      )}
    </div>
  );
}
