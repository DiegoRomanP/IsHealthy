import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../services/api';
import { ApiError } from '../services/backend';
import { getToken, setToken, clearToken } from '../services/token';
import type { User } from '../services/schemas';

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous';

interface AuthContextValue {
  status: AuthStatus;
  user: User | null;
  applyAuth: (token: string, user: User) => void;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }): JSX.Element {
  const queryClient = useQueryClient();
  const [token, setTokenState] = useState<string | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    void (async () => {
      const stored = await getToken();
      if (!cancelled) setTokenState(stored);
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const meQuery = useQuery({
    queryKey: ['me'],
    queryFn: () => api.getMe(),
    enabled: token !== undefined && token !== null,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

  // 401 (p. ej. token huérfano tras reiniciar el mock) → sesión anónima.
  useEffect(() => {
    if (meQuery.error instanceof ApiError && meQuery.error.status === 401) {
      void clearToken();
      queryClient.removeQueries({ queryKey: ['me'] });
      setTokenState(null);
    }
  }, [meQuery.error, queryClient]);

  const status: AuthStatus =
    token === undefined || (token !== null && meQuery.isPending)
      ? 'loading'
      : token === null || meQuery.error !== null
        ? 'anonymous'
        : 'authenticated';
  const user = token !== null && meQuery.data !== undefined ? meQuery.data.user : null;

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      applyAuth: (token, user) => {
        void setToken(token);
        setTokenState(token);
        queryClient.setQueryData(['me'], { user });
      },
      logout: async () => {
        await clearToken();
        setTokenState(null);
        queryClient.clear();
      },
    }),
    [status, user, queryClient],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth debe usarse dentro de <AuthProvider>');
  return context;
}
