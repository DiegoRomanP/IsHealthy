import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../services/api';
import { ApiError, errorMessage } from '../services/backend';
import { clearToken, getToken, setToken } from '../services/token';
import type { AuthResponse, User } from '../services/schemas';

/**
 * Sesión basada en token JWT en localStorage:
 * - 'me' se consulta solo si hay token (cache-aside), staleTime 5 min.
 * - Un 401 limpia el token y devuelve al usuario al estado anónimo.
 * - login/register escriben el token y precargan la caché de 'me'.
 */

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous' | 'error';

interface AuthContextValue {
  status: AuthStatus;
  user: User | null;
  /** Mensaje del error no-401 de /auth/me (red/5xx); null si no aplica. */
  error: string | null;
  /** Reintenta GET /auth/me tras un error no-401. */
  retry: () => void;
  /** Aplica la respuesta de login/register (token + user) a la sesión. */
  applyAuth: (response: AuthResponse) => void;
  /** Cierra la sesión (token + caché de queries). El llamador navega. */
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }): JSX.Element {
  const [token, setTokenState] = useState<string | null>(() => getToken());
  const queryClient = useQueryClient();

  const meQuery = useQuery({
    queryKey: ['me'],
    queryFn: () => api.getMe(),
    enabled: token !== null,
    staleTime: 5 * 60_000,
    retry: false,
  });

  // Token inválido/expirado → sesión anónima.
  useEffect(() => {
    if (meQuery.isError && meQuery.error instanceof ApiError && meQuery.error.status === 401) {
      clearToken();
      setTokenState(null);
    }
  }, [meQuery.isError, meQuery.error]);

  const applyAuth = useCallback(
    (response: AuthResponse) => {
      setToken(response.token);
      queryClient.setQueryData(['me'], { user: response.user });
      setTokenState(response.token);
    },
    [queryClient],
  );

  const logout = useCallback(() => {
    clearToken();
    queryClient.clear();
    setTokenState(null);
  }, [queryClient]);

  const retry = useCallback(() => {
    void meQuery.refetch();
  }, [meQuery]);

  const value = useMemo<AuthContextValue>(() => {
    const unauthorized =
      meQuery.isError && meQuery.error instanceof ApiError && meQuery.error.status === 401;
    const user = token !== null && meQuery.isSuccess ? meQuery.data.user : null;
    const status: AuthStatus =
      token === null
        ? 'anonymous'
        : user !== null
          ? 'authenticated'
          : unauthorized
            ? 'anonymous'
            : meQuery.isError
              ? 'error'
              : 'loading';
    const error = status === 'error' ? errorMessage(meQuery.error) : null;
    return { status, user, error, retry, applyAuth, logout };
  }, [
    token,
    meQuery.isSuccess,
    meQuery.data,
    meQuery.isError,
    meQuery.error,
    retry,
    applyAuth,
    logout,
  ]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (context === null) {
    throw new Error('useAuth debe usarse dentro de <AuthProvider>');
  }
  return context;
}
