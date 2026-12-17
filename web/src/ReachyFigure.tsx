import { useId } from "react";

// Line drawing of Reachy Mini: tall body with squared-off bottom corners and a dark base band, a
// wide head with goggle eyes (left lens larger, joined by a bar) and two antennas with bar tips.
// Parts are grouped so CSS can animate them: antennas sway, head bobs, body rocks.
// variant "head" draws only the head with shorter antennas (the page-title mascot).
const BODY = "M14 63 C14 54 22 50 32 50 C42 50 50 54 50 63 L50 86 Q50 92 44 92 L20 92 Q14 92 14 86 Z";

function Antenna({ side, length, droop }: { side: "left" | "right"; length: number; droop: boolean }) {
  // Drawn upright, tilted by the inner group; the outer group stays free for the CSS sway.
  const x = side === "left" ? 25 : 39;
  const angle = droop ? 34 : 14; // asleep: antennas flop outward
  const tilt = side === "left" ? -angle : angle;
  return (
    <g className={`reachy__antenna reachy__antenna--${side}`}>
      <g transform={`translate(${x} 24) rotate(${tilt})`}>
        <line x1="0" y1="0" x2="0" y2={-length} />
        <rect className="reachy__solid" x="-1.75" y={-length - 7} width="3.5" height="8" rx="1" />
      </g>
    </g>
  );
}

function Head({ antennaLength, asleep }: { antennaLength: number; asleep: boolean }) {
  return (
    <g className="reachy__head">
      <Antenna side="left" length={antennaLength} droop={asleep} />
      <Antenna side="right" length={antennaLength} droop={asleep} />
      <rect x="11" y="23" width="42" height="26" rx="12" />
      {asleep ? (
        // Closed eyes: downward arcs the width of each lens, no bridge.
        <>
          <path d="M17.5 36 Q23.5 41.5 29.5 36" />
          <path d="M36 36 Q41 40.5 46 36" />
        </>
      ) : (
        <g className="reachy__eyes">
          <rect className="reachy__solid" x="23" y="35.25" width="18" height="2.5" rx="1.25" />
          <circle className="reachy__solid" cx="23.5" cy="36.5" r="7" />
          <circle className="reachy__solid" cx="41" cy="36.5" r="5.5" />
        </g>
      )}
    </g>
  );
}

interface FigureProps {
  variant?: "full" | "head";
  /** Eyes closed, antennas drooping: the app-off state. */
  asleep?: boolean;
  className?: string;
}

export function ReachyFigure({ variant = "full", asleep = false, className = "" }: FigureProps) {
  const clip = useId();
  if (variant === "head") {
    return (
      <svg className={`reachy reachy--head ${className}`} viewBox="8 2 48 49" aria-hidden="true">
        <Head antennaLength={14} asleep={asleep} />
      </svg>
    );
  }
  return (
    <svg className={`reachy ${className}`} viewBox="0 -10 64 105" aria-hidden="true">
      <defs>
        <clipPath id={clip}>
          <path d={BODY} />
        </clipPath>
      </defs>
      <g className="reachy__body">
        <rect className="reachy__solid" x="0" y="85" width="64" height="10" clipPath={`url(#${clip})`} />
        <path d={BODY} />
        <Head antennaLength={27} asleep={asleep} />
      </g>
    </svg>
  );
}
