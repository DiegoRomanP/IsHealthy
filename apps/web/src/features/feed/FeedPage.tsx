import { Link } from 'react-router-dom';
import { Button, EmptyState, PageSpinner, Spinner } from '../../components/ui';
import { useAuth } from '../../hooks/useAuth';
import { useInView } from '../../hooks/useInView';
import { errorMessage } from '../../services/backend';
import type { Post } from '../../services/schemas';
import { useDeletePost, useFeed } from './hooks';
import PostCard from './PostCard';

/** Feed con scroll infinito (IntersectionObserver sobre el sentinel). */
export default function FeedPage(): JSX.Element {
  const feed = useFeed();
  const { user } = useAuth();
  const deletePost = useDeletePost();

  function handleDelete(post: Post): void {
    if (!window.confirm('¿Eliminar esta publicación? Esta acción no se puede deshacer.')) return;
    deletePost.mutate(post.id);
  }

  const posts = feed.data?.pages.flatMap((page) => page.posts) ?? [];

  const sentinelRef = useInView<HTMLDivElement>(() => {
    if (feed.hasNextPage && !feed.isFetchingNextPage) {
      void feed.fetchNextPage();
    }
  });

  if (feed.isPending) {
    return <PageSpinner label="Cargando feed…" />;
  }

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Feed</h1>
        <Link to="/compose" className="btn btn--primary btn--sm">
          ＋ Publicar
        </Link>
      </div>
      {deletePost.isError ? (
        <p className="form-error" role="alert">
          {errorMessage(deletePost.error)}
        </p>
      ) : null}
      {feed.isError ? (
        <EmptyState
          emoji="⚠️"
          title="No se pudo cargar el feed"
          description={errorMessage(feed.error)}
          action={<Button onClick={() => void feed.refetch()}>Reintentar</Button>}
        />
      ) : posts.length === 0 ? (
        <EmptyState
          emoji="🥗"
          title="Aún no hay publicaciones"
          description="Analiza un producto y comparte el resultado con la comunidad."
          action={
            <Link to="/analyze" className="btn btn--primary btn--sm">
              Analizar un producto
            </Link>
          }
        />
      ) : (
        <>
          <div className="feed-grid">
            {posts.map((post) => (
              <PostCard
                key={post.id}
                post={post}
                onDelete={user?.id === post.user.id ? handleDelete : undefined}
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
    </>
  );
}
