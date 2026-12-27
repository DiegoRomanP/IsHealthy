export function PostCardSkeleton(): JSX.Element {
  return (
    <div className="skeleton-card" role="status" aria-busy="true" aria-label="Cargando publicación">
      <div className="skeleton-row">
        <div className="skeleton skeleton--circle" />
        <div className="skeleton-stack">
          <div className="skeleton skeleton--line skeleton--w40" />
          <div className="skeleton skeleton--line skeleton--w25" />
        </div>
      </div>
      <div className="skeleton skeleton--line skeleton--w90" />
      <div className="skeleton skeleton--line skeleton--w70" />
      <div className="skeleton skeleton--block" />
      <div className="skeleton-row skeleton-row--actions">
        <div className="skeleton skeleton--pill" />
        <div className="skeleton skeleton--pill" />
      </div>
    </div>
  );
}

export function ProductRowSkeleton(): JSX.Element {
  return (
    <div className="skeleton-row-card" role="status" aria-busy="true" aria-label="Cargando producto">
      <div className="skeleton-stack">
        <div className="skeleton skeleton--line skeleton--w60" />
        <div className="skeleton skeleton--line skeleton--w35" />
      </div>
      <div className="skeleton skeleton--pill" />
    </div>
  );
}

export function DetailSkeleton(): JSX.Element {
  return (
    <div className="skeleton-detail" role="status" aria-busy="true" aria-label="Cargando detalle">
      <div className="skeleton skeleton--line skeleton--w25" />
      <div className="skeleton-card">
        <div className="skeleton-row">
          <div className="skeleton skeleton--gauge" />
          <div className="skeleton-stack">
            <div className="skeleton skeleton--line skeleton--w70" />
            <div className="skeleton skeleton--line skeleton--w40" />
            <div className="skeleton skeleton--line skeleton--w55" />
          </div>
        </div>
        <div className="skeleton skeleton--line skeleton--w90" />
        <div className="skeleton skeleton--line skeleton--w75" />
      </div>
    </div>
  );
}

export function CommentListSkeleton(): JSX.Element {
  return (
    <div className="skeleton-detail" role="status" aria-busy="true" aria-label="Cargando comentarios">
      <div className="skeleton-row-card">
        <div className="skeleton-stack">
          <div className="skeleton skeleton--line skeleton--w35" />
          <div className="skeleton skeleton--line skeleton--w75" />
        </div>
      </div>
      <div className="skeleton-row-card">
        <div className="skeleton-stack">
          <div className="skeleton skeleton--line skeleton--w25" />
          <div className="skeleton skeleton--line skeleton--w60" />
        </div>
      </div>
    </div>
  );
}
