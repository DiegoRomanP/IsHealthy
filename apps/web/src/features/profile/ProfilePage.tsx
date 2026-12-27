import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { useAuth } from '../../hooks/useAuth';
import { Avatar, Card, EmptyState, Icon, PageSpinner, PostCardSkeleton } from '../../components/ui';
import PostCard from '../feed/PostCard';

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
  const userId = user?.id ?? null;

  const myPostsQuery = useQuery({
    queryKey: ['profile-posts', userId],
    queryFn: () => api.getFeed({ limit: 50 }),
    staleTime: 30_000,
    enabled: userId !== null,
  });

  if (user === null) {
    return <PageSpinner label="Cargando perfil…" />;
  }

  const myPosts = (myPostsQuery.data?.posts ?? []).filter((post) => post.user.id === user.id);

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
          <div className="profile-card__identity">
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
        <div className="profile-actions">
          <Link to="/" className="btn btn--secondary btn--sm">
            <Icon name="arrow-left" size={16} />
            <span>Volver al feed</span>
          </Link>
          <Link to="/products" className="btn btn--ghost btn--sm">
            <Icon name="search" size={16} />
            <span>Buscar productos</span>
          </Link>
        </div>
      </Card>
      <section className="profile-posts" aria-labelledby="profile-posts-heading">
        <h2 id="profile-posts-heading" className="profile-posts__title">
          Mis publicaciones
        </h2>
        {myPostsQuery.isPending ? (
          <div className="feed-grid" aria-busy="true" aria-label="Cargando tus publicaciones">
            <PostCardSkeleton />
            <PostCardSkeleton />
          </div>
        ) : myPostsQuery.isError ? (
          <p className="form-error" role="alert">
            No se pudieron cargar tus publicaciones: {errorMessage(myPostsQuery.error)}
          </p>
        ) : myPosts.length === 0 ? (
          <EmptyState
            icon="sparkles"
            title="Aún no tienes publicaciones"
            description="Comparte un descubrimiento, alerta o alternativa saludable con la comunidad."
            action={
              <Link to="/compose" className="btn btn--primary btn--sm">
                Crear publicación
              </Link>
            }
          />
        ) : (
          <div className="feed-grid">
            {myPosts.map((post) => (
              <PostCard key={post.id} post={post} />
            ))}
          </div>
        )}
      </section>
    </>
  );
}
