import type { ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { renderHook, waitFor } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useLikeToggle } from '../features/feed/hooks';
import { api } from '../services/api';
import { mockBackend } from '../services/mock';
import { setToken } from '../services/token';
import type { Post } from '../services/schemas';

/**
 * El like es optimista: onMutate escribe liked_by_me/likes_count en la
 * caché de ['feed'] antes de llamar al servidor, y onError restaura el
 * estado previo (rollback) si la mutación falla.
 */

vi.mock('../services/api', () => ({
  api: {
    likePost: vi.fn(),
    unlikePost: vi.fn(),
  },
}));

const likePost = vi.mocked(api.likePost);
const unlikePost = vi.mocked(api.unlikePost);

const basePost: Post = {
  id: 'post_1',
  user: { id: 'user_1', username: 'ana_fit' },
  content: 'Mi colación de hoy',
  image_id: null,
  product: null,
  post_type: 'discovery',
  comments_count: 0,
  likes_count: 5,
  liked_by_me: false,
  created_at: '2026-12-17T00:00:00Z',
};

function createTestClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function seedFeed(client: QueryClient, post: Post): void {
  client.setQueryData(['feed'], {
    pages: [{ posts: [post], next_cursor: null }],
    pageParams: [null],
  });
}

function readFirstPost(client: QueryClient): Post | undefined {
  const feed = client.getQueryData<{ pages: { posts: Post[] }[] }>(['feed']);
  return feed?.pages[0]?.posts[0];
}

function createWrapper(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

describe('useLikeToggle', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    unlikePost.mockResolvedValue(undefined);
  });

  it('aplica el like optimista y hace rollback cuando falla el servidor', async () => {
    // Like "colgado": no resuelve hasta que el test lo rechaza, para poder
    // observar el estado optimista antes del rollback.
    let rejectLike: ((error: Error) => void) | undefined;
    likePost.mockImplementation(
      () =>
        new Promise((_resolve, reject) => {
          rejectLike = reject;
        }),
    );

    const client = createTestClient();
    seedFeed(client, basePost);
    const { result } = renderHook(() => useLikeToggle(), {
      wrapper: createWrapper(client),
    });

    result.current.toggleLike(basePost);

    // Estado optimista visible en la caché antes de la respuesta del servidor.
    await waitFor(() => {
      expect(readFirstPost(client)?.liked_by_me).toBe(true);
      expect(readFirstPost(client)?.likes_count).toBe(6);
    });

    // El servidor falla → se restaura el estado previo.
    rejectLike?.(new Error('fallo de red'));
    await waitFor(() => {
      expect(readFirstPost(client)?.liked_by_me).toBe(false);
      expect(readFirstPost(client)?.likes_count).toBe(5);
    });

    expect(likePost).toHaveBeenCalledWith('post_1');
    expect(unlikePost).not.toHaveBeenCalled();
  });

  it('mantiene consistencia entre mockBackend likePost/unlikePost y getFeed', async () => {
    const auth = await mockBackend.login({ email: 'ana@ejemplo.com', password: 'S3creta!2026' });
    setToken(auth.token);
    const initial = await mockBackend.getFeed({ limit: 1 });
    const target = initial.posts[0];
    expect(target).toBeDefined();
    if (target === undefined) return;

    const likedRes = await mockBackend.likePost(target.id);
    expect(likedRes.liked_by_me).toBe(true);
    const afterLike = await mockBackend.getFeed({ limit: 10 });
    const foundLiked = afterLike.posts.find((item) => item.id === target.id);
    expect(foundLiked?.liked_by_me).toBe(true);
    expect(foundLiked?.likes_count).toBe(likedRes.likes_count);

    await mockBackend.unlikePost(target.id);
    const afterUnlike = await mockBackend.getFeed({ limit: 10 });
    const foundUnliked = afterUnlike.posts.find((item) => item.id === target.id);
    expect(foundUnliked?.liked_by_me).toBe(false);
    expect(foundUnliked?.likes_count).toBe(likedRes.likes_count - 1);
  });
});
