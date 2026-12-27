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
    searchProducts: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

vi.mock('../lib/image', () => ({
  compressToWebP: vi.fn(async (image: Blob) => image),
}));

const uploadImage = vi.mocked(api.uploadImage);
const createPost = vi.mocked(api.createPost);
const searchProducts = vi.mocked(api.searchProducts);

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

function renderCompose(state?: unknown) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[{ pathname: '/compose', state }]}>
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
    searchProducts.mockResolvedValue({
      products: [
        {
          id: 'alt_1',
          name: 'Arroz Integral Orgánico 100%',
          brand: 'Tierra Viva',
          score: 74,
          classification: 'saludable',
        },
      ],
      next_cursor: null,
    });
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

  it('precarga post_type desde route state y envía alternativa seleccionada', async () => {
    createPost.mockResolvedValueOnce({ post: { ...createdPost, post_type: 'misleading_claim' } });

    renderCompose({
      product: {
        id: 'arroz_1',
        name: 'Arroz Integral Premium',
        brand: 'Molino Falso',
        score: 31,
        classification: 'no_saludable',
      },
      post_type: 'misleading_claim',
    });

    const misleadingChip = screen.getByRole('radio', { name: 'Engañoso' });
    expect(misleadingChip.getAttribute('aria-checked')).toBe('true');

    await waitFor(() => {
      expect(screen.getByText(/Arroz Integral Orgánico 100%/)).not.toBeNull();
    });

    fireEvent.change(screen.getByLabelText('Alternativa más saludable (opcional)'), {
      target: { value: 'alt_1' },
    });
    fireEvent.change(screen.getByLabelText('¿Qué quieres compartir?'), {
      target: { value: 'Alerta de etiqueta engañosa' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Publicar/i }));

    await waitFor(() => {
      expect(createPost).toHaveBeenCalledWith(
        expect.objectContaining({
          product_id: 'arroz_1',
          post_type: 'misleading_claim',
          alternative_product_id: 'alt_1',
        }),
      );
    });
  });

  it('permite navegar el radiogroup de tipo de publicación con teclado', () => {
    renderCompose();
    const discovery = screen.getByRole('radio', { name: 'Descubrimiento' });
    const warning = screen.getByRole('radio', { name: 'Advertencia' });
    const review = screen.getByRole('radio', { name: 'Reseña' });

    expect(discovery.getAttribute('aria-checked')).toBe('true');
    expect(discovery.getAttribute('tabindex')).toBe('0');
    expect(warning.getAttribute('tabindex')).toBe('-1');

    fireEvent.keyDown(discovery, { key: 'ArrowRight' });
    expect(warning.getAttribute('aria-checked')).toBe('true');
    expect(warning.getAttribute('tabindex')).toBe('0');
    expect(document.activeElement).toBe(warning);

    fireEvent.keyDown(warning, { key: 'End' });
    expect(review.getAttribute('aria-checked')).toBe('true');
    expect(document.activeElement).toBe(review);

    fireEvent.keyDown(review, { key: 'Home' });
    expect(discovery.getAttribute('aria-checked')).toBe('true');
    expect(document.activeElement).toBe(discovery);

    fireEvent.keyDown(discovery, { key: 'ArrowLeft' });
    expect(review.getAttribute('aria-checked')).toBe('true');
    expect(document.activeElement).toBe(review);
  });
});
