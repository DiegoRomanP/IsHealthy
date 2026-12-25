import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ProductDetailPage from '../features/products/ProductDetailPage';
import { api } from '../services/api';
import type { ProductDetail } from '../services/schemas';

vi.mock('../services/api', () => ({
  api: {
    getProduct: vi.fn(),
    verifyProduct: vi.fn(),
    getProductAlternatives: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

const getProduct = vi.mocked(api.getProduct);
const verifyProduct = vi.mocked(api.verifyProduct);
const getProductAlternatives = vi.mocked(api.getProductAlternatives);

const deceptiveProduct: ProductDetail = {
  id: 'arroz_1',
  name: 'Arroz Integral Premium',
  brand: 'Molino Falso',
  fingerprint: 'sha256:arroz1',
  score: 31,
  classification: 'no_saludable',
  nova_group: 4,
  category: 'cereales',
  barcode: '7501055300013',
  verification_status: 'unverified',
  front_claims: ['integral'],
  claim_alerts: [
    {
      code: 'MISLEADING_WHOLE_GRAIN',
      severity: 'high',
      claim_detected: 'integral',
      evidence: ['arroz blanco pulido', 'colorante caramelo e150d'],
      explanation: 'Primer ingrediente es arroz blanco pulido.',
    },
  ],
  nutrition: {
    serving_size: '50 g',
    calories_kcal: 185,
    sugars_g: 2.4,
    added_sugars_g: 1.5,
    sodium_mg: 290,
    saturated_fat_g: 0.4,
    fiber_g: 0.8,
    protein_g: 3.1,
  },
  warnings: [],
  analysis_count: 5,
  created_at: '2026-12-20T00:00:00Z',
};

function renderProductDetail() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/products/arroz_1']}>
        <Routes>
          <Route path="/products/:id" element={<ProductDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('ProductDetailPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getProduct.mockResolvedValue({ product: deceptiveProduct });
    getProductAlternatives.mockResolvedValue({
      alternatives: [
        {
          id: 'arroz_2',
          name: 'Arroz Integral Orgánico 100%',
          brand: 'Tierra Viva',
          score: 74,
          classification: 'saludable',
        },
      ],
    });
    verifyProduct.mockResolvedValue({
      status: 'community_verified',
      confirms_count: 3,
      disputes_count: 0,
      user_verdict: 'confirm',
    });
  });

  it('muestra alertas de engaño, badge NOVA, alternativas y verificación comunitaria', async () => {
    renderProductDetail();

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /Arroz Integral Premium/ })).not.toBeNull();
    });

    expect(screen.getByText('NOVA 4 · Ultraprocesado')).not.toBeNull();
    expect(screen.getByText('Posible publicidad engañosa')).not.toBeNull();
    expect(screen.getByText('colorante caramelo e150d')).not.toBeNull();

    await waitFor(() => {
      expect(screen.getByText('Arroz Integral Orgánico 100%')).not.toBeNull();
    });
    expect(screen.getByText('+43 pts')).not.toBeNull();
    expect(getProductAlternatives).toHaveBeenCalledWith('arroz_1', 5);

    fireEvent.click(screen.getByRole('button', { name: 'Confirmar etiqueta' }));

    await waitFor(() => {
      expect(verifyProduct).toHaveBeenCalledWith('arroz_1', { verdict: 'confirm' });
    });
    await waitFor(() => {
      expect(screen.getByText('3 confirmaciones · 0 reportes')).not.toBeNull();
    });
    expect(screen.getAllByText('Verificado por la comunidad').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByRole('button', { name: 'Error de OCR' })).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Fórmula cambió' })).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Producto equivocado' })).not.toBeNull();
  });
});
