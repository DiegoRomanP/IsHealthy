import { Link } from 'react-router-dom';
import { Avatar, ScoreBadge } from '../../components/ui';
import { timeAgo } from '../../lib/format';
import { getImageUrl } from '../../services/api';
import type { Post } from '../../services/schemas';

interface PostCardProps {
  post: Post;
  onToggleLike: (post: Post) => void;
  /** true mientras corre el toggle de like de ESTE post. */
  likePending: boolean;
}

/** Tarjeta de post: autor, contenido, imagen opcional, producto con score, like y comentarios. */
export default function PostCard({ post, onToggleLike, likePending }: PostCardProps): JSX.Element {
  const imageUrl = post.image_id === null ? null : getImageUrl(post.image_id);
  return (
    <article className="card post-card">
      <header className="post-card__header">
        <Avatar username={post.user.username} size="sm" />
        <div className="post-card__meta">
          <span className="post-card__author">{post.user.username}</span>
          <time className="post-card__time" dateTime={post.created_at}>
            {timeAgo(post.created_at)}
          </time>
        </div>
      </header>
      {post.content !== null && post.content !== '' ? (
        <p className="post-card__content">{post.content}</p>
      ) : null}
      {imageUrl !== null ? (
        <img className="post-card__image" src={imageUrl} alt="" loading="lazy" />
      ) : post.image_id !== null ? (
        <div className="post-card__image post-card__image--placeholder" aria-hidden="true">
          📷
        </div>
      ) : null}
      {post.product !== null ? (
        <div className="post-card__product">
          <ScoreBadge score={post.product.score} classification={post.product.classification} size="sm" />
          <span className="post-card__product-name">
            {post.product.name} · {post.product.brand}
          </span>
        </div>
      ) : null}
      <footer className="post-card__actions">
        <button
          type="button"
          className={`action-btn ${post.liked_by_me ? 'is-liked' : ''}`.trim()}
          aria-pressed={post.liked_by_me}
          aria-label={post.liked_by_me ? 'Quitar me gusta' : 'Me gusta'}
          disabled={likePending}
          onClick={() => onToggleLike(post)}
        >
          {post.liked_by_me ? '❤️' : '🤍'} {post.likes_count}
        </button>
        <Link className="action-btn" to={`/posts/${post.id}`}>
          💬 {post.comments_count}
        </Link>
      </footer>
    </article>
  );
}
