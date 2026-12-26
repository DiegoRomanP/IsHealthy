import { classificationLabels, scoreTone, scoreToneLabels } from '../../lib/score';
import type { Classification } from '../../services/schemas';
import { ScoreIcon } from './ScoreIcon';

interface ScoreBadgeProps {
  score: number | null;
  classification?: Classification | null;
  size?: 'sm' | 'md';
}

export function ScoreBadge({ score, classification, size = 'md' }: ScoreBadgeProps): JSX.Element {
  if (score === null) {
    return <span className={`score-badge score-badge--none score-badge--${size}`}>Sin score</span>;
  }
  const tone = scoreTone(score);
  const label =
    classification !== undefined && classification !== null
      ? classificationLabels[classification]
      : scoreToneLabels[tone];
  return (
    <span className={`score-badge score-badge--${tone} score-badge--${size}`}>
      <ScoreIcon tone={tone} size={size === 'sm' ? 13 : 15} className="score-badge__icon" />
      <strong>{score}</strong>
      <span>{label}</span>
    </span>
  );
}
