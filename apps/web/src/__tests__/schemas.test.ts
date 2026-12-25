import { describe, expect, it } from 'vitest';
import {
  analysisSchema,
  feedResponseSchema,
  nutritionSchema,
  postSchema,
  productDetailSchema,
  productRefSchema,
  productResponseSchema,
  productsResponseSchema,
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
