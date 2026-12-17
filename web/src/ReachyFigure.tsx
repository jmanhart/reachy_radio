// Line drawing of Reachy Mini (body, goggle eyes, two antennas). Parts are grouped so CSS can
// animate them per dance level: antennas sway (gentle), head bobs (groove), body rocks (lively).
export function ReachyFigure() {
  return (
    <svg className="reachy" viewBox="0 0 64 80" aria-hidden="true">
      <g className="reachy__body">
        <path d="M14 74 V58 a18 14 0 0 1 36 0 V74 Z" />
        <g className="reachy__head">
          <g className="reachy__antenna reachy__antenna--left">
            <line x1="26" y1="25" x2="21" y2="5" />
            <circle cx="21" cy="5" r="1.6" />
          </g>
          <g className="reachy__antenna reachy__antenna--right">
            <line x1="38" y1="25" x2="43" y2="5" />
            <circle cx="43" cy="5" r="1.6" />
          </g>
          <rect x="17" y="24" width="30" height="21" rx="9" />
          <circle className="reachy__eye" cx="26.5" cy="34.5" r="4.5" />
          <circle className="reachy__eye" cx="37.5" cy="34.5" r="4.5" />
          <line x1="31" y1="34.5" x2="33" y2="34.5" />
        </g>
      </g>
    </svg>
  );
}
