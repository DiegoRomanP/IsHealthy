import type { ReactNode } from 'react';

interface EmptyStateProps {
  emoji?: string;
  title: string;
  description?: string;
  /** Acción opcional (p. ej. botón de reintento). */
  action?: ReactNode;
}

/** Estado vacío / sin resultados, con emoji, texto y acción opcional. */
export function EmptyState({
  emoji = '🥗',
  title,
  description,
  action,
}: EmptyStateProps): JSX.Element {
  return (
    <div className="empty-state">
      <span className="empty-state__emoji" aria-hidden="true">
        {emoji}
      </span>
      <h3 className="empty-state__title">{title}</h3>
      {description !== undefined ? <p className="empty-state__description">{description}</p> : null}
      {action !== undefined ? <div className="empty-state__action">{action}</div> : null}
    </div>
  );
}
