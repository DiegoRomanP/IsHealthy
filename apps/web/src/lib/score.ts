import type { Classification } from '../services/schemas';

/**
 * Umbrales de score 0-100 (docs):
 * verde ≥70, ámbar 40-69, rojo <40. harm_score usa los mismos cortes
 * invertidos (más daño = peor tono).
 */

export type ScoreTone = 'ok' | 'warn' | 'bad';

export function scoreTone(score: number): ScoreTone {
  if (score >= 70) return 'ok';
  if (score >= 40) return 'warn';
  return 'bad';
}

export function harmTone(harm: number): ScoreTone {
  if (harm >= 70) return 'bad';
  if (harm >= 40) return 'warn';
  return 'ok';
}

export const scoreToneLabels: Record<ScoreTone, string> = {
  ok: 'Sano',
  warn: 'Ocasional',
  bad: 'Evitar',
};

export function scoreVerdictLabel(score: number): string {
  return scoreToneLabels[scoreTone(score)];
}

export const classificationLabels: Record<Classification, string> = {
  saludable: 'Sano',
  moderado: 'Ocasional',
  no_saludable: 'Evitar',
};

export const classificationTones: Record<Classification, ScoreTone> = {
  saludable: 'ok',
  moderado: 'warn',
  no_saludable: 'bad',
};
