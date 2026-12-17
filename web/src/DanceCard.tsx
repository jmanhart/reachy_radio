import type { CSSProperties } from "react";
import { SegmentedControl, Switch } from "manhart-ui";
import { api, type DanceLevel, type DancePattern, type Status } from "./api";
import { ReachyFigure } from "./ReachyFigure";

interface Props {
  status: Status;
  onStatus: (status: Status) => void;
}

const LEVELS: { value: Exclude<DanceLevel, "off">; label: string }[] = [
  { value: "gentle", label: "Gentle" },
  { value: "groove", label: "Groove" },
  { value: "lively", label: "Lively" },
];

export function DanceCard({ status, onStatus }: Props) {
  const { level, pattern, moving, bpm } = status.dance;
  const on = level !== "off";
  const setLevel = (next: DanceLevel) => api.dance({ level: next }).then(onStatus);
  // The active card's figure moves at the detected tempo while the robot is dancing.
  const beat = { "--beat": `${bpm ? 60 / bpm : 0.6}s` } as CSSProperties;

  return (
    <section className="dance" aria-label="Dance">
      <div className="dance__header">
        <h2 className="dance__title" id="dance-title">
          Dance
        </h2>
        {/* Switching on always starts at Groove. */}
        <Switch
          aria-labelledby="dance-title"
          checked={on}
          onChange={(event) => setLevel(event.target.checked ? "groove" : "off")}
        />
      </div>
      {/* Off: the options sit back, dimmed, and can't be focused or tapped. */}
      <div className={`dance__options${on ? "" : " dance__options--off"}`} inert={!on}>
        <div className="dance__levels" role="group" aria-label="Dance intensity">
          {LEVELS.map(({ value, label }) => {
            const active = level === value;
            return (
              <button
                key={value}
                type="button"
                aria-pressed={active}
                className={[
                  "mui-card dance-level",
                  `dance-level--${value}`,
                  active && "dance-level--active",
                  active && moving && "dance-level--moving",
                ]
                  .filter(Boolean)
                  .join(" ")}
                style={beat}
                onClick={() => setLevel(value)}
              >
                <ReachyFigure />
                <span className="dance-level__label">{label}</span>
              </button>
            );
          })}
        </div>
        <SegmentedControl<DancePattern>
          aria-label="When to dance"
          fullWidth
          value={pattern}
          onChange={(next) => api.dance({ pattern: next }).then(onStatus)}
          options={[
            { value: "constant", label: "Always" },
            { value: "now_and_then", label: "Now and then" },
          ]}
        />
      </div>
    </section>
  );
}
