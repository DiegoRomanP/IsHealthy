import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { RequireAuth } from '../features/auth/guards';
import { AuthProvider } from '../hooks/useAuth';
import { ApiError } from '../services/backend';
import { api } from '../services/api';

vi.mock('../services/api', () => ({
  api: {
    getMe: vi.fn(),
  },
  getImageUrl: vi.fn(() => null),
}));

const getMe = vi.mocked(api.getMe);
const TOKEN_KEY = 'isfitness_token';

function renderProtected() {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={['/']}>
          <Routes>
            <Route
              path="/"
              element={
                <RequireAuth>
                  <p>Contenido protegido</p>
                </RequireAuth>
              }
            />
            <Route path="/login" element={<p>Pantalla de login</p>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe('useAuth / RequireAuth', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
  });

  it('sale del spinner con error no-401 y Reintentar recarga la sesión', async () => {
    localStorage.setItem(TOKEN_KEY, 'token-123');
    getMe
      .mockRejectedValueOnce(new ApiError(503, 'INTERNAL_ERROR', 'Servicio no disponible'))
      .mockResolvedValueOnce({
        user: {
          id: 'user_1',
          email: 'ana@example.com',
          username: 'ana_fit',
          created_at: '2026-12-17T00:00:00Z',
        },
      });

    renderProtected();
    const retryButton = await screen.findByRole('button', { name: 'Reintentar' });

    expect(screen.getByText('No se pudo cargar tu sesión')).not.toBeNull();
    expect(screen.getByText('Servicio no disponible')).not.toBeNull();
    expect(screen.getByRole('button', { name: 'Cerrar sesión' })).not.toBeNull();
    expect(screen.queryByText('Cargando sesión…')).toBeNull();

    fireEvent.click(retryButton);
    await waitFor(() => {
      expect(screen.getByText('Contenido protegido')).not.toBeNull();
    });
    expect(getMe).toHaveBeenCalledTimes(2);
  });

  it('en error de red permite cerrar sesión y vuelve a /login limpio', async () => {
    localStorage.setItem(TOKEN_KEY, 'token-456');
    getMe.mockRejectedValueOnce(new Error('Failed to fetch'));

    renderProtected();
    await screen.findByText('No se pudo cargar tu sesión');
    expect(screen.getByText('Failed to fetch')).not.toBeNull();

    fireEvent.click(screen.getByRole('button', { name: 'Cerrar sesión' }));
    await waitFor(() => {
      expect(screen.getByText('Pantalla de login')).not.toBeNull();
    });
    expect(localStorage.getItem(TOKEN_KEY)).toBeNull();
    expect(screen.queryByText('No se pudo cargar tu sesión')).toBeNull();
  });
});
