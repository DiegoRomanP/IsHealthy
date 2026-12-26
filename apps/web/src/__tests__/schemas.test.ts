import { describe, expect, it } from 'vitest';
import {
  DEFAULT_RECOGNITION_DISCLAIMER,
  alternativesResponseSchema,
  analysisJobSchema,
  analysisResponseSchema,
  analysisSchema,
  claimAlertSchema,
  confirmVisualMatchRequestSchema,
  createPostRequestSchema,
  feedResponseSchema,
  nutritionSchema,
  postSchema,
  productDetailSchema,
  productRefSchema,
  productResponseSchema,
  productsResponseSchema,
  verificationSummarySchema,
  verifyProductRequestSchema,
  visualCandidateSchema,
} from '../services/schemas';

/**
 * Shapes reales del contrato v1 que el servidor ya devuelve: posts
 * solo-imagen (content null) y nutrición con valores no declarados (null).
 * Un parse fallido de cualquiera rompería todo el feed en modo real.
 */

const user = { id: 'user_1', username: 'ana_fit' };

const postConTexto = {
  id: 'post_1',
  user,
  content: 'Mi colación de hoy',
  image_id: null,
  product: null,
  comments_count: 1,
  likes_count: 3,
  liked_by_me: false,
  created_at: '2026-12-17T00:00:00Z',
};

const postSoloImagen = { ...postConTexto, id: 'post_2', content: null, image_id: 'img_1' };

const nutritionConNulls = {
  serving_size: '30 g',
  calories_kcal: 112,
  sugars_g: 8.4,
  added_sugars_g: null, // no declarado por el fabricante
  sodium_mg: 60,
  saturated_fat_g: null,
  fiber_g: 2.0,
  protein_g: null,
};

const analysis = {
  fingerprint: 'sha256:abc',
  product: { id: 'prod_1', name: 'Snack BerryBite', brand: 'Fruta&Go' },
  ingredients: [
    { name: 'azúcar', matched: true, harm_score: 70, category: 'riesgoso', description: null },
    { name: 'arándanos', matched: false, harm_score: null, category: null, description: null },
  ],
  nutrition: nutritionConNulls,
  score: 74,
  classification: 'saludable',
  warnings: [],
};

describe('postSchema', () => {
  it('acepta un post solo-imagen con content null', () => {
    const parsed = postSchema.parse(postSoloImagen);
    expect(parsed.content).toBeNull();
    expect(parsed.image_id).toBe('img_1');
  });

  it('sigue aceptando posts con texto y sigue rechazando content inválido', () => {
    expect(postSchema.parse(postConTexto).content).toBe('Mi colación de hoy');
    expect(() => postSchema.parse({ ...postConTexto, content: 123 })).toThrow();
  });
});

describe('nutritionSchema', () => {
  it('acepta nulls en los 8 campos (valores no declarados)', () => {
    const parsed = nutritionSchema.parse(nutritionConNulls);
    expect(parsed.added_sugars_g).toBeNull();
    expect(parsed.protein_g).toBeNull();
    expect(parsed.serving_size).toBe('30 g');
  });

  it('sigue rechazando valores de tipo incorrecto', () => {
    expect(() => nutritionSchema.parse({ ...nutritionConNulls, calories_kcal: '112' })).toThrow();
  });
});

describe('analysisSchema', () => {
  it('parsea un análisis con nutrición parcialmente null sin fallar', () => {
    const parsed = analysisSchema.parse(analysis);
    expect(parsed.nutrition.added_sugars_g).toBeNull();
    expect(parsed.score).toBe(74);
  });
});

describe('feedResponseSchema', () => {
  it('parsea un feed que mezcla posts con texto y solo-imagen', () => {
    const parsed = feedResponseSchema.parse({
      posts: [postSoloImagen, postConTexto],
      next_cursor: null,
    });
    expect(parsed.posts).toHaveLength(2);
    expect(parsed.posts[0].content).toBeNull();
    expect(parsed.posts[1].content).toBe('Mi colación de hoy');
  });
});

describe('productos con campos nullables (contrato Pydantic)', () => {
  const productRef = {
    id: 'prod_1',
    name: 'Snack BerryBite',
    brand: null,
    score: null,
    classification: null,
  };

  const productDetail = {
    id: 'prod_1',
    name: 'Snack BerryBite',
    brand: null,
    fingerprint: 'sha256:abc',
    score: null,
    classification: null,
    nutrition: null,
    warnings: [],
    analysis_count: 0,
    created_at: '2026-12-17T00:00:00Z',
  };

  it('ProductRef acepta brand, score y classification null', () => {
    const parsed = productRefSchema.parse(productRef);
    expect(parsed.brand).toBeNull();
    expect(parsed.score).toBeNull();
    expect(parsed.classification).toBeNull();
  });

  it('ProductDetail acepta brand, score, classification y nutrition null', () => {
    const parsed = productDetailSchema.parse(productDetail);
    expect(parsed.nutrition).toBeNull();
    expect(productResponseSchema.parse({ product: productDetail }).product.brand).toBeNull();
  });

  it('el listado de productos parsea items con score y classification null', () => {
    const parsed = productsResponseSchema.parse({
      products: [productRef],
      next_cursor: null,
    });
    expect(parsed.products[0].score).toBeNull();
  });
});

