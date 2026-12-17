import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { ScoreBadge } from '../components/ui/ScoreBadge';
import { ScoreGauge } from '../components/ui/ScoreGauge';

/**
 * Umbrales de score (docs + lib/score): verde ≥70, ámbar 40-69, rojo <40.
 * El color llega por clase CSS (`score-badge--ok|--warn|--bad`).
 */

function badgeClass(score: number): string {
  const { container } = render(<ScoreBadge score={score} />);
  return container.querySelector('.score-badge')?.className ?? '';
}

function gaugeClass(score: number): string {
  const { container } = render(<ScoreGauge score={score} />);
  return container.querySelector('.score-gauge')?.className ?? '';
}

describe('ScoreBadge', () => {
  it('verde (score-badge--ok) para scores >= 70', () => {
    expect(badgeClass(85)).toContain('score-badge--ok');
    expect(badgeClass(70)).toContain('score-badge--ok');
  });

  it('ámbar (score-badge--warn) para scores 40-69', () => {
    expect(badgeClass(55)).toContain('score-badge--warn');
    expect(badgeClass(69)).toContain('score-badge--warn');
    expect(badgeClass(40)).toContain('score-badge--warn');
  });

  it('rojo (score-badge--bad) para scores < 40', () => {
    expect(badgeClass(39)).toContain('score-badge--bad');
    expect(badgeClass(0)).toContain('score-badge--bad');
  });
});

describe('ScoreGauge', () => {
  it('mismo tono por clasificación que el badge', () => {
    expect(gaugeClass(90)).toContain('score-gauge--ok');
    expect(gaugeClass(50)).toContain('score-gauge--warn');
    expect(gaugeClass(25)).toContain('score-gauge--bad');
  });

  it('aclampa el score fuera de rango antes de elegir el tono', () => {
    const { container } = render(<ScoreGauge score={120} />);
    const gauge = container.querySelector('.score-gauge');
    expect(gauge?.className).toContain('score-gauge--ok');
    expect(gauge?.getAttribute('aria-label')).toBe('Score 100 de 100');
  });
});
