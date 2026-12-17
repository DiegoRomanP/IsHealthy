import { scoreTone } from '../../lib/score';

const RADIUS = 70;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

interface ScoreGaugeProps {
  score: number;
}

/**
 * Gauge circular del score 0-100: SVG puro (sin lib de charts).
 * Anillo de progreso con stroke-dashoffset, rotado -90° para arrancar arriba.
 */
export function ScoreGauge({ score }: ScoreGaugeProps): JSX.Element {
  const clamped = Math.max(0, Math.min(100, Math.round(score)));
  const tone = scoreTone(clamped);
  const offset = CIRCUMFERENCE * (1 - clamped / 100);
  return (
    <div className={`score-gauge score-gauge--${tone}`} role="img" aria-label={`Score ${clamped} de 100`}>
      <svg viewBox="0 0 160 160" aria-hidden="true">
        <circle className="score-gauge__track" cx="80" cy="80" r={RADIUS} fill="none" strokeWidth="12" />
        <circle
          className="score-gauge__value"
          cx="80"
          cy="80"
          r={RADIUS}
          fill="none"
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={CIRCUMFERENCE}
          strokeDashoffset={offset}
          transform="rotate(-90 80 80)"
        />
      </svg>
      <div className="score-gauge__label">
        <span className="score-gauge__number">{clamped}</span>
        <span className="score-gauge__denominator">/100</span>
      </div>
    </div>
  );
}
