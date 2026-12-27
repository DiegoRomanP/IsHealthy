import { Link, Navigate, useParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import {
  NOVA_LABELS,
  VERIFICATION_LABELS,
  VERIFICATION_TONES,
  novaTone,
} from '../../lib/badges';
import { NUTRITION_ROWS } from '../../lib/nutrition';
import { classificationLabels, classificationTones } from '../../lib/score';
import { timeAgo } from '../../lib/format';
import {
  Button,
  Card,
  DetailSkeleton,
  EmptyState,
  Icon,
  ScoreGauge,
  ScoreIcon,
} from '../../components/ui';
import ClaimAlertsCard from '../analyze/ClaimAlertsCard';
import IngredientExplanationPanel from '../analyze/IngredientExplanationPanel';
import AlternativesList from './AlternativesList';
import VerificationPanel from './VerificationPanel';

export default function ProductDetailPage(): JSX.Element {
  const { id } = useParams<{ id: string }>();
  if (id === undefined) {
    return <Navigate to="/products" replace />;
  }
  return <ProductDetail productId={id} />;
}

function ProductDetail({ productId }: { productId: string }): JSX.Element {
  const productQuery = useQuery({
    queryKey: ['product', productId],
    queryFn: () => api.getProduct(productId),
    staleTime: 60_000,
    retry: false,
  });

  const explanationQuery = useQuery({
    queryKey: ['product', productId, 'explanation'],
    enabled: typeof api.getProductExplanation === 'function',
    queryFn: () => api.getProductExplanation(productId),
    staleTime: 60_000,
    retry: false,
  });

  if (productQuery.isPending) {
    return <DetailSkeleton />;
  }
  if (productQuery.isError) {
    return (
      <EmptyState
        icon="search"
        title="No encontramos ese producto"
        description={errorMessage(productQuery.error)}
        action={
          <Link to="/products" className="btn btn--secondary btn--md">
            Volver a productos
          </Link>
        }
      />
    );
  }

  const product = productQuery.data.product;
  const nutrition = product.nutrition;

  return (
    <>
      <div className="page-header">
        <Link to="/products" className="page-back">
          <Icon name="arrow-left" size={16} />
          Productos
        </Link>
        <h1 className="page-title">Producto</h1>
      </div>
      <Card className="analyze-panel analyze-result">
        <header className="analyze-result__header">
          {product.score !== null ? (
            <ScoreGauge score={product.score} />
          ) : (
            <span className="muted">Sin score todavía</span>
          )}
          <div className="analyze-result__summary">
            <div className="badge-row">
              {product.classification !== null ? (
                <span
                  className={`classification classification--${classificationTones[product.classification]}`}
                >
                  <ScoreIcon tone={classificationTones[product.classification]} size={15} />
                  {classificationLabels[product.classification]}
                </span>
              ) : null}
              {product.nova_group != null ? (
                <span className={`meta-pill meta-pill--${novaTone(product.nova_group)}`}>
                  {NOVA_LABELS[product.nova_group] ?? `NOVA ${product.nova_group}`}
                </span>
              ) : null}
              {product.verification_status !== undefined ? (
                <span
                  className={`meta-pill meta-pill--${VERIFICATION_TONES[product.verification_status]}`}
                >
                  {VERIFICATION_LABELS[product.verification_status]}
                </span>
              ) : null}
            </div>
            <h2 className="analyze-result__product">
              {product.name}
              {product.brand !== null ? <span className="muted"> · {product.brand}</span> : null}
            </h2>
            <p className="muted">
              Analizado {product.analysis_count} {product.analysis_count === 1 ? 'vez' : 'veces'} ·{' '}
              {timeAgo(product.created_at)}
            </p>
          </div>
        </header>

        <ClaimAlertsCard alerts={product.claim_alerts} />

        {explanationQuery.isLoading ? (
          <div
            className="explanation-skeleton"
            aria-busy="true"
            aria-label="Cargando explicación de ingredientes"
          >
            <div className="explanation-skeleton__bar explanation-skeleton__bar--title" />
            <div className="explanation-skeleton__bar" />
            <div className="explanation-skeleton__bar explanation-skeleton__bar--short" />
          </div>
        ) : explanationQuery.isError ? (
          <div className="explanation-error" role="alert">
            <span>No se pudo cargar la explicación de ingredientes.</span>
            <Button
              variant="secondary"
              onClick={() => void explanationQuery.refetch()}
            >
              Reintentar
            </Button>
          </div>
        ) : (
          <IngredientExplanationPanel explanation={explanationQuery.data} />
        )}

        <section className="analyze-section" aria-label="Información nutricional">
          <h3>
            Nutrición
            {nutrition !== null ? (
              <>
                {' '}
                <span className="muted">por {nutrition.serving_size ?? 'porción'}</span>
              </>
            ) : null}
          </h3>
          {nutrition !== null ? (
            <dl className="nutrition-grid">
              {NUTRITION_ROWS.filter((row) => row.key !== 'serving_size').map((row) => {
                const value = nutrition[row.key];
                return (
                  <div key={row.key} className="nutrition-grid__item">
                    <dt>{row.label}</dt>
                    <dd>{value === null ? 'no declarado' : `${value} ${row.unit}`}</dd>
                  </div>
                );
              })}
            </dl>
          ) : (
            <p className="muted">El producto no tiene información nutricional declarada.</p>
          )}
        </section>

        {product.warnings.length > 0 ? (
          <section className="analyze-section" aria-label="Avisos">
            <h3 className="heading-with-icon">
              <Icon name="alert-triangle" size={18} />
              Avisos
            </h3>
            <ul className="warning-list">
              {product.warnings.map((warning, index) => (
                <li key={`${warning.type}-${warning.code}-${index}`} className="warning-list__item">
                  {warning.message}
                </li>
              ))}
            </ul>
          </section>
        ) : null}

        <VerificationPanel
          key={product.id}
          productId={product.id}
          initialStatus={product.verification_status}
        />

        <AlternativesList productId={product.id} currentScore={product.score} />
      </Card>
    </>
  );
}
