import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { PageSpinner } from '../../components/ui';

/**
 * Guards de ruta:
 * - RequireAuth: sin sesión → /login (guardando la ruta actual en state.from).
 * - RequireAnon: con sesión → / (evita ver login/register autenticado).
 */

export function RequireAuth({ children }: { children: ReactNode }): JSX.Element {
  const { status } = useAuth();
  const location = useLocation();
  if (status === 'loading') {
    return <PageSpinner label="Cargando sesión…" />;
  }
  if (status !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <>{children}</>;
}

export function RequireAnon({ children }: { children: ReactNode }): JSX.Element {
  const { status } = useAuth();
  if (status === 'authenticated') {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}
