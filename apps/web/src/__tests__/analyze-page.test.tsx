import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AnalyzePage from '../features/analyze/AnalyzePage';
import { api } from '../services/api';
import {
  DEFAULT_RECOGNITION_DISCLAIMER,
  type AnalysisResponse,
  type Nutrition,
} from '../services/schemas';

vi.mock('../services/api', () => ({
  api: {
    analyzeImage: vi.fn(),
    confirmVisualMatch: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

vi.mock('../lib/image', () => ({
  compressToWebP: vi.fn(async (image: Blob) => image),
}));

const analyzeImage = vi.mocked(api.analyzeImage);
const confirmVisualMatch = vi.mocked(api.confirmVisualMatch);

const nutrition: Nutrition = {
  serving_size: '30 g',
  calories_kcal: 112,
  sugars_g: 8.4,
  added_sugars_g: null,
  sodium_mg: 60,
  saturated_fat_g: null,
  fiber_g: 2,
  protein_g: null,
};

function renderAnalyze() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/analyze']}>
        <Routes>
          <Route path="/analyze" element={<AnalyzePage />} />
          <Route path="/compose" element={<div>Compose Destination</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function analyzeFile(container: HTMLElement): Promise<void> {
  const input = container.querySelector('input[type="file"]');
  expect(input).not.toBeNull();
  fireEvent.change(input as HTMLInputElement, {
    target: { files: [new File(['foto'], 'etiqueta.png', { type: 'image/png' })] },
  });
  await waitFor(() => {
    expect(screen.getByAltText('Foto seleccionada para analizar')).not.toBeNull();
  });
  fireEvent.click(screen.getByRole('button', { name: 'Analizar' }));
}

describe('AnalyzePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('muestra todos los ingredientes aunque ninguno coincida y omite "·" si brand es null', async () => {
    const response: AnalysisResponse = {
      analysis: {
        fingerprint: 'sha256:abc',
        product: { id: 'prod_1', name: 'Barrita', brand: null },
        ingredients: [
          { name: 'agua', matched: false, harm_score: null, category: null, description: null },
          {
            name: 'arándanos',
            matched: false,
            harm_score: null,
            category: null,
            description: null,
          },
        ],
        nutrition,
        score: 74,
        classification: 'saludable',
        warnings: [],
      },
      cached: false,
    };
    analyzeImage.mockResolvedValue(response);

    const { container } = renderAnalyze();
    await analyzeFile(container);

    await waitFor(() => {
      expect(screen.getByText('agua')).not.toBeNull();
    });
    expect(screen.getByText('arándanos')).not.toBeNull();
    expect(screen.getAllByText('no vigilado')).toHaveLength(2);
    expect(screen.getByText(/Buena señal/)).not.toBeNull();
    expect(screen.getByRole('heading', { name: 'Barrita' })).not.toBeNull();
    expect(document.body.textContent).not.toContain('·');
  });

  it('distingue ingredientes vigilados de los no vigilados con brand presente', async () => {
    const response: AnalysisResponse = {
      analysis: {
        fingerprint: 'sha256:def',
        product: { id: 'prod_2', name: 'Barrita', brand: 'Marca' },
        ingredients: [
          {
            name: 'azúcar',
            matched: true,
            harm_score: 70,
            category: 'riesgoso',
            description: 'Endulzante añadido',
          },
          {
            name: 'arándanos',
            matched: false,
            harm_score: null,
            category: null,
            description: null,
          },
        ],
        nutrition,
        score: 45,
        classification: 'moderado',
        warnings: [],
      },
      cached: true,
    };
    analyzeImage.mockResolvedValue(response);

    const { container } = renderAnalyze();
    await analyzeFile(container);

    await waitFor(() => {
      expect(screen.getByText('azúcar')).not.toBeNull();
    });
    expect(screen.getByText('arándanos')).not.toBeNull();
    expect(screen.getByText('riesgoso')).not.toBeNull();
    expect(screen.getByText('Endulzante añadido')).not.toBeNull();
    expect(screen.getAllByText('no vigilado')).toHaveLength(1);
    expect(screen.getByRole('heading', { name: /Barrita.*·.*Marca/ })).not.toBeNull();
  });

  it('muestra banner de disclaimer visual, alertas de Arroz Integral y permite forzar OCR', async () => {
    const initialResponse: AnalysisResponse = {
      analysis: {
        fingerprint: 'sha256:arroz',
        product: { id: 'arroz_1', name: 'Arroz Integral Premium', brand: 'Molino Falso' },
        ingredients: [
          {
            name: 'arroz blanco pulido',
            matched: true,
            harm_score: 65,
            category: 'refinado',
            description: 'Grano refinado.',
          },
        ],
        nutrition,
        score: 31,
        classification: 'no_saludable',
        warnings: [],
        claim_alerts: [
          {
            code: 'MISLEADING_WHOLE_GRAIN',
            severity: 'high',
            claim_detected: 'integral',
            evidence: ['arroz blanco pulido', 'colorante caramelo e150d', 'benzoato de sodio'],
            explanation:
              'Se anuncia como integral pero su primer ingrediente es arroz blanco pulido y contiene colorante caramelo E150d.',
          },
        ],
        nova_group: 4,
        barcode: '7501055300013',
        category: 'cereales',
        recognition_source: 'visual',
        confidence: 0.91,
        requires_confirmation: true,
        disclaimer: DEFAULT_RECOGNITION_DISCLAIMER,
        verification_status: 'unverified',
      },
      cached: false,
      job_id: 'job_123',
      status: 'needs_confirmation',
      candidates: [
        {
          product_id: 'arroz_1',
          name: 'Arroz Integral Premium',
          brand: 'Molino Falso',
          score: 31,
          classification: 'no_saludable',
          similarity: 0.91,
          image_id: null,
        },
        {
          product_id: 'arroz_2',
          name: 'Arroz Integral Orgánico 100%',
          brand: 'Tierra Viva',
          score: 74,
          classification: 'saludable',
          similarity: 0.78,
          image_id: null,
        },
      ],
    };

    const ocrResponse: AnalysisResponse = {
      analysis: {
        ...initialResponse.analysis,
        recognition_source: 'ocr_fast',
        requires_confirmation: false,
        disclaimer: null,
      },
      cached: false,
      job_id: 'job_123',
      status: 'completed',
      candidates: [],
    };

    analyzeImage.mockResolvedValue(initialResponse);
    confirmVisualMatch.mockResolvedValue({
      job: {
        id: 'job_123',
        status: 'completed',
        image_id: 'img_1',
        barcode: '7501055300013',
        result_product_id: 'arroz_1',
        candidates: [],
        ocr_provider: 'mock_ocr_fast',
        latency_ms: 400,
        error_code: null,
        created_at: '2026-12-25T00:00:00Z',
        updated_at: '2026-12-25T00:00:01Z',
      },
      analysis: ocrResponse,
    });

    const { container } = renderAnalyze();
    fireEvent.change(screen.getByLabelText('Código de barras (opcional)'), {
      target: { value: '7501055300013' },
    });
    await analyzeFile(container);

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain(DEFAULT_RECOGNITION_DISCLAIMER);
    });
    expect(analyzeImage).toHaveBeenCalledWith(expect.any(Blob), {
      barcode: '7501055300013',
      forceOcr: undefined,
    });
    expect(screen.getByText('Confianza 91%')).not.toBeNull();
    expect(screen.getByText('NOVA 4 · Ultraprocesado')).not.toBeNull();
    expect(screen.getByText('Posible publicidad engañosa')).not.toBeNull();
    expect(screen.getByText(/Promesa: “integral”/)).not.toBeNull();
    expect(screen.getByText('colorante caramelo e150d')).not.toBeNull();
    expect(screen.getByText('benzoato de sodio')).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Sí, es este producto' })).not.toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'No es este / Escanear ingredientes' }));

    await waitFor(() => {
      expect(confirmVisualMatch).toHaveBeenCalledWith('job_123', { action: 'force_ocr' });
    });
    await waitFor(() => {
      expect(screen.getByText('OCR rápido')).not.toBeNull();
    });
  });

  it('maneja job_id null y status null sin llamar a confirmVisualMatch', async () => {
    const response: AnalysisResponse = {
      analysis: {
        fingerprint: 'sha256:nulljob',
        product: { id: 'prod_null', name: 'Avena natural', brand: 'Campo' },
        ingredients: [
          { name: 'avena', matched: false, harm_score: null, category: null, description: null },
        ],
        nutrition,
        score: 88,
        classification: 'saludable',
        warnings: [],
        recognition_source: 'visual',
        confidence: 0.85,
        requires_confirmation: true,
        disclaimer: DEFAULT_RECOGNITION_DISCLAIMER,
      },
      cached: false,
      job_id: null,
      status: null,
      candidates: [
        {
          product_id: 'prod_null',
          name: 'Avena natural',
          brand: 'Campo',
          score: 88,
          classification: 'saludable',
          similarity: 0.85,
          image_id: null,
        },
      ],
    };
    analyzeImage.mockResolvedValue(response);

    const { container } = renderAnalyze();
    await analyzeFile(container);

    await waitFor(() => {
      expect(screen.getByRole('button', { name: 'Sí, es este producto' })).not.toBeNull();
    });

    fireEvent.click(screen.getByRole('button', { name: 'Sí, es este producto' }));
    expect(confirmVisualMatch).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: 'No es este / Escanear ingredientes' }));
    await waitFor(() => {
      expect(analyzeImage).toHaveBeenCalledTimes(2);
    });
    expect(confirmVisualMatch).not.toHaveBeenCalled();
    expect(analyzeImage).toHaveBeenLastCalledWith(expect.any(Blob), {
      barcode: undefined,
      forceOcr: true,
    });
  });

  it('marca como confirmado automáticamente cuando requires_confirmation es false y status es null', async () => {
    const response: AnalysisResponse = {
      analysis: {
        fingerprint: 'sha256:auto',
        product: { id: 'prod_auto', name: 'Yogur griego', brand: null },
        ingredients: [
          { name: 'leche', matched: false, harm_score: null, category: null, description: null },
        ],
        nutrition,
        score: 82,
        classification: 'saludable',
        warnings: [],
        recognition_source: 'visual',
        requires_confirmation: false,
        disclaimer: DEFAULT_RECOGNITION_DISCLAIMER,
      },
      cached: true,
      job_id: null,
      status: null,
    };
    analyzeImage.mockResolvedValue(response);

    const { container } = renderAnalyze();
    await analyzeFile(container);

    await waitFor(() => {
      expect(screen.getByText('Yogur griego')).not.toBeNull();
    });
    expect(screen.queryByRole('button', { name: 'Sí, es este producto' })).toBeNull();
    expect(confirmVisualMatch).not.toHaveBeenCalled();
  });
});
