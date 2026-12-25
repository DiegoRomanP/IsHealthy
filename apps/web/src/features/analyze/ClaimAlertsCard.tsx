import type { ClaimAlert } from '../../services/schemas';
import { SEVERITY_LABELS } from '../../lib/badges';

interface ClaimAlertsCardProps {
  alerts?: ClaimAlert[];
}

export default function ClaimAlertsCard({ alerts = [] }: ClaimAlertsCardProps): JSX.Element | null {
  if (alerts.length === 0) return null;

  return (
    <section
      className="claim-alerts-card"
      role="region"
      aria-label="Alertas de etiquetado engañoso"
    >
      <div className="claim-alerts-card__header">
        <h3>Posible publicidad engañosa</h3>
        <span className="meta-pill meta-pill--bad">
          {alerts.length} {alerts.length === 1 ? 'alerta' : 'alertas'}
        </span>
      </div>
      <ul className="claim-alerts-list">
        {alerts.map((alert, index) => (
          <li
            key={`${alert.code}-${index}`}
            className={`claim-alert claim-alert--${alert.severity}`}
          >
            <div className="claim-alert__top">
              <strong className="claim-alert__claim">Promesa: “{alert.claim_detected}”</strong>
              <span className={`claim-alert__severity claim-alert__severity--${alert.severity}`}>
                Severidad {SEVERITY_LABELS[alert.severity]}
              </span>
            </div>
            <p className="claim-alert__explanation">{alert.explanation}</p>
            {alert.evidence.length > 0 ? (
              <div className="claim-alert__evidence" aria-label="Evidencia encontrada">
                {alert.evidence.map((item) => (
                  <span key={item} className="evidence-tag">
                    {item}
                  </span>
                ))}
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
