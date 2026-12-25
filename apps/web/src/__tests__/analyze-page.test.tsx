import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import AnalyzePage from '../features/analyze/AnalyzePage';
import { api } from '../services/api';
import type { AnalysisResponse, Nutrition } from '../services/schemas';

vi.mock('../services/api', () => ({
  api: {
    analyzeImage: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

vi.mock('../lib/image', () => ({
  compressToWebP: vi.fn(async (image: Blob) => image),
}));

const analyzeImage = vi.mocked(api.analyzeImage);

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
        <AnalyzePage />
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
});
