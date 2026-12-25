import { Link } from 'react-router-dom';
import { Avatar, ScoreBadge } from '../../components/ui';
import { POST_TYPE_LABELS, POST_TYPE_TONES } from '../../lib/badges';
import { timeAgo } from '../../lib/format';
import { getImageUrl } from '../../services/api';
import type { Post } from '../../services/schemas';
import { useLikeToggle } from './hooks';

interface PostCardProps {
  post: Post;
  onDelete?: (post: Post) => void;
  deletePending?: boolean;
}

export default function PostCard({
  post,
  onDelete,
  deletePending = false,
}: PostCardProps): JSX.Element {
  const imageUrl = post.image_id === null ? null : getImageUrl(post.image_id);
  const { toggleLike, pendingPostId } = useLikeToggle(post.id);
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
        <span
          className={`meta-pill meta-pill--${POST_TYPE_TONES[post.post_type]} post-card__type`}
        >
          {POST_TYPE_LABELS[post.post_type]}
        </span>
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
        <Link className="post-card__product" to={`/products/${post.product.id}`}>
          <ScoreBadge
            score={post.product.score}
            classification={post.product.classification}
            size="sm"
          />
          <span className="post-card__product-name">
            {post.product.name}
            {post.product.brand !== null ? ` · ${post.product.brand}` : ''}
          </span>
        </Link>
      ) : null}
      {post.alternative_product != null ? (
        <Link
          className="post-card__alternative"
          to={`/products/${post.alternative_product.id}`}
          aria-label={`Alternativa más saludable: ${post.alternative_product.name}`}
        >
          <span className="post-card__alternative-label">Alternativa más saludable</span>
          <div className="post-card__alternative-body">
            <ScoreBadge
              score={post.alternative_product.score}
              classification={post.alternative_product.classification}
              size="sm"
            />
            <span className="post-card__product-name">
              {post.alternative_product.name}
              {post.alternative_product.brand !== null
                ? ` · ${post.alternative_product.brand}`
                : ''}
            </span>
          </div>
        </Link>
      ) : null}
      <footer className="post-card__actions">
        <button
          type="button"
          className={`action-btn ${post.liked_by_me ? 'is-liked' : ''}`.trim()}
          aria-pressed={post.liked_by_me}
          aria-label={post.liked_by_me ? 'Quitar me gusta' : 'Me gusta'}
          disabled={pendingPostId === post.id}
          onClick={() => toggleLike(post)}
        >
          {post.liked_by_me ? '❤️' : '🤍'} {post.likes_count}
        </button>
        <Link className="action-btn" to={`/posts/${post.id}`}>
          💬 {post.comments_count}
        </Link>
        {onDelete !== undefined ? (
          <button
            type="button"
            className="action-btn action-btn--danger"
            aria-label="Eliminar publicación"
            disabled={deletePending}
            onClick={() => onDelete(post)}
          >
            🗑️
          </button>
        ) : null}
      </footer>
    </article>
  );
}
