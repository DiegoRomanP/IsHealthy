import { useRef, type KeyboardEvent } from 'react';
import { Icon, type IconName } from '../../components/ui';
import type { PostType } from '../../services/schemas';

export type FeedFilterValue = PostType | 'all';

interface FilterOption {
  value: FeedFilterValue;
  label: string;
  icon: IconName;
}

const FILTER_OPTIONS: readonly FilterOption[] = [
  { value: 'all', label: 'Todos', icon: 'home' },
  { value: 'discovery', label: 'Descubrimientos', icon: 'sparkles' },
  { value: 'warning', label: 'Alertas', icon: 'alert-triangle' },
  { value: 'misleading_claim', label: 'Engañosos', icon: 'shield-alert' },
  { value: 'alternative', label: 'Alternativas', icon: 'check' },
  { value: 'review', label: 'Reseñas', icon: 'message' },
];

interface FeedFiltersProps {
  value: FeedFilterValue;
  onChange: (value: FeedFilterValue) => void;
}

export default function FeedFilters({ value, onChange }: FeedFiltersProps): JSX.Element {
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number): void {
    let nextIndex = -1;
    if (event.key === 'ArrowRight') nextIndex = (index + 1) % FILTER_OPTIONS.length;
    else if (event.key === 'ArrowLeft')
      nextIndex = (index - 1 + FILTER_OPTIONS.length) % FILTER_OPTIONS.length;
    else if (event.key === 'Home') nextIndex = 0;
    else if (event.key === 'End') nextIndex = FILTER_OPTIONS.length - 1;
    if (nextIndex === -1) return;
    event.preventDefault();
    const target = FILTER_OPTIONS[nextIndex];
    onChange(target.value);
    tabRefs.current[nextIndex]?.focus();
  }

  return (
    <div className="feed-filters" role="tablist" aria-label="Filtrar publicaciones por tipo">
      {FILTER_OPTIONS.map((option, index) => {
        const selected = option.value === value;
        return (
          <button
            key={option.value}
            ref={(element) => {
              tabRefs.current[index] = element;
            }}
            type="button"
            role="tab"
            aria-selected={selected}
            tabIndex={selected ? 0 : -1}
            className={`filter-tab ${selected ? 'is-active' : ''}`.trim()}
            onClick={() => onChange(option.value)}
            onKeyDown={(event) => handleKeyDown(event, index)}
          >
            <Icon name={option.icon} size={16} />
            <span>{option.label}</span>
          </button>
        );
      })}
    </div>
  );
}
