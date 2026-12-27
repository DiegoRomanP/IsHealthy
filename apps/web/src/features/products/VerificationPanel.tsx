import { useEffect, useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import type {
  VerificationStatus,
  VerificationSummary,
  VerificationVerdict,
} from '../../services/schemas';
import { VERDICT_LABELS, VERIFICATION_LABELS, VERIFICATION_TONES } from '../../lib/badges';

const VERDICT_OPTIONS: readonly VerificationVerdict[] = [
  'confirm',
  'dispute_ocr',
  'dispute_formula_changed',
  'wrong_product',
];

interface VerificationPanelProps {
  productId: string;
  initialStatus?: VerificationStatus;
}

export default function VerificationPanel({
  productId,
  initialStatus = 'unverified',
}: VerificationPanelProps): JSX.Element {
  const queryClient = useQueryClient();
  const [summary, setSummary] = useState<VerificationSummary>({
    status: initialStatus,
    confirms_count: 0,
    disputes_count: 0,
    user_verdict: null,
  });

  const [hasVoted, setHasVoted] = useState(false);

  useEffect(() => {
    setHasVoted(false);
    setSummary((prev) => ({ ...prev, status: initialStatus }));
  }, [initialStatus, productId]);

  const verify = useMutation({
    mutationFn: (verdict: VerificationVerdict) => api.verifyProduct(productId, { verdict }),
    onSuccess: (data) => {
      setHasVoted(true);
      setSummary(data);
      void queryClient.invalidateQueries({ queryKey: ['product', productId] });
    },
  });

  return (
    <section className="analyze-section verification-panel" aria-label="Verificación comunitaria">
      <div className="verification-panel__header">
        <h3>Verificación comunitaria</h3>
        <span className={`meta-pill meta-pill--${VERIFICATION_TONES[summary.status]}`}>
          {VERIFICATION_LABELS[summary.status]}
        </span>
      </div>
      {hasVoted ? (
        <p className="muted verification-panel__counts">
          {summary.confirms_count}{' '}
          {summary.confirms_count === 1 ? 'confirmación' : 'confirmaciones'} ·{' '}
          {summary.disputes_count} {summary.disputes_count === 1 ? 'reporte' : 'reportes'}
        </p>
      ) : null}
      <div className="verification-actions" role="group" aria-label="Emitir voto de verificación">
        {VERDICT_OPTIONS.map((verdict) => {
          const active = summary.user_verdict === verdict;
          const isPositive = verdict === 'confirm';
          return (
            <button
              key={verdict}
              type="button"
              className={`verify-btn ${isPositive ? 'verify-btn--ok' : 'verify-btn--dispute'} ${
                active ? 'is-selected' : ''
              }`.trim()}
              aria-pressed={active}
              disabled={verify.isPending}
              onClick={() => verify.mutate(verdict)}
            >
              {VERDICT_LABELS[verdict]}
            </button>
          );
        })}
      </div>
      {verify.isError ? (
        <p className="form-error" role="alert">
          {errorMessage(verify.error)}
        </p>
      ) : null}
    </section>
  );
}
