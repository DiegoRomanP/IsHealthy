import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { IngredientExplanationPanel } from '../features/analyze/IngredientExplanationPanel';
import { productExplanationSchema } from '../../../../packages/shared/src/explanation';

const sampleExplanation = productExplanationSchema.parse({
  product_id: 'prod-1',
  product_name: 'Galletas Rellenitas',
  is_nutritious_verdict: 'poco_nutritivo',
  summary:
    'Este producto es poco nutritivo por su contenido de azúcares refinados, harina blanca y colorante artificial tartrazina.',
  positive_factors: ['Aporta energía rápida por sus carbohidratos.'],
  negative_factors: [
    'Contiene tartrazina (E102), un colorante sintético.',
    'Elaborado con harina refinada y azúcar invertido.',
  ],
  allergen_alerts: [
    {
      allergen: 'gluten',
      label: 'Gluten',
      triggered_by: ['Harina de trigo fortificada'],
      precautions: ['Evitar en personas con enfermedad celíaca o sensibilidad al gluten.'],
    },
    {
      allergen: 'tartrazina_sensibilidad',
      label: 'Sensibilidad a tartrazina',
      triggered_by: ['Tartracina (E102)'],
      precautions: ['Precaución en personas con asma o intolerancia a la aspirina.'],
    },
  ],
  ingredient_explanations: [
    {
      raw_name: 'Harina de trigo fortificada',
      canonical_name: 'harina de trigo fortificada',
      kind: 'ingrediente_culinario',
      is_nutritious: false,
      nutritional_value: 'Aporta carbohidratos simples y micronutrientes añadidos.',
      why_explanation: 'Es harina refinada con menor fibra que el grano entero.',
      allergens: ['gluten'],
      allergy_precautions: ['Evitar si tienes enfermedad celíaca.'],
      health_effects: 'Eleva la glucemia más rápido que la harina integral.',
      source: 'curated_oms_fao',
      known: true,
    },
    {
      raw_name: 'Tartracina (E102)',
      canonical_name: 'tartrazina',
      kind: 'colorante',
      is_nutritious: false,
      nutritional_value: 'Sin aporte nutricional.',
      why_explanation: 'Colorante artificial amarillo empleado con fines estéticos.',
      allergens: ['tartrazina_sensibilidad'],
      allergy_precautions: ['Precaución en personas sensibles a salicilatos o con asma.'],
      health_effects: 'Asociada a reacciones de hipersensibilidad en personas susceptibles.',
      source: 'curated_efsa_codex',
      known: true,
    },
  ],
});

describe('IngredientExplanationPanel', () => {
  it('renders nothing when explanation is missing', () => {
    const { container } = render(<IngredientExplanationPanel explanation={null} />);
    expect(container.firstChild).toBeNull();
  });

  it('renders verdict pill, summary, and positive/negative factors', () => {
    render(<IngredientExplanationPanel explanation={sampleExplanation} />);

    expect(screen.getByText('Poco nutritivo')).toBeTruthy();
    expect(screen.getByText(sampleExplanation.summary)).toBeTruthy();
    expect(screen.getByText('Aporta energía rápida por sus carbohidratos.')).toBeTruthy();
    expect(screen.getByText('Contiene tartrazina (E102), un colorante sintético.')).toBeTruthy();
  });

  it('renders allergy precautions banner with triggers and guidance', () => {
    render(<IngredientExplanationPanel explanation={sampleExplanation} />);

    const banner = screen.getByRole('region', { name: 'Cuidados por alergias' });
    expect(banner.textContent).toContain('Gluten');
    expect(banner.textContent).toContain('Sensibilidad a tartrazina');
    expect(banner.textContent).toContain('Harina de trigo fortificada');
    expect(banner.textContent).toContain(
      'Evitar en personas con enfermedad celíaca o sensibilidad al gluten.',
    );
  });

  it('renders per-ingredient details with nutritional value, explanation, and source', () => {
    render(<IngredientExplanationPanel explanation={sampleExplanation} />);

    expect(screen.getAllByText('Tartracina (E102)').length).toBeGreaterThanOrEqual(1);
    expect(
      screen.getByText('Colorante artificial amarillo empleado con fines estéticos.'),
    ).toBeTruthy();
    expect(screen.getByText('curated_efsa_codex')).toBeTruthy();
    expect(screen.getByText('Sin aporte nutricional.')).toBeTruthy();
  });
});
