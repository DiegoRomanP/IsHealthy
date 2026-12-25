import { z } from 'zod';

/**
 * Espejo Zod del contrato v1 (docs/api.md). Toda respuesta de la API (real o
 * mock) se valida con estos schemas antes de llegar a la UI.
 */

// ---------- Primitivas ----------

export const classificationSchema = z.enum(['saludable', 'moderado', 'no_saludable']);
export type Classification = z.infer<typeof classificationSchema>;

export const userRefSchema = z.object({ id: z.string(), username: z.string() });
export type UserRef = z.infer<typeof userRefSchema>;

export const userSchema = z.object({
  id: z.string(),
  email: z.string(),
  username: z.string(),
  created_at: z.string(),
});
export type User = z.infer<typeof userSchema>;

export const productRefSchema = z.object({
  id: z.string(),
  name: z.string(),
  /** El fabricante puede no declararse (null en el contrato Pydantic). */
  brand: z.string().nullable(),
  /** Placeholder hasta que el producto tenga análisis (null en el contrato). */
  score: z.number().int().min(0).max(100).nullable(),
  classification: classificationSchema.nullable(),
});
export type ProductRef = z.infer<typeof productRefSchema>;

// ---------- Recursos ----------

export const postSchema = z.object({
  id: z.string(),
  user: userRefSchema,
  /** null en posts solo-imagen (contrato v1: content es string|null). */
  content: z.string().nullable(),
  image_id: z.string().nullable(),
  product: productRefSchema.nullable(),
  comments_count: z.number().int(),
  likes_count: z.number().int(),
  liked_by_me: z.boolean(),
  created_at: z.string(),
});
export type Post = z.infer<typeof postSchema>;

export const commentSchema = z.object({
  id: z.string(),
  post_id: z.string(),
  user: userRefSchema,
  content: z.string(),
  created_at: z.string(),
});
export type Comment = z.infer<typeof commentSchema>;

// El servidor devuelve null en valores no declarados por el fabricante
// (p. ej. added_sugars_g): la UI renderiza 'no declarado' para nulls.
export const nutritionSchema = z.object({
  serving_size: z.string().nullable(),
  calories_kcal: z.number().nullable(),
  sugars_g: z.number().nullable(),
  added_sugars_g: z.number().nullable(),
  sodium_mg: z.number().nullable(),
  saturated_fat_g: z.number().nullable(),
  fiber_g: z.number().nullable(),
  protein_g: z.number().nullable(),
});
export type Nutrition = z.infer<typeof nutritionSchema>;

export const warningSchema = z.object({
  // Pydantic lo declara str; las reglas actuales usan ingredient | nutrient.
  type: z.string(),
  code: z.string(),
  message: z.string(),
});
export type Warning = z.infer<typeof warningSchema>;

export const analysisIngredientSchema = z.object({
  name: z.string(),
  matched: z.boolean(),
  harm_score: z.number().nullable(),
  category: z.string().nullable(),
  description: z.string().nullable(),
});
export type AnalysisIngredient = z.infer<typeof analysisIngredientSchema>;

export const analysisSchema = z.object({
  fingerprint: z.string(),
  product: z.object({ id: z.string(), name: z.string(), brand: z.string().nullable() }),
  ingredients: z.array(analysisIngredientSchema),
  nutrition: nutritionSchema,
  score: z.number().int().min(0).max(100),
  classification: classificationSchema,
  warnings: z.array(warningSchema),
});
export type Analysis = z.infer<typeof analysisSchema>;

export const productDetailSchema = z.object({
  id: z.string(),
  name: z.string(),
  brand: z.string().nullable(),
  fingerprint: z.string(),
  score: z.number().int().min(0).max(100).nullable(),
  classification: classificationSchema.nullable(),
  nutrition: nutritionSchema.nullable(),
  warnings: z.array(warningSchema),
  analysis_count: z.number().int(),
  created_at: z.string(),
});
export type ProductDetail = z.infer<typeof productDetailSchema>;

// ---------- Respuestas ----------

export const authResponseSchema = z.object({ user: userSchema, token: z.string() });
export type AuthResponse = z.infer<typeof authResponseSchema>;

export const meResponseSchema = z.object({ user: userSchema });
export type MeResponse = z.infer<typeof meResponseSchema>;

export const feedResponseSchema = z.object({
  posts: z.array(postSchema),
  next_cursor: z.string().nullable(),
});
export type FeedResponse = z.infer<typeof feedResponseSchema>;

export const postResponseSchema = z.object({ post: postSchema });
export type PostResponse = z.infer<typeof postResponseSchema>;

export const commentsResponseSchema = z.object({
  comments: z.array(commentSchema),
  next_cursor: z.string().nullable(),
});
export type CommentsResponse = z.infer<typeof commentsResponseSchema>;

export const commentResponseSchema = z.object({ comment: commentSchema });
export type CommentResponse = z.infer<typeof commentResponseSchema>;

export const likeResponseSchema = z.object({
  post_id: z.string(),
  likes_count: z.number().int(),
  liked_by_me: z.boolean(),
});
export type LikeResponse = z.infer<typeof likeResponseSchema>;

export const analysisResponseSchema = z.object({
  analysis: analysisSchema,
  cached: z.boolean(),
});
export type AnalysisResponse = z.infer<typeof analysisResponseSchema>;

export const productResponseSchema = z.object({ product: productDetailSchema });
export type ProductResponse = z.infer<typeof productResponseSchema>;

export const productsResponseSchema = z.object({
  products: z.array(productRefSchema),
  next_cursor: z.string().nullable(),
});
export type ProductsResponse = z.infer<typeof productsResponseSchema>;

export const imageUploadResponseSchema = z.object({ image_id: z.string(), url: z.string() });
export type ImageUploadResponse = z.infer<typeof imageUploadResponseSchema>;

// ---------- Requests (espejo de la validación server-side) ----------

export const registerRequestSchema = z.object({
  email: z.string().trim().toLowerCase().email().max(254),
  password: z.string().min(8).max(128),
  username: z.string().trim().toLowerCase().regex(/^[a-z0-9_]{3,20}$/),
});
export type RegisterRequest = z.infer<typeof registerRequestSchema>;

export const loginRequestSchema = z.object({
  email: z.string().trim().toLowerCase().email().max(254),
  password: z.string().min(8).max(128),
});
export type LoginRequest = z.infer<typeof loginRequestSchema>;

/** Al menos uno de content / image_id / product_id debe existir. */
export const createPostRequestSchema = z
  .object({
    content: z.string().max(2000).nullish(),
    image_id: z.string().max(25).nullish(),
    product_id: z.string().max(25).nullish(),
  })
  .refine(
    (value) => Boolean(value.content?.trim() || value.image_id || value.product_id),
    { message: 'Incluye texto, una imagen o un producto analizado' },
  );
export type CreatePostRequest = z.infer<typeof createPostRequestSchema>;

export const createCommentRequestSchema = z.object({
  content: z.string().min(1).max(1000),
});
export type CreateCommentRequest = z.infer<typeof createCommentRequestSchema>;
