import { z } from 'zod';

export const classificationSchema = z.enum(['saludable', 'moderado', 'no_saludable']);
export type Classification = z.infer<typeof classificationSchema>;

export const recognitionSourceSchema = z.enum([
  'cache',
  'barcode',
  'visual',
  'ocr_fast',
  'ocr_vlm',
  'manual',
  'open_food_facts',
]);
export type RecognitionSource = z.infer<typeof recognitionSourceSchema>;

export const verificationStatusSchema = z.enum(['unverified', 'community_verified', 'disputed']);
export type VerificationStatus = z.infer<typeof verificationStatusSchema>;

export const postTypeSchema = z.enum([
  'warning',
  'misleading_claim',
  'review',
  'alternative',
  'discovery',
]);
export type PostType = z.infer<typeof postTypeSchema>;

export const verificationVerdictSchema = z.enum([
  'confirm',
  'dispute_ocr',
  'dispute_formula_changed',
  'wrong_product',
]);
export type VerificationVerdict = z.infer<typeof verificationVerdictSchema>;

export const claimAlertSchema = z.object({
  code: z.string(),
  severity: z.enum(['low', 'medium', 'high']),
  claim_detected: z.string(),
  evidence: z.array(z.string()),
  explanation: z.string(),
});
export type ClaimAlert = z.infer<typeof claimAlertSchema>;

export const visualCandidateSchema = z.object({
  product_id: z.string(),
  name: z.string(),
  brand: z.string().nullable(),
  score: z.number().int().min(0).max(100).nullable(),
  classification: classificationSchema.nullable(),
  similarity: z.number().min(0).max(1),
  image_id: z.string().nullable(),
});
export type VisualCandidate = z.infer<typeof visualCandidateSchema>;

export const analysisJobStatusSchema = z.enum([
  'queued',
  'processing',
  'needs_confirmation',
  'completed',
  'failed',
]);
export type AnalysisJobStatus = z.infer<typeof analysisJobStatusSchema>;

export const analysisJobSchema = z.object({
  id: z.string(),
  status: analysisJobStatusSchema,
  image_id: z.string(),
  barcode: z.string().nullable(),
  result_product_id: z.string().nullable(),
  candidates: z.array(visualCandidateSchema).default([]),
  ocr_provider: z.string().nullable(),
  latency_ms: z.number().int().nonnegative().nullable(),
  error_code: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type AnalysisJob = z.infer<typeof analysisJobSchema>;

export const verificationSummarySchema = z.object({
  status: verificationStatusSchema,
  confirms_count: z.number().int().nonnegative(),
  disputes_count: z.number().int().nonnegative(),
  user_verdict: verificationVerdictSchema.nullable(),
});
export type VerificationSummary = z.infer<typeof verificationSummarySchema>;

export const DEFAULT_RECOGNITION_DISCLAIMER =
  'El reconocimiento visual es aproximado y puede confundir envases similares o fórmulas modificadas. Verifica los ingredientes o fuerza un nuevo OCR.';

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
  brand: z.string().nullable(),
  score: z.number().int().min(0).max(100).nullable(),
  classification: classificationSchema.nullable(),
});
export type ProductRef = z.infer<typeof productRefSchema>;

export const postSchema = z.object({
  id: z.string(),
  user: userRefSchema,
  content: z.string().nullable(),
  image_id: z.string().nullable(),
  product: productRefSchema.nullable(),
  post_type: postTypeSchema.default('discovery'),
  alternative_product: productRefSchema.nullable().optional(),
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
  claim_alerts: z.array(claimAlertSchema).optional(),
  nova_group: z.number().int().min(1).max(4).nullable().optional(),
  barcode: z.string().nullable().optional(),
  category: z.string().nullable().optional(),
  recognition_source: recognitionSourceSchema.optional(),
  confidence: z.number().min(0).max(1).nullable().optional(),
  requires_confirmation: z.boolean().optional(),
  disclaimer: z.string().nullable().optional(),
  verification_status: verificationStatusSchema.optional(),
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
  barcode: z.string().nullable().optional(),
  category: z.string().nullable().optional(),
  nova_group: z.number().int().min(1).max(4).nullable().optional(),
  front_claims: z.array(z.string()).optional(),
  claim_alerts: z.array(claimAlertSchema).optional(),
  verification_status: verificationStatusSchema.optional(),
  image_id: z.string().nullable().optional(),
});
export type ProductDetail = z.infer<typeof productDetailSchema>;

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
  job_id: z.string().optional(),
  status: analysisJobStatusSchema.optional(),
  candidates: z.array(visualCandidateSchema).optional(),
});
export type AnalysisResponse = z.infer<typeof analysisResponseSchema>;

export const alternativesResponseSchema = z.object({
  alternatives: z.array(productRefSchema),
});
export type AlternativesResponse = z.infer<typeof alternativesResponseSchema>;

export const productResponseSchema = z.object({ product: productDetailSchema });
export type ProductResponse = z.infer<typeof productResponseSchema>;

export const productsResponseSchema = z.object({
  products: z.array(productRefSchema),
  next_cursor: z.string().nullable(),
});
export type ProductsResponse = z.infer<typeof productsResponseSchema>;

export const imageUploadResponseSchema = z.object({ image_id: z.string(), url: z.string() });
export type ImageUploadResponse = z.infer<typeof imageUploadResponseSchema>;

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

export const createPostRequestSchema = z
  .object({
    content: z.string().max(2000).nullish(),
    image_id: z.string().max(25).nullish(),
    product_id: z.string().max(25).nullish(),
    post_type: postTypeSchema.optional(),
    alternative_product_id: z.string().max(25).nullish(),
  })
  .refine(
    (value) => Boolean(value.content?.trim() || value.image_id || value.product_id),
    { message: 'Incluye texto, una imagen o un producto analizado' },
  );
export type CreatePostRequest = z.infer<typeof createPostRequestSchema>;

export const verifyProductRequestSchema = z.object({
  verdict: verificationVerdictSchema,
  notes: z.string().max(1000).nullish(),
  suggested_correction: z.record(z.unknown()).nullish(),
});
export type VerifyProductRequest = z.infer<typeof verifyProductRequestSchema>;

export const confirmVisualMatchRequestSchema = z.discriminatedUnion('action', [
  z.object({
    action: z.literal('confirm'),
    product_id: z.string().min(1).max(25),
  }),
  z.object({
    action: z.literal('force_ocr'),
  }),
]);
export type ConfirmVisualMatchRequest = z.infer<typeof confirmVisualMatchRequestSchema>;

export const createCommentRequestSchema = z.object({
  content: z.string().min(1).max(1000),
});
export type CreateCommentRequest = z.infer<typeof createCommentRequestSchema>;
