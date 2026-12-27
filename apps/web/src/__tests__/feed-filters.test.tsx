import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import FeedPage from '../features/feed/FeedPage';
import { api } from '../services/api';
import type { Post } from '../services/schemas';

vi.mock('../services/api', () => ({
  api: {
    getFeed: vi.fn(),
    deletePost: vi.fn(),
    likePost: vi.fn(),
    unlikePost: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    user: { id: 'u1', email: 'ana@ejemplo.com', username: 'ana_fit', created_at: '2026-12-01T00:00:00Z' },
  }),
}));

const getFeed = vi.mocked(api.getFeed);

const misleadingPost: Post = {
  id: 'post_m',
  user: { id: 'u2', username: 'sara_verde' },
  content: 'Ojo con este arroz falso integral.',
  image_id: null,
  product: {
    id: 'arroz_1',
    name: 'Arroz Integral Premium',
    brand: 'Molino Falso',
    score: 31,
    classification: 'no_saludable',
  },
  post_type: 'misleading_claim',
  alternative_product: {
    id: 'arroz_2',
    name: 'Arroz Integral Orgánico 100%',
    brand: 'Tierra Viva',
    score: 74,
    classification: 'saludable',
  },
  comments_count: 1,
  likes_count: 10,
  liked_by_me: false,
  created_at: '2026-12-25T00:00:00Z',
};

const reviewPost: Post = {
  id: 'post_r',
  user: { id: 'u3', username: 'diego_gym' },
  content: 'Buena proteína de vainilla.',
  image_id: null,
  product: null,
  post_type: 'review',
  comments_count: 0,
  likes_count: 4,
  liked_by_me: false,
  created_at: '2026-12-24T00:00:00Z',
};

function renderFeed() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/']}>
        <FeedPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('FeedPage filters', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getFeed.mockImplementation(async (params) => {
      if (params.post_type === 'misleading_claim') {
        return { posts: [misleadingPost], next_cursor: null };
      }
      return { posts: [misleadingPost, reviewPost], next_cursor: null };
    });
  });

  it('muestra tabs de filtro, badge de tipo, alternativa más saludable y filtra por post_type', async () => {
    renderFeed();

    await waitFor(() => {
      expect(screen.getByText('Ojo con este arroz falso integral.')).not.toBeNull();
    });
    expect(screen.getByRole('tab', { name: 'Todos' })).not.toBeNull();
    expect(screen.getByRole('tab', { name: 'Descubrimientos' })).not.toBeNull();
    expect(screen.getByRole('tab', { name: 'Alertas' })).not.toBeNull();
    expect(screen.getByRole('tab', { name: 'Engañosos' })).not.toBeNull();
    expect(screen.getByRole('tab', { name: 'Alternativas' })).not.toBeNull();
    expect(screen.getByRole('tab', { name: 'Reseñas' })).not.toBeNull();
    expect(screen.getByText('Alternativa más saludable')).not.toBeNull();
    expect(screen.getByText(/Arroz Integral Orgánico 100%/)).not.toBeNull();
    expect(screen.getByText('Buena proteína de vainilla.')).not.toBeNull();

    fireEvent.click(screen.getByRole('tab', { name: 'Engañosos' }));

    await waitFor(() => {
      expect(getFeed).toHaveBeenCalledWith(
        expect.objectContaining({ post_type: 'misleading_claim' }),
      );
    });
    await waitFor(() => {
      expect(screen.queryByText('Buena proteína de vainilla.')).toBeNull();
    });
    expect(screen.getByText('Engañoso')).not.toBeNull();
    expect(screen.getByText('Ojo con este arroz falso integral.')).not.toBeNull();
  });
});
