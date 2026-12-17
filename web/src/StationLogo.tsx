import { useState } from "react";
import type { Station } from "./api";

/** Station favicon from the directory; many are missing or broken, so fall back to an initial. */
export function StationLogo({ station, size = 40 }: { station: Station; size?: number }) {
  const [failed, setFailed] = useState(false);
  const showImage = station.favicon && !failed;
  return (
    <span className="logo" style={{ width: size, height: size, fontSize: size * 0.45 }} aria-hidden="true">
      {showImage ? (
        <img src={station.favicon!} alt="" loading="lazy" onError={() => setFailed(true)} />
      ) : (
        station.name.trim().charAt(0).toUpperCase()
      )}
    </span>
  );
}
