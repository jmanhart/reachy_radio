import { useEffect, useState } from "react";
import { SearchBar, Skeleton } from "manhart-ui";
import { api, type Station } from "./api";
import { StationList } from "./StationList";

const DEBOUNCE_MS = 350;

type Props = Omit<Parameters<typeof StationList>[0], "stations">;

type Result =
  | { kind: "idle" }
  | { kind: "loading" }
  | { kind: "done"; stations: Station[] }
  | { kind: "error" };

export function SearchPanel(props: Props) {
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<Result>({ kind: "idle" });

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

  return (
    <div className="panel">
      <SearchBar value={query} onValueChange={setQuery} placeholder="Station name or genre" size="medium" />
      <div className="stations-scroll">
        {result.kind === "idle" && <p className="panel__hint">Try a station like “KEXP” or a genre like “jazz”.</p>}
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
            <StationList stations={result.stations} {...props} />
          ) : (
            <p className="panel__hint">No stations found for “{query.trim()}”.</p>
          ))}
      </div>
    </div>
  );
}
