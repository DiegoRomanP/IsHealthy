import type { ReactNode } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/useAuth';
import { Button, EmptyState, PageSpinner } from '../../components/ui';

/**
 * Guards de ruta:
 * - RequireAuth: sin sesión → /login (guardando la ruta actual en state.from).
 * - RequireAnon: con sesión → / (evita ver login/register autenticado).
 */

export function RequireAuth({ children }: { children: ReactNode }): JSX.Element {
  const { status, error, retry, logout } = useAuth();
  const location = useLocation();
  const navigate = useNavigate();
  if (status === 'loading') {
    return <PageSpinner label="Cargando sesión…" />;
  }
  if (status === 'error') {
    return (
      <EmptyState
        icon="alert-triangle"
        title="No se pudo cargar tu sesión"
        description={error ?? 'Revisa tu conexión e inténtalo de nuevo.'}
        action={
          <div className="empty-state__actions">
            <Button onClick={retry}>Reintentar</Button>
            <Button
              variant="ghost"
              onClick={() => {
                logout();
                navigate('/login', { replace: true });
              }}
            >
              Cerrar sesión
            </Button>
          </div>
        }
      />
    );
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
