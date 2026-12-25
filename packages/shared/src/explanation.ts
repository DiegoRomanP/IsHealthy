import { z } from 'zod';
import { nutritionSchema } from './schemas';

export const ingredientKindSchema = z.enum([
  'alimento',
  'nutriente',
  'ingrediente_culinario',
  'aditivo',
  'colorante',
  'conservante',
  'edulcorante',
  'emulsionante',
  'riesgoso',
]);
export type IngredientKind = z.infer<typeof ingredientKindSchema>;

export const nutritiousVerdictSchema = z.enum([
  'nutritivo',
  'moderado',
  'poco_nutritivo',
]);
export type NutritiousVerdict = z.infer<typeof nutritiousVerdictSchema>;

export const allergenAlertSchema = z.object({
  allergen: z.string(),
  label: z.string(),
  triggered_by: z.array(z.string()),
  precautions: z.array(z.string()),
});
export type AllergenAlert = z.infer<typeof allergenAlertSchema>;

export const ingredientExplanationSchema = z.object({
  raw_name: z.string(),
  canonical_name: z.string().nullable(),
  kind: ingredientKindSchema,
  is_nutritious: z.boolean().nullable(),
  nutritional_value: z.string(),
  why_explanation: z.string(),
  allergens: z.array(z.string()),
  allergy_precautions: z.array(z.string()),
  health_effects: z.string(),
  source: z.string(),
  known: z.boolean(),
});
export type IngredientExplanation = z.infer<typeof ingredientExplanationSchema>;

export const productExplanationSchema = z.object({
  product_id: z.string().nullable(),
  product_name: z.string(),
  is_nutritious_verdict: nutritiousVerdictSchema,
  summary: z.string(),
  positive_factors: z.array(z.string()),
  negative_factors: z.array(z.string()),
  allergen_alerts: z.array(allergenAlertSchema),
  ingredient_explanations: z.array(ingredientExplanationSchema),
});
export type ProductExplanation = z.infer<typeof productExplanationSchema>;

export const explainIngredientsRequestSchema = z.object({
  product_name: z.string().min(1).max(200),
  ingredients: z.array(z.string().min(1)).min(1).max(200),
  nutrition: nutritionSchema.nullable().optional(),
});
export type ExplainIngredientsRequest = z.infer<typeof explainIngredientsRequestSchema>;
