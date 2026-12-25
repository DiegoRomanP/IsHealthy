import type { Nutrition } from '../services/schemas';

export interface NutritionRow {
  key: keyof Nutrition;
  label: string;
  unit: string;
}

/** Filas mostradas en la tabla nutricional (porción + 7 métricas). */
export const NUTRITION_ROWS: NutritionRow[] = [
  { key: 'serving_size', label: 'Porción', unit: '' },
  { key: 'calories_kcal', label: 'Calorías', unit: 'kcal' },
  { key: 'sugars_g', label: 'Azúcares', unit: 'g' },
  { key: 'added_sugars_g', label: 'Azúcares añadidos', unit: 'g' },
  { key: 'sodium_mg', label: 'Sodio', unit: 'mg' },
  { key: 'saturated_fat_g', label: 'Grasa saturada', unit: 'g' },
  { key: 'fiber_g', label: 'Fibra', unit: 'g' },
  { key: 'protein_g', label: 'Proteína', unit: 'g' },
];
