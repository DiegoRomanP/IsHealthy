import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { ScoreBadge, Spinner } from '../../components/ui';

interface AlternativesListProps {
  productId: string;
  currentScore: number | null;
}

export default function AlternativesList({
  productId,
  currentScore,
}: AlternativesListProps): JSX.Element {
  const alternativesQuery = useQuery({
    queryKey: ['product', productId, 'alternatives'],
    queryFn: () => api.getProductAlternatives(productId, 5),
    staleTime: 60_000,
  });

  return (
    <section className="analyze-section" aria-label="Alternativas más saludables">
      <h3>Alternativas más saludables</h3>
      {alternativesQuery.isPending ? (
        <div className="analyze-loading" role="status">
          <Spinner size="sm" />
          <span>Buscando alternativas…</span>
        </div>
      ) : alternativesQuery.isError ? (
        <p className="form-error" role="alert">
          {errorMessage(alternativesQuery.error)}
        </p>
      ) : alternativesQuery.data.alternatives.length === 0 ? (
        <p className="muted">
          No hay alternativas registradas con mejor score en esta categoría.
        </p>
      ) : (
        <ul className="alternatives-list">
          {alternativesQuery.data.alternatives.map((alt) => {
            const delta =
              currentScore !== null && alt.score !== null ? alt.score - currentScore : null;
            return (
              <li key={alt.id}>
                <Link className="alternative-row" to={`/products/${alt.id}`}>
                  <ScoreBadge score={alt.score} classification={alt.classification} size="sm" />
                  <div className="alternative-row__info">
                    <span className="alternative-row__name">{alt.name}</span>
                    {alt.brand !== null ? <span className="muted">{alt.brand}</span> : null}
                  </div>
                  {delta !== null && delta > 0 ? (
                    <span className="meta-pill meta-pill--ok">+{delta} pts</span>
                  ) : null}
                </Link>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
