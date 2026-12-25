import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import PostDetailPage from '../features/post-detail/PostDetailPage';
import { api } from '../services/api';
import type { Post } from '../services/schemas';

vi.mock('../services/api', () => ({
  api: {
    getPost: vi.fn(),
    getComments: vi.fn(),
    createComment: vi.fn(),
    deletePost: vi.fn(),
    likePost: vi.fn(),
    unlikePost: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

vi.mock('../hooks/useAuth', () => ({
  useAuth: () => ({
    status: 'authenticated',
    user: { id: 'user_1', username: 'ana_fit' },
    error: null,
    retry: vi.fn(),
    applyAuth: vi.fn(),
    logout: vi.fn(),
  }),
}));

const getPost = vi.mocked(api.getPost);
const getComments = vi.mocked(api.getComments);
const createComment = vi.mocked(api.createComment);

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

function renderPostDetail(client: QueryClient = createTestClient()) {
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/posts/post_1']}>
        <Routes>
          <Route path="/posts/:id" element={<PostDetailPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe('PostDetailPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    getPost.mockResolvedValue({ post: basePost });
  });

  it('conserva el texto si falla el comentario y solo limpia el textarea al éxito', async () => {
    getComments.mockResolvedValue({ comments: [], next_cursor: null });
    createComment
      .mockRejectedValueOnce(new Error('No se pudo comentar'))
      .mockResolvedValueOnce({
        comment: {
          id: 'comment_1',
          post_id: 'post_1',
          user: { id: 'user_1', username: 'ana_fit' },
          content: 'Gran aporte',
          created_at: '2026-12-17T00:00:05Z',
        },
      });

    renderPostDetail();
    const textarea = (await screen.findByLabelText('Nuevo comentario')) as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Gran aporte' } });
    fireEvent.click(screen.getByRole('button', { name: 'Comentar' }));

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('No se pudo comentar');
    });
    expect(textarea.value).toBe('Gran aporte');

    const submit = screen.getByRole('button', { name: 'Comentar' }) as HTMLButtonElement;
    await waitFor(() => {
      expect(submit.disabled).toBe(false);
    });
    fireEvent.click(submit);

    await waitFor(() => {
      expect(createComment).toHaveBeenCalledTimes(2);
    });
    await waitFor(() => {
      expect(textarea.value).toBe('');
    });
  });

  it('muestra el error de comentarios en vez del EmptyState de lista vacía', async () => {
    getComments
      .mockRejectedValueOnce(new Error('Sin conexión'))
      .mockResolvedValueOnce({ comments: [], next_cursor: null });

    renderPostDetail();
    await waitFor(() => {
      expect(screen.getByText('No se pudieron cargar los comentarios')).not.toBeNull();
    });
    expect(screen.getByText('Sin conexión')).not.toBeNull();
    expect(screen.queryByText('Sin comentarios')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => {
      expect(screen.getByText('Sin comentarios')).not.toBeNull();
    });
  });

  it('conserva los comentarios visibles y muestra error inline con reintento al fallar la recarga', async () => {
    const comment = {
      id: 'comment_1',
      post_id: 'post_1',
      user: { id: 'user_2', username: 'luis_run' },
      content: 'Comentario ya cargado',
      created_at: '2026-12-17T00:00:03Z',
    };
    const client = createTestClient();
    client.setQueryData(['comments', 'post_1'], {
      pages: [{ comments: [comment], next_cursor: null }],
      pageParams: [null],
    });
    await client.invalidateQueries({ queryKey: ['comments', 'post_1'] });
    getComments
      .mockRejectedValueOnce(new Error('Sin conexión'))
      .mockResolvedValueOnce({ comments: [comment], next_cursor: null });

    renderPostDetail(client);
    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Sin conexión');
    });
    // Los comentarios ya cargados siguen visibles junto al error inline.
    expect(screen.getByText('Comentario ya cargado')).not.toBeNull();
    expect(screen.queryByText('No se pudieron cargar los comentarios')).toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
    await waitFor(() => {
      expect(screen.queryByRole('alert')).toBeNull();
    });
    expect(screen.getByText('Comentario ya cargado')).not.toBeNull();
  });

  it('conserva los comentarios si falla la paginación y permite reintentar', async () => {
    const first = {
      id: 'comment_1',
      post_id: 'post_1',
      user: { id: 'user_2', username: 'luis_run' },
      content: 'Comentario página 1',
      created_at: '2026-12-17T00:00:03Z',
    };
    getComments
      .mockRejectedValueOnce(new Error('Fallo al cargar más comentarios'))
      .mockResolvedValue({ comments: [first], next_cursor: null });
    const client = createTestClient();
    client.setQueryData(['post', 'post_1'], { post: basePost });
    client.setQueryData(['comments', 'post_1'], {
      pages: [{ comments: [first], next_cursor: 'cursor_2' }],
      pageParams: [null],
    });

    const originalObserver = globalThis.IntersectionObserver;
    class ImmediateIntersectionObserver {
      root: Element | Document | null = null;
      rootMargin = '';
      thresholds: ReadonlyArray<number> = [];
      private readonly callback: IntersectionObserverCallback;

      constructor(callback: IntersectionObserverCallback) {
        this.callback = callback;
      }

      observe(target: Element): void {
        this.callback(
          [{ isIntersecting: true, target } as IntersectionObserverEntry],
          this as unknown as IntersectionObserver,
        );
      }

      unobserve(): void {}
      disconnect(): void {}
      takeRecords(): IntersectionObserverEntry[] {
        return [];
      }
    }
    globalThis.IntersectionObserver =
      ImmediateIntersectionObserver as unknown as typeof IntersectionObserver;

    try {
      renderPostDetail(client);
      await waitFor(() => {
        expect(screen.getByRole('alert').textContent).toContain('Fallo al cargar más comentarios');
      });
      expect(screen.getByText('Comentario página 1')).not.toBeNull();
      expect(getComments).toHaveBeenCalledWith('post_1', {
        cursor: 'cursor_2',
        limit: 20,
      });

      fireEvent.click(screen.getByRole('button', { name: 'Reintentar' }));
      await waitFor(() => {
        expect(screen.queryByRole('alert')).toBeNull();
      });
      expect(screen.getByText('Comentario página 1')).not.toBeNull();
    } finally {
      globalThis.IntersectionObserver = originalObserver;
    }
  });
});
