import type { ReactNode } from 'react';
import { Icon, type IconName } from './Icon';

interface EmptyStateProps {
  icon?: IconName;
  emoji?: string;
  title: string;
  description?: string;
  action?: ReactNode;
}

export function EmptyState({
  icon = 'sparkles',
  emoji,
  title,
  description,
  action,
}: EmptyStateProps): JSX.Element {
  return (
    <div className="empty-state">
      <span className="empty-state__icon" aria-hidden="true">
        {emoji !== undefined && icon === undefined ? emoji : <Icon name={icon} size={28} />}
      </span>
      <h3 className="empty-state__title">{title}</h3>
      {description !== undefined ? <p className="empty-state__description">{description}</p> : null}
      {action !== undefined ? <div className="empty-state__action">{action}</div> : null}
    </div>
  );
}
