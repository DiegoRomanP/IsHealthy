import { useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  Button,
  ConfirmDialog,
  EmptyState,
  Icon,
  PostCardSkeleton,
  Spinner,
} from '../../components/ui';
import { useAuth } from '../../hooks/useAuth';
import { useInView } from '../../hooks/useInView';
import { errorMessage } from '../../services/backend';
import type { Post } from '../../services/schemas';
import FeedFilters, { type FeedFilterValue } from './FeedFilters';
import { useDeletePost, useFeed } from './hooks';
import PostCard from './PostCard';

function readToast(state: unknown): string | null {
  if (typeof state !== 'object' || state === null) return null;
  const value = (state as Record<string, unknown>).toast;
  return typeof value === 'string' && value.trim() !== '' ? value : null;
}

export default function FeedPage(): JSX.Element {
  const location = useLocation();
  const navigate = useNavigate();
  const [filter, setFilter] = useState<FeedFilterValue>('all');
  const [pendingDelete, setPendingDelete] = useState<Post | null>(null);
  const [toast, setToast] = useState<string | null>(() => readToast(location.state));
  const postType = filter === 'all' ? undefined : filter;
  const feed = useFeed(postType);
  const { user } = useAuth();
  const deletePost = useDeletePost();

  function dismissToast(): void {
    setToast(null);
    if (readToast(location.state) !== null) {
      navigate(location.pathname, { replace: true, state: null });
    }
  }

  function handleConfirmDelete(): void {
    if (pendingDelete === null) return;
    const targetId = pendingDelete.id;
    deletePost.mutate(targetId, {
      onSuccess: () => setToast('Publicación eliminada'),
      onSettled: () => setPendingDelete(null),
    });
  }

  const posts = feed.data?.pages.flatMap((page) => page.posts) ?? [];

  const sentinelRef = useInView<HTMLDivElement>(() => {
    if (feed.hasNextPage && !feed.isFetchingNextPage) {
      void feed.fetchNextPage();
    }
  });

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Feed</h1>
        <Link to="/compose" className="btn btn--primary btn--sm">
          <Icon name="plus-square" size={16} />
          <span>Publicar</span>
        </Link>
      </div>
      {toast !== null ? (
        <div className="toast-banner" role="status">
          <span>{toast}</span>
          <button
            type="button"
            className="toast-banner__close"
            aria-label="Cerrar notificación"
            onClick={dismissToast}
          >
            <Icon name="x" size={16} />
          </button>
        </div>
      ) : null}
      <FeedFilters value={filter} onChange={setFilter} />
      {!feed.isPending && !feed.isError ? (
        <p className="feed-status-line" aria-live="polite">
          {posts.length}{' '}
          {posts.length === 1 ? 'publicación' : 'publicaciones'}
          {filter === 'all' ? '' : ' en este filtro'}
        </p>
      ) : null}
      {deletePost.isError ? (
        <p className="form-error" role="alert">
          {errorMessage(deletePost.error)}
        </p>
      ) : null}
      {feed.isPending ? (
        <div className="feed-grid" aria-busy="true" aria-label="Cargando publicaciones">
          <PostCardSkeleton />
          <PostCardSkeleton />
          <PostCardSkeleton />
        </div>
      ) : feed.isError ? (
        <EmptyState
          icon="alert-triangle"
          title="No se pudo cargar el feed"
          description={errorMessage(feed.error)}
          action={<Button onClick={() => void feed.refetch()}>Reintentar</Button>}
        />
      ) : posts.length === 0 ? (
        <EmptyState
          icon="sparkles"
          title={
            filter === 'all'
              ? 'Aún no hay publicaciones'
              : 'No hay publicaciones en esta categoría'
          }
          description="Analiza un producto y comparte alertas o alternativas con la comunidad."
          action={
            filter === 'all' ? (
              <Link to="/analyze" className="btn btn--primary btn--sm">
                Analizar un producto
              </Link>
            ) : (
              <Button variant="secondary" size="sm" onClick={() => setFilter('all')}>
                Ver todos
              </Button>
            )
          }
        />
      ) : (
        <>
          <div className="feed-grid">
            {posts.map((post) => (
              <PostCard
                key={post.id}
                post={post}
                onDelete={user?.id === post.user.id ? setPendingDelete : undefined}
                deletePending={deletePost.isPending && deletePost.variables === post.id}
              />
            ))}
          </div>
          {feed.hasNextPage ? (
            <div ref={sentinelRef} className="feed-sentinel" aria-hidden="true">
              {feed.isFetchingNextPage ? <Spinner /> : null}
            </div>
          ) : null}
        </>
      )}
      <ConfirmDialog
        open={pendingDelete !== null}
        title="Eliminar publicación"
        description="¿Eliminar esta publicación? Esta acción no se puede deshacer."
        confirmLabel="Eliminar"
        variant="danger"
        loading={deletePost.isPending}
        onConfirm={handleConfirmDelete}
        onCancel={() => setPendingDelete(null)}
      />
    </>
  );
}
