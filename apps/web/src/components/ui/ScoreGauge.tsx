import { scoreTone, scoreToneLabels } from '../../lib/score';
import { ScoreIcon } from './ScoreIcon';

const RADIUS = 68;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

interface ScoreGaugeProps {
  score: number;
  showScale?: boolean;
}

export function ScoreGauge({ score, showScale = true }: ScoreGaugeProps): JSX.Element {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const tone = scoreTone(clamped);
  const verdict = scoreToneLabels[tone];
  const offset = CIRCUMFERENCE * (1 - clamped / 100);
  return (
    <div
      className={`score-gauge score-gauge--${tone}`}
      role="img"
      aria-label={`Score ${clamped} de 100 — ${verdict}`}
    >
      <div className="score-gauge__ring">
        <svg
          className="score-gauge__svg"
          width="150"
          height="150"
          viewBox="0 0 160 160"
          aria-hidden="true"
        >
          <circle
            className="score-gauge__track"
            cx="80"
            cy="80"
            r={RADIUS}
            fill="none"
            strokeWidth="11"
          />
          <circle
            className="score-gauge__value"
            cx="80"
            cy="80"
            r={RADIUS}
            fill="none"
            strokeWidth="11"
            strokeLinecap="round"
            strokeDasharray={CIRCUMFERENCE}
            strokeDashoffset={offset}
            transform="rotate(-90 80 80)"
          />
        </svg>
        <div className="score-gauge__label">
          <ScoreIcon tone={tone} size={18} className="score-gauge__icon" />
          <div className="score-gauge__value-row">
            <span className="score-gauge__number">{clamped}</span>
            <span className="score-gauge__denominator">/100</span>
          </div>
          <span className="score-gauge__verdict">{verdict}</span>
        </div>
      </div>
      {showScale ? (
        <div className="score-gauge__scale" aria-hidden="true">
          <div className="score-gauge__scale-track">
            <span className="score-gauge__scale-seg score-gauge__scale-seg--bad" />
            <span className="score-gauge__scale-seg score-gauge__scale-seg--warn" />
            <span className="score-gauge__scale-seg score-gauge__scale-seg--ok" />
            <span className="score-gauge__scale-marker" style={{ left: `${clamped}%` }} />
          </div>
          <div className="score-gauge__scale-labels">
            <span>0</span>
            <span>40</span>
            <span>70</span>
            <span>100</span>
          </div>
        </div>
      ) : null}
    </div>
  );
}
