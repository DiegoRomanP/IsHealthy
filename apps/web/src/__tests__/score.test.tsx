import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { ScoreBadge } from '../components/ui/ScoreBadge';
import { ScoreGauge } from '../components/ui/ScoreGauge';

function renderBadge(score: number) {
  return render(<ScoreBadge score={score} />);
}

function renderGauge(score: number, showScale?: boolean) {
  return render(<ScoreGauge score={score} showScale={showScale} />);
}

describe('ScoreBadge', () => {
  it('verde (score-badge--ok), icono y veredicto Sano para scores >= 70', () => {
    const view = renderBadge(85);
    const badge = view.container.querySelector('.score-badge');
    expect(badge?.className).toContain('score-badge--ok');
    expect(badge?.textContent).toContain('85');
    expect(badge?.textContent).toContain('Sano');
    expect(badge?.querySelector('svg')).not.toBeNull();
    expect(renderBadge(70).container.querySelector('.score-badge')?.className).toContain(
      'score-badge--ok',
    );
  });

  it('ámbar (score-badge--warn), icono y veredicto Ocasional para scores 40-69', () => {
    const view = renderBadge(69);
    const badge = view.container.querySelector('.score-badge');
    expect(badge?.className).toContain('score-badge--warn');
    expect(badge?.textContent).toContain('69');
    expect(badge?.textContent).toContain('Ocasional');
    expect(badge?.querySelector('svg')).not.toBeNull();
    expect(renderBadge(40).container.querySelector('.score-badge')?.className).toContain(
      'score-badge--warn',
    );
  });

  it('rojo (score-badge--bad), icono y veredicto Evitar para scores < 40', () => {
    const view = renderBadge(39);
    const badge = view.container.querySelector('.score-badge');
    expect(badge?.className).toContain('score-badge--bad');
    expect(badge?.textContent).toContain('39');
    expect(badge?.textContent).toContain('Evitar');
    expect(badge?.querySelector('svg')).not.toBeNull();
    expect(renderBadge(0).container.querySelector('.score-badge')?.className).toContain(
      'score-badge--bad',
    );
  });
});

describe('ScoreGauge', () => {
  it('muestra tono, icono SVG, veredicto y barra de 3 zonas con marcador', () => {
    const view = renderGauge(69);
    const gauge = view.container.querySelector('.score-gauge');
    expect(gauge?.className).toContain('score-gauge--warn');
    expect(gauge?.getAttribute('aria-label')).toBe('Score 69 de 100 — Ocasional');
    expect(gauge?.querySelector('.score-gauge__verdict')?.textContent).toBe('Ocasional');
    expect(gauge?.querySelector('.score-gauge__icon')).not.toBeNull();
    const marker = gauge?.querySelector('.score-gauge__scale-marker') as HTMLElement | null;
    expect(marker?.style.left).toBe('69%');
  });

  it('permite ocultar la escala de 3 zonas cuando showScale es false', () => {
    const view = renderGauge(82, false);
    expect(view.container.querySelector('.score-gauge__scale')).toBeNull();
  });

  it('mismo tono por clasificación que el badge', () => {
    expect(renderGauge(90).container.querySelector('.score-gauge')?.className).toContain(
      'score-gauge--ok',
    );
    expect(renderGauge(50).container.querySelector('.score-gauge')?.className).toContain(
      'score-gauge--warn',
    );
    expect(renderGauge(25).container.querySelector('.score-gauge')?.className).toContain(
      'score-gauge--bad',
    );
  });

  it('aclampa el score fuera de rango antes de elegir el tono y el veredicto', () => {
    const view = renderGauge(120);
    const gauge = view.container.querySelector('.score-gauge');
    expect(gauge?.className).toContain('score-gauge--ok');
    expect(gauge?.getAttribute('aria-label')).toBe('Score 100 de 100 — Sano');
    const marker = gauge?.querySelector('.score-gauge__scale-marker') as HTMLElement | null;
    expect(marker?.style.left).toBe('100%');
  });
});
