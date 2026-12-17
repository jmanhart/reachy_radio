import { Card } from "manhart-ui";
import { type Power, PowerUpButton } from "./PowerButton";
import { ReachyFigure } from "./ReachyFigure";

/** The off state: Reachy asleep in the middle of the player card, with one way to wake it. */
export function SleepCard({ power }: { power: Power }) {
  return (
    <Card className="sleep" role="region" aria-label="Radio is off">
      <div className="sleep__figure">
        <ReachyFigure asleep />
        <span className="sleep__z sleep__z--1" aria-hidden="true">
          z
        </span>
        <span className="sleep__z sleep__z--2" aria-hidden="true">
          z
        </span>
        <span className="sleep__z sleep__z--3" aria-hidden="true">
          Z
        </span>
      </div>
      <p className="sleep__title">Reachy is napping between sets.</p>
      <p className="sleep__hint">Wake it up and the music picks up where it left off.</p>
      <PowerUpButton power={power} className="sleep__button" size="medium" />
    </Card>
  );
}
