import { useId } from "react";

// Line drawing of Reachy Mini: tall body with squared-off bottom corners with a dark base band, a wide head with goggle
// eyes (left lens larger, joined by a bar) and two antennas. Parts are grouped so CSS can animate
// them per dance level: antennas sway (gentle), head bobs (groove), body rocks (lively).
const BODY = "M14 63 C14 54 22 50 32 50 C42 50 50 54 50 63 L50 86 Q50 92 44 92 L20 92 Q14 92 14 86 Z";

export function ReachyFigure() {
  const clip = useId();
  return (
    <svg className="reachy" viewBox="0 0 64 95" aria-hidden="true">
      <defs>
        <clipPath id={clip}>
          <path d={BODY} />
        </clipPath>
      </defs>
      <g className="reachy__body">
        <rect className="reachy__solid" x="0" y="85" width="64" height="10" clipPath={`url(#${clip})`} />
        <path d={BODY} />
        <g className="reachy__head">
          <g className="reachy__antenna reachy__antenna--left">
            <line x1="25" y1="24" x2="20" y2="5" />
            <circle className="reachy__solid" cx="20" cy="5" r="1.8" />
          </g>
          <g className="reachy__antenna reachy__antenna--right">
            <line x1="39" y1="24" x2="44" y2="5" />
            <circle className="reachy__solid" cx="44" cy="5" r="1.8" />
          </g>
          <rect x="11" y="23" width="42" height="26" rx="12" />
          <rect className="reachy__solid" x="23" y="35.25" width="18" height="2.5" rx="1.25" />
          <circle className="reachy__solid" cx="23.5" cy="36.5" r="7" />
          <circle className="reachy__solid" cx="41" cy="36.5" r="5.5" />
        </g>
      </g>
    </svg>
  );
}
