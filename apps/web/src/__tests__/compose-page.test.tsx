import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import ComposePage from '../features/compose/ComposePage';
import { api } from '../services/api';
import type { Post } from '../services/schemas';

vi.mock('../services/api', () => ({
  api: {
    uploadImage: vi.fn(),
    createPost: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

vi.mock('../lib/image', () => ({
  compressToWebP: vi.fn(async (image: Blob) => image),
}));

const uploadImage = vi.mocked(api.uploadImage);
const createPost = vi.mocked(api.createPost);

const createdPost: Post = {
  id: 'post_1',
  user: { id: 'user_1', username: 'ana_fit' },
  content: 'Mi snack',
  image_id: 'img_1',
  product: null,
  post_type: 'discovery',
  comments_count: 0,
  likes_count: 0,
  liked_by_me: false,
  created_at: '2026-12-17T00:00:00Z',
};

function renderCompose() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={['/compose']}>
        <ComposePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function selectImage(container: HTMLElement): Promise<void> {
  const input = container.querySelector('input[type="file"]');
  expect(input).not.toBeNull();
  fireEvent.change(input as HTMLInputElement, {
    target: { files: [new File(['foto'], 'etiqueta.png', { type: 'image/png' })] },
  });
  await waitFor(() => {
    expect(screen.getByAltText('Imagen seleccionada')).not.toBeNull();
  });
}

describe('ComposePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('valida el request antes de subir la imagen', async () => {
    const { container } = renderCompose();
    await selectImage(container);
    fireEvent.change(screen.getByLabelText('¿Qué quieres compartir?'), {
      target: { value: 'a'.repeat(2001) },
    });
    fireEvent.click(screen.getByRole('button', { name: /Publicar/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('2000');
    });
    expect(uploadImage).not.toHaveBeenCalled();
    expect(createPost).not.toHaveBeenCalled();
  });

  it('muestra el error de creación y reutiliza el image_id en el reintento', async () => {
    uploadImage.mockResolvedValue({ image_id: 'img_1', url: 'http://example.test/img_1' });
    createPost
      .mockRejectedValueOnce(new Error('No se pudo crear el post'))
      .mockResolvedValueOnce({ post: createdPost });

    const { container } = renderCompose();
    fireEvent.change(screen.getByLabelText('¿Qué quieres compartir?'), {
      target: { value: 'Mi snack' },
    });
    await selectImage(container);
    fireEvent.click(screen.getByRole('button', { name: /Publicar/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('No se pudo crear el post');
    });
    expect(uploadImage).toHaveBeenCalledTimes(1);
    expect(createPost).toHaveBeenCalledTimes(1);
    expect(createPost).toHaveBeenNthCalledWith(
      1,
      expect.objectContaining({ content: 'Mi snack', image_id: 'img_1' }),
    );

    const submit = screen.getByRole('button', { name: /Publicar/i }) as HTMLButtonElement;
    await waitFor(() => {
      expect(submit.disabled).toBe(false);
    });
    fireEvent.click(submit);

    await waitFor(() => {
      expect(createPost).toHaveBeenCalledTimes(2);
    });
    expect(createPost).toHaveBeenNthCalledWith(
      2,
      expect.objectContaining({ content: 'Mi snack', image_id: 'img_1' }),
    );
    expect(uploadImage).toHaveBeenCalledTimes(1);
  });

  it('muestra el error de subida y no intenta crear el post', async () => {
    uploadImage.mockRejectedValueOnce(new Error('Imagen demasiado grande'));

    const { container } = renderCompose();
    await selectImage(container);
    fireEvent.click(screen.getByRole('button', { name: /Publicar/i }));

    await waitFor(() => {
      expect(screen.getByRole('alert').textContent).toContain('Imagen demasiado grande');
    });
    expect(createPost).not.toHaveBeenCalled();
  });
});
