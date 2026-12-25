import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { useAuth } from '../../hooks/useAuth';
import { Avatar, Card, PageSpinner } from '../../components/ui';

/**
 * Perfil del usuario autenticado. Refresca GET /auth/me (query ['me']) y
 * muestra usuario, email y fecha de alta. "Mis publicaciones" queda fuera
 * porque GET /feed no admite filtro por usuario en el contrato v1.
 */
export default function ProfilePage(): JSX.Element {
  const { user: sessionUser } = useAuth();
  const meQuery = useQuery({
    queryKey: ['me'],
    queryFn: () => api.getMe(),
    staleTime: 0,
    retry: false,
    enabled: sessionUser !== null,
  });

  const user = meQuery.data?.user ?? sessionUser;
  if (user === null) {
    return <PageSpinner label="Cargando perfil…" />;
  }

  const createdLabel = (() => {
    const date = new Date(user.created_at);
    return Number.isNaN(date.getTime())
      ? user.created_at
      : date.toLocaleDateString('es', { day: 'numeric', month: 'long', year: 'numeric' });
  })();

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Perfil</h1>
      </div>
      {meQuery.isError ? (
        <p className="form-error" role="alert">
          No se pudo actualizar el perfil: {errorMessage(meQuery.error)}
        </p>
      ) : null}
      <Card className="profile-card">
        <div className="profile-card__header">
          <Avatar username={user.username} size="md" />
          <div>
            <h2 className="profile-card__username">@{user.username}</h2>
            <p className="muted">Miembro desde {createdLabel}</p>
          </div>
        </div>
        <dl className="profile-fields">
          <div className="profile-fields__item">
            <dt>Email</dt>
            <dd>{user.email}</dd>
          </div>
          <div className="profile-fields__item">
            <dt>Usuario</dt>
            <dd>{user.username}</dd>
          </div>
        </dl>
        <div className="analyze-actions">
          <Link to="/" className="btn btn--secondary btn--sm">
            Volver al feed
          </Link>
          <Link to="/products" className="btn btn--ghost btn--sm">
            Buscar productos
          </Link>
        </div>
      </Card>
    </>
  );
}
