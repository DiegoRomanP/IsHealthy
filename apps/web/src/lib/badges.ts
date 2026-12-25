import type {
  ClaimAlert,
  PostType,
  RecognitionSource,
  VerificationStatus,
  VerificationVerdict,
} from '../services/schemas';

export const NOVA_LABELS: Record<number, string> = {
  1: 'NOVA 1 · Sin procesar',
  2: 'NOVA 2 · Ingrediente culinario',
  3: 'NOVA 3 · Procesado',
  4: 'NOVA 4 · Ultraprocesado',
};

export function novaTone(group: number): 'ok' | 'info' | 'warn' | 'bad' {
  if (group === 1) return 'ok';
  if (group === 2) return 'info';
  if (group === 3) return 'warn';
  return 'bad';
}

export const VERIFICATION_LABELS: Record<VerificationStatus, string> = {
  unverified: 'Sin verificar',
  community_verified: 'Verificado por la comunidad',
  disputed: 'En disputa',
};

export const VERIFICATION_TONES: Record<VerificationStatus, 'none' | 'ok' | 'bad'> = {
  unverified: 'none',
  community_verified: 'ok',
  disputed: 'bad',
};

export const RECOGNITION_SOURCE_LABELS: Record<RecognitionSource, string> = {
  cache: 'Caché',
  barcode: 'Código de barras',
  visual: 'Reconocimiento visual',
  ocr_fast: 'OCR rápido',
  ocr_vlm: 'OCR avanzado',
  manual: 'Manual',
  open_food_facts: 'Open Food Facts',
};

export const SEVERITY_LABELS: Record<ClaimAlert['severity'], string> = {
  high: 'Alta',
  medium: 'Media',
  low: 'Baja',
};

export const POST_TYPE_LABELS: Record<PostType, string> = {
  warning: 'Alerta',
  misleading_claim: 'Engañoso',
  alternative: 'Alternativa',
  review: 'Reseña',
  discovery: 'Descubrimiento',
};

export const POST_TYPE_TONES: Record<PostType, 'warn' | 'bad' | 'ok' | 'info' | 'none'> = {
  warning: 'warn',
  misleading_claim: 'bad',
  alternative: 'ok',
  review: 'info',
  discovery: 'none',
};

export const VERDICT_LABELS: Record<VerificationVerdict, string> = {
  confirm: 'Confirmar etiqueta',
  dispute_ocr: 'Error de OCR',
  dispute_formula_changed: 'Fórmula cambió',
  wrong_product: 'Producto equivocado',
};
