import { useId } from "react";

// Line drawing of Reachy Mini: tall body with squared-off bottom corners with a dark base band, a wide head with goggle
// eyes (left lens larger, joined by a bar) and two antennas. Parts are grouped so CSS can animate
// them per dance level: antennas sway (gentle), head bobs (groove), body rocks (lively).
const BODY = "M14 63 C14 54 22 50 32 50 C42 50 50 54 50 63 L50 86 Q50 92 44 92 L20 92 Q14 92 14 86 Z";

export function ReachyFigure() {
  const clip = useId();
  return (
    <svg className="reachy" viewBox="0 -10 64 105" aria-hidden="true">
      <defs>
        <clipPath id={clip}>
          <path d={BODY} />
        </clipPath>
      </defs>
      <g className="reachy__body">
        <rect className="reachy__solid" x="0" y="85" width="64" height="10" clipPath={`url(#${clip})`} />
        <path d={BODY} />
        <g className="reachy__head">
          {/* Each antenna is drawn upright then tilted by the inner transform; the outer group is
              left free for the CSS sway animation. Tip: a small upright bar. */}
          <g className="reachy__antenna reachy__antenna--left">
            <g transform="translate(25 24) rotate(-14)">
              <line x1="0" y1="0" x2="0" y2="-27" />
              <rect className="reachy__solid" x="-1.75" y="-34" width="3.5" height="8" rx="1" />
            </g>
          </g>
          <g className="reachy__antenna reachy__antenna--right">
            <g transform="translate(39 24) rotate(14)">
              <line x1="0" y1="0" x2="0" y2="-27" />
              <rect className="reachy__solid" x="-1.75" y="-34" width="3.5" height="8" rx="1" />
            </g>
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
