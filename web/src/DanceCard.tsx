import { SegmentedControl } from "manhart-ui";
import { api, type DanceLevel, type DancePattern, type Status } from "./api";

interface Props {
  status: Status;
  onStatus: (status: Status) => void;
}

function describe({ dance, state }: Status): string {
  if (dance.level === "off") return "Holding still";
  if (state !== "playing") return "Waiting for music";
  if (dance.bpm == null) return "Listening for the beat…";
  if (dance.flourish) return `✦ ${dance.flourish.replace(/\d+$/, "")}!`;
  const bpm = `♩ ${Math.round(dance.bpm)} BPM`;
  if (dance.moving) return `${bpm} · ${dance.move ? dance.move.replaceAll("_", " ") : "dancing"}`;
  if (dance.confidence < 0.2) return `${bpm} · no clear beat, holding still`;
  return dance.pattern === "now_and_then" ? `${bpm} · resting until the next dance` : bpm;
}

export function DanceCard({ status, onStatus }: Props) {
  return (
    <section className="dance" aria-label="Dance">
      <div className="dance__header">
        <h2 className="dance__title">Dance</h2>
        <span className={`dance__status${status.dance.moving ? " dance__status--moving" : ""}`}>
          {describe(status)}
        </span>
      </div>
      <SegmentedControl<DanceLevel>
        aria-label="Dance intensity"
        fullWidth
        value={status.dance.level}
        onChange={(level) => api.dance({ level }).then(onStatus)}
        options={[
          { value: "off", label: "Off" },
          { value: "gentle", label: "Gentle" },
          { value: "groove", label: "Groove" },
          { value: "lively", label: "Lively" },
        ]}
      />
      <SegmentedControl<DancePattern>
        aria-label="When to dance"
        fullWidth
        value={status.dance.pattern}
        onChange={(pattern) => api.dance({ pattern }).then(onStatus)}
        options={[
          { value: "constant", label: "Always" },
          { value: "now_and_then", label: "Now and then" },
        ]}
      />
    </section>
  );
}