describe('contratos v2 y compatibilidad hacia atrás', () => {
  it('asigna post_type discovery por defecto en posts v1 y acepta alternative_product', () => {
    const v1Parsed = postSchema.parse(postConTexto);
    expect(v1Parsed.post_type).toBe('discovery');
    expect(v1Parsed.alternative_product).toBeUndefined();

    const alt = {
      id: 'prod_alt',
      name: 'Barrita avena',
      brand: 'Puro',
      score: 74,
      classification: 'saludable',
    };
    const v2Parsed = postSchema.parse({
      ...postConTexto,
      post_type: 'misleading_claim',
      alternative_product: alt,
    });
    expect(v2Parsed.post_type).toBe('misleading_claim');
    expect(v2Parsed.alternative_product?.id).toBe('prod_alt');
    expect(() => postSchema.parse({ ...postConTexto, post_type: 'invalid' })).toThrow();
  });

  it('parsea analysisSchema y analysisResponseSchema con metadata v2', () => {
    const alert = claimAlertSchema.parse({
      code: 'MISLEADING_WHOLE_GRAIN',
      severity: 'high',
      claim_detected: '100% integral',
      evidence: ['harina refinada'],
      explanation: 'Primer ingrediente refinado.',
    });
    const candidate = visualCandidateSchema.parse({
      product_id: 'prod_1',
      name: 'Snack BerryBite',
      brand: 'Fruta&Go',
      score: 74,
      classification: 'saludable',
      similarity: 0.91,
      image_id: 'img_1',
    });

    const parsed = analysisResponseSchema.parse({
      analysis: {
        ...analysis,
        claim_alerts: [alert],
        nova_group: 4,
        barcode: '7791234567890',
        category: 'barritas',
        recognition_source: 'visual',
        confidence: 0.91,
        requires_confirmation: true,
        disclaimer: DEFAULT_RECOGNITION_DISCLAIMER,
        verification_status: 'community_verified',
      },
      cached: true,
      job_id: 'job_1',
      status: 'needs_confirmation',
      candidates: [candidate],
    });

    expect(parsed.analysis.claim_alerts).toHaveLength(1);
    expect(parsed.analysis.nova_group).toBe(4);
    expect(parsed.analysis.recognition_source).toBe('visual');
    expect(parsed.analysis.disclaimer).toBe(DEFAULT_RECOGNITION_DISCLAIMER);
    expect(parsed.candidates?.[0].similarity).toBe(0.91);
    expect(() => analysisSchema.parse({ ...analysis, nova_group: 5 })).toThrow();
  });

  it('acepta job_id y status como null, omitidos o strings válidos en analysisResponseSchema', () => {
    const withNulls = analysisResponseSchema.parse({
      analysis,
      cached: false,
      job_id: null,
      status: null,
    });
    expect(withNulls.job_id).toBeNull();
    expect(withNulls.status).toBeNull();

    const omitted = analysisResponseSchema.parse({
      analysis,
      cached: true,
    });
    expect(omitted.job_id).toBeUndefined();
    expect(omitted.status).toBeUndefined();

    const withValues = analysisResponseSchema.parse({
      analysis,
      cached: false,
      job_id: 'job_42',
      status: 'completed',
    });
    expect(withValues.job_id).toBe('job_42');
    expect(withValues.status).toBe('completed');
  });

  it('parsea productDetailSchema con metadata v2 opcional', () => {
    const parsed = productDetailSchema.parse({
      id: 'prod_1',
      name: 'Snack BerryBite',
      brand: null,
      fingerprint: 'sha256:abc',
      score: 28,
      classification: 'no_saludable',
      nutrition: nutritionConNulls,
      warnings: [],
      analysis_count: 2,
      created_at: '2026-12-25T00:00:00Z',
      barcode: '7791234567890',
      category: 'snacks',
      nova_group: 4,
      front_claims: ['integral'],
      claim_alerts: [],
      verification_status: 'disputed',
      image_id: 'img_1',
    });
    expect(parsed.barcode).toBe('7791234567890');
    expect(parsed.verification_status).toBe('disputed');
  });

  it('parsea analysisJobSchema, verificationSummarySchema y alternativas', () => {
    const job = analysisJobSchema.parse({
      id: 'job_1',
      status: 'queued',
      image_id: 'img_1',
      barcode: null,
      result_product_id: null,
      ocr_provider: null,
      latency_ms: null,
      error_code: null,
      created_at: '2026-12-25T00:00:00Z',
      updated_at: '2026-12-25T00:00:00Z',
    });
    expect(job.candidates).toEqual([]);

    const summary = verificationSummarySchema.parse({
      status: 'community_verified',
      confirms_count: 4,
      disputes_count: 0,
      user_verdict: 'confirm',
    });
    expect(summary.confirms_count).toBe(4);

    const alts = alternativesResponseSchema.parse({ alternatives: [] });
    expect(alts.alternatives).toEqual([]);
  });

  it('valida requests v2 de verify, confirm y createPost', () => {
    expect(
      verifyProductRequestSchema.parse({
        verdict: 'dispute_formula_changed',
        notes: 'Cambió receta',
        suggested_correction: { nova_group: 4 },
      }).verdict,
    ).toBe('dispute_formula_changed');

    expect(
      confirmVisualMatchRequestSchema.parse({ action: 'confirm', product_id: 'prod_1' }).action,
    ).toBe('confirm');
    expect(confirmVisualMatchRequestSchema.parse({ action: 'force_ocr' }).action).toBe('force_ocr');
    expect(() => confirmVisualMatchRequestSchema.parse({ action: 'confirm' })).toThrow();

    expect(
      createPostRequestSchema.parse({
        product_id: 'prod_1',
        post_type: 'alternative',
        alternative_product_id: 'prod_2',
      }).post_type,
    ).toBe('alternative');
  });
});
