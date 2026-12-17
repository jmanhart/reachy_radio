import { Card } from "manhart-ui";
import { type Power, PowerUpButton } from "./PowerButton";
import { ReachyFigure } from "./ReachyFigure";

/** How long the wake-up plays (eyes pop open, antennas lift) before the player comes in. */
export const WAKE_MS = 1300;

/**
 * The off state: Reachy asleep in the middle of the player card, with one way to wake it.
 * `waking`: the app just came online; Reachy opens its eyes and perks up, then App swaps in the player.
 */
export function SleepCard({ power, waking = false }: { power: Power; waking?: boolean }) {
  return (
    <Card className={`sleep${waking ? " sleep--waking" : ""}`} role="region" aria-label={waking ? "Radio is starting" : "Radio is off"}>
      <div className="sleep__figure">
        <ReachyFigure asleep={!waking} className={waking ? "reachy--waking" : ""} />
        {!waking && (
          <>
            <span className="sleep__z sleep__z--1" aria-hidden="true">
              z
            </span>
            <span className="sleep__z sleep__z--2" aria-hidden="true">
              z
            </span>
            <span className="sleep__z sleep__z--3" aria-hidden="true">
              Z
            </span>
          </>
        )}
      </div>
      <p className="sleep__title">{waking ? "Good morning." : "Reachy is napping between sets."}</p>
      <p className="sleep__hint">{waking ? "Tuning back in…" : "Wake it up and the music picks up where it left off."}</p>
      <PowerUpButton power={power} className="sleep__button" size="medium" />
    </Card>
  );
}
