import { useState, type FormEvent } from 'react';
import { Link, Navigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { useAuth } from '../../hooks/useAuth';
import { useInView } from '../../hooks/useInView';
import { timeAgo } from '../../lib/format';
import { Avatar, Button, EmptyState, PageSpinner, Spinner, Textarea } from '../../components/ui';
import PostCard from '../feed/PostCard';
import { useLikeToggle } from '../feed/hooks';
import { useComments, useCreateComment } from './hooks';

export default function PostDetailPage(): JSX.Element {
  const { id } = useParams<{ id: string }>();
  if (id === undefined) {
    return <Navigate to="/" replace />;
  }
  return <PostDetail postId={id} />;
}

function PostDetail({ postId }: { postId: string }): JSX.Element {
  const { user } = useAuth();
  const postQuery = useQuery({
    queryKey: ['post', postId],
    queryFn: () => api.getPost(postId),
    staleTime: 60_000,
    retry: false,
  });
  const commentsQuery = useComments(postId);
  const createComment = useCreateComment(postId);
  const { toggleLike, pendingPostId } = useLikeToggle();
  const [text, setText] = useState('');

  const sentinelRef = useInView<HTMLDivElement>(() => {
    if (commentsQuery.hasNextPage && !commentsQuery.isFetchingNextPage) {
      void commentsQuery.fetchNextPage();
    }
  });

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const content = text.trim();
    if (content === '') return;
    setText('');
    createComment.mutate(content);
  }

  if (postQuery.isPending) {
    return <PageSpinner label="Cargando publicación…" />;
  }
  if (postQuery.isError) {
    return (
      <EmptyState
        emoji="🔍"
        title="No encontramos esa publicación"
        description={errorMessage(postQuery.error)}
        action={
          <Link to="/" className="btn btn--secondary btn--sm">
            Volver al feed
          </Link>
        }
      />
    );
  }

  const post = postQuery.data.post;
  const comments = commentsQuery.data?.pages.flatMap((page) => page.comments) ?? [];

  return (
    <>
      <div className="page-header">
        <Link to="/" className="page-back">
          ← Volver
        </Link>
        <h1 className="page-title">Publicación</h1>
      </div>
      <PostCard post={post} onToggleLike={toggleLike} likePending={pendingPostId === post.id} />
      <section className="comments" aria-label="Comentarios">
        <h2 className="comments__title">Comentarios</h2>
        <form className="composer" onSubmit={handleSubmit}>
          <Textarea
            label="Nuevo comentario"
            rows={2}
            maxLength={1000}
            placeholder={user !== null ? `Comenta como @${user.username}…` : 'Escribe un comentario…'}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <Button type="submit" loading={createComment.isPending} disabled={text.trim() === ''}>
            Comentar
          </Button>
        </form>
        {createComment.isError ? (
          <p className="form-error" role="alert">
            {errorMessage(createComment.error)}
          </p>
        ) : null}
        {commentsQuery.isPending ? (
          <PageSpinner label="Cargando comentarios…" />
        ) : comments.length === 0 ? (
          <EmptyState emoji="💬" title="Sin comentarios" description="¡Sé el primero en comentar!" />
        ) : (
          <ul className="comments__list">
            {comments.map((comment) => (
              <li key={comment.id} className="comment">
                <Avatar username={comment.user.username} size="sm" />
                <div className="comment__body">
                  <div className="comment__meta">
                    <span className="comment__author">{comment.user.username}</span>
                    <time dateTime={comment.created_at}>{timeAgo(comment.created_at)}</time>
                  </div>
                  <p className="comment__content">{comment.content}</p>
                </div>
              </li>
            ))}
          </ul>
        )}
        {commentsQuery.hasNextPage ? (
          <div ref={sentinelRef} className="feed-sentinel" aria-hidden="true">
            {commentsQuery.isFetchingNextPage ? <Spinner /> : null}
          </div>
        ) : null}
      </section>
    </>
  );
}
