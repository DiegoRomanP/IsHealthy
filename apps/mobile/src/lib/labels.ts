import type {
  PostType,
  RecognitionSource,
  VerificationStatus,
  VerificationVerdict,
} from '../services/schemas';
import { colors } from '../styles/theme';

export const recognitionSourceLabels: Record<RecognitionSource, string> = {
  cache: 'Caché',
  barcode: 'Código de barras',
  visual: 'Reconocimiento visual',
  ocr_fast: 'OCR rápido',
  ocr_vlm: 'OCR avanzado',
  manual: 'Manual',
  open_food_facts: 'Open Food Facts',
};

export const verificationStatusMeta: Record<
  VerificationStatus,
  { label: string; fg: string; bg: string }
> = {
  unverified: { label: 'Sin verificar', fg: colors.textMuted, bg: colors.bg },
  community_verified: { label: 'Verificado', fg: colors.ok, bg: colors.okSoft },
  disputed: { label: 'En disputa', fg: colors.bad, bg: colors.badSoft },
};

export const verificationVerdictLabels: Record<VerificationVerdict, string> = {
  confirm: 'Confirmar',
  dispute_ocr: 'Error OCR',
  dispute_formula_changed: 'Fórmula cambió',
  wrong_product: 'Producto equivocado',
};

export const claimSeverityMeta: Record<
  'low' | 'medium' | 'high',
  { label: string; fg: string; bg: string }
> = {
  low: { label: 'Baja', fg: colors.textMuted, bg: colors.bg },
  medium: { label: 'Media', fg: colors.warn, bg: colors.warnSoft },
  high: { label: 'Alta', fg: colors.bad, bg: colors.badSoft },
};

export function novaMeta(novaGroup: number): { label: string; fg: string; bg: string } {
  if (novaGroup === 1) return { label: 'NOVA 1 · Sin procesar', fg: colors.ok, bg: colors.okSoft };
  if (novaGroup === 2) return { label: 'NOVA 2 · Ingrediente culinario', fg: colors.ok, bg: colors.okSoft };
  if (novaGroup === 3) return { label: 'NOVA 3 · Procesado', fg: colors.warn, bg: colors.warnSoft };
  return { label: 'NOVA 4 · Ultraprocesado', fg: colors.bad, bg: colors.badSoft };
}

export const postTypeMeta: Record<PostType, { label: string; fg: string; bg: string }> = {
  misleading_claim: { label: 'Engañoso', fg: colors.bad, bg: colors.badSoft },
  warning: { label: 'Alerta', fg: colors.warn, bg: colors.warnSoft },
  alternative: { label: 'Alternativa', fg: colors.ok, bg: colors.okSoft },
  review: { label: 'Reseña', fg: colors.text, bg: colors.bg },
  discovery: { label: 'Descubrimiento', fg: colors.primaryStrong, bg: colors.okSoft },
};
