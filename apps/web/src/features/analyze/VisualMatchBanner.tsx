import { useEffect, useState } from 'react';
import {
  DEFAULT_RECOGNITION_DISCLAIMER,
  type RecognitionSource,
  type VisualCandidate,
} from '../../services/schemas';
import { RECOGNITION_SOURCE_LABELS } from '../../lib/badges';
import { Button, ScoreBadge } from '../../components/ui';

interface VisualMatchBannerProps {
  productId: string;
  disclaimer?: string | null;
  confidence?: number | null;
  recognitionSource?: RecognitionSource;
  requiresConfirmation?: boolean;
  candidates?: VisualCandidate[];
  loading?: boolean;
  confirmed?: boolean;
  onConfirm?: (productId: string) => void;
  onForceOcr?: () => void;
}

export default function VisualMatchBanner({
  productId,
  disclaimer,
  confidence,
  recognitionSource,
  requiresConfirmation = false,
  candidates = [],
  loading = false,
  confirmed = false,
  onConfirm,
  onForceOcr,
}: VisualMatchBannerProps): JSX.Element | null {
  const [selectedId, setSelectedId] = useState(productId);

  useEffect(() => {
    setSelectedId(productId);
  }, [productId]);

  const shouldRender = requiresConfirmation || Boolean(disclaimer);
  if (!shouldRender) return null;

  const message =
    disclaimer && disclaimer.trim() !== '' ? disclaimer : DEFAULT_RECOGNITION_DISCLAIMER;
  const confidencePercent =
    confidence !== null && confidence !== undefined ? Math.round(confidence * 100) : null;

  return (
    <section className="visual-match-banner" role="alert" aria-label="Aviso de reconocimiento visual">
      <div className="visual-match-banner__header">
        <strong className="visual-match-banner__title">Verificación de producto</strong>
        <div className="visual-match-banner__meta">
          {recognitionSource !== undefined ? (
            <span className="meta-pill meta-pill--info">
              {RECOGNITION_SOURCE_LABELS[recognitionSource]}
            </span>
          ) : null}
          {confidencePercent !== null ? (
            <span className="meta-pill meta-pill--warn">Confianza {confidencePercent}%</span>
          ) : null}
          {confirmed ? <span className="meta-pill meta-pill--ok">Confirmado</span> : null}
        </div>
      </div>

      <p className="visual-match-banner__text">{message}</p>

      {candidates.length > 1 && !confirmed ? (
        <fieldset className="visual-candidates">
          <legend className="visual-candidates__legend">
            Coincidencias cercanas encontradas ({candidates.length})
          </legend>
          <div className="visual-candidates__list">
            {candidates.map((candidate) => {
              const isSelected = candidate.product_id === selectedId;
              const similarityPct = Math.round(candidate.similarity * 100);
              return (
                <button
                  key={candidate.product_id}
                  type="button"
                  className={`visual-candidate ${isSelected ? 'is-selected' : ''}`.trim()}
                  aria-pressed={isSelected}
                  disabled={loading}
                  onClick={() => setSelectedId(candidate.product_id)}
                >
                  <div className="visual-candidate__info">
                    <span className="visual-candidate__name">{candidate.name}</span>
                    {candidate.brand !== null ? (
                      <span className="muted">{candidate.brand}</span>
                    ) : null}
                  </div>
                  <div className="visual-candidate__stats">
                    <span className="meta-pill meta-pill--none">{similarityPct}% similar</span>
                    <ScoreBadge
                      score={candidate.score}
                      classification={candidate.classification}
                      size="sm"
                    />
                  </div>
                </button>
              );
            })}
          </div>
        </fieldset>
      ) : null}

      {onConfirm !== undefined || onForceOcr !== undefined ? (
        <div className="visual-match-banner__actions">
          {onConfirm !== undefined && !confirmed ? (
            <Button
              type="button"
              variant="primary"
              size="sm"
              loading={loading}
              onClick={() => onConfirm(selectedId)}
            >
              Sí, es este producto
            </Button>
          ) : null}
          {onForceOcr !== undefined ? (
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={loading}
              onClick={onForceOcr}
            >
              No es este / Escanear ingredientes
            </Button>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
