interface SpinnerProps {
  size?: 'sm' | 'md' | 'lg';
}

/** Indicador de carga animado (CSS). */
export function Spinner({ size = 'md' }: SpinnerProps): JSX.Element {
  return <span className={`spinner spinner--${size}`} role="status" aria-label="Cargando" />;
}

/** Spinner de página completa (fallback de Suspense / queries de ruta). */
export function PageSpinner({ label = 'Cargando…' }: { label?: string }): JSX.Element {
  return (
    <div className="page-loader" role="status">
      <Spinner size="lg" />
      <span>{label}</span>
    </div>
  );
}
