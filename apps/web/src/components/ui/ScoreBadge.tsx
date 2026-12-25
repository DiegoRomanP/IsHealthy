import { classificationLabels, scoreTone } from '../../lib/score';
import type { Classification } from '../../services/schemas';

interface ScoreBadgeProps {
  score: number | null;
  classification?: Classification | null;
  size?: 'sm' | 'md';
}

/** Pill del score: color por umbral (verde ≥70, ámbar 40-69, rojo <40). */
export function ScoreBadge({ score, classification, size = 'md' }: ScoreBadgeProps): JSX.Element {
  if (score === null) {
    return <span className={`score-badge score-badge--none score-badge--${size}`}>Sin score</span>;
  }
  const tone = scoreTone(score);
  return (
    <span className={`score-badge score-badge--${tone} score-badge--${size}`}>
      <strong>{score}</strong>
      {classification !== undefined && classification !== null ? (
        <span>{classificationLabels[classification]}</span>
      ) : null}
    </span>
  );
}
