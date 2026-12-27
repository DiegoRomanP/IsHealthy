import { Icon } from '../../components/ui';
import type {
  IngredientExplanation,
  IngredientKind,
  NutritiousVerdict,
  ProductExplanation,
} from '../../services/schemas';

interface IngredientExplanationPanelProps {
  explanation?: ProductExplanation | null;
}

const VERDICT_META: Record<NutritiousVerdict, { label: string; tone: 'ok' | 'warn' | 'bad' }> = {
  nutritivo: { label: 'Nutritivo', tone: 'ok' },
  moderado: { label: 'Moderado', tone: 'warn' },
  poco_nutritivo: { label: 'Poco nutritivo', tone: 'bad' },
};

const KIND_LABELS: Record<IngredientKind, string> = {
  alimento: 'Alimento',
  nutriente: 'Nutriente',
  ingrediente_culinario: 'Culinario',
  aditivo: 'Aditivo',
  colorante: 'Colorante',
  conservante: 'Conservante',
  edulcorante: 'Edulcorante',
  emulsionante: 'Emulsionante',
  riesgoso: 'Riesgoso',
};

const SOURCE_LABELS: Record<string, string> = {
  curated_oms_fao: 'OMS / FAO',
  curated_efsa_codex: 'EFSA / Codex',
  local_kb: 'Base nutricional',
};

function formatSource(source: string): string {
  const mapped = SOURCE_LABELS[source];
  if (mapped) return mapped;
  return source
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

function ingredientTone(item: IngredientExplanation): 'ok' | 'warn' | 'bad' {
  if (item.is_nutritious === true) return 'ok';
  if (
    item.kind === 'riesgoso' ||
    item.kind === 'colorante' ||
    item.kind === 'conservante' ||
    item.kind === 'edulcorante'
  ) {
    return 'bad';
  }
  return 'warn';
}

export function IngredientExplanationPanel({
  explanation,
}: IngredientExplanationPanelProps): JSX.Element | null {
  if (!explanation) return null;

  const verdict = VERDICT_META[explanation.is_nutritious_verdict];

  return (
    <section
      className="explanation-panel card"
      role="region"
      aria-label="Explicación de ingredientes"
    >
      <div className="explanation-panel__header">
        <div>
          <h3>¿Por qué es así este producto?</h3>
          <p className="explanation-panel__product muted">{explanation.product_name}</p>
        </div>
        <span className={`meta-pill meta-pill--${verdict.tone}`}>{verdict.label}</span>
      </div>

      <p className="explanation-panel__summary">{explanation.summary}</p>

      {explanation.allergen_alerts.length > 0 ? (
        <div
          className="allergy-precautions-banner"
          role="region"
          aria-label="Cuidados por alergias"
        >
          <div className="allergy-precautions-banner__header">
            <div className="allergy-precautions-banner__title">
              <Icon name="shield-alert" size={18} />
              <h4>Cuidados por alergias</h4>
            </div>
            <span className="meta-pill meta-pill--bad">
              {explanation.allergen_alerts.length}{' '}
              {explanation.allergen_alerts.length === 1 ? 'alérgeno' : 'alérgenos'}
            </span>
          </div>
          <ul className="allergy-precautions-list">
            {explanation.allergen_alerts.map((alert) => (
              <li key={alert.allergen} className="allergy-precautions-item">
                <div className="allergy-precautions-item__top">
                  <strong>{alert.label}</strong>
                  <span className="muted">Detectado en: {alert.triggered_by.join(', ')}</span>
                </div>
                {alert.precautions.length > 0 ? (
                  <ul className="allergy-precautions-item__guidance">
                    {alert.precautions.map((tip) => (
                      <li key={tip}>{tip}</li>
                    ))}
                  </ul>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {explanation.positive_factors.length > 0 || explanation.negative_factors.length > 0 ? (
        <div className="explanation-factors">
          {explanation.positive_factors.length > 0 ? (
            <div className="explanation-factors__group explanation-factors__group--ok">
              <h4>Factores positivos</h4>
              <ul>
                {explanation.positive_factors.map((factor) => (
                  <li key={factor}>{factor}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {explanation.negative_factors.length > 0 ? (
            <div className="explanation-factors__group explanation-factors__group--bad">
              <h4>Factores a vigilar</h4>
              <ul>
                {explanation.negative_factors.map((factor) => (
                  <li key={factor}>{factor}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}

      {explanation.ingredient_explanations.length > 0 ? (
        <div className="explanation-ingredients">
          <h4>Detalle por ingrediente</h4>
          <div className="explanation-ingredients__list">
            {explanation.ingredient_explanations.map((item, index) => {
              const tone = ingredientTone(item);
              return (
                <details
                  key={`${item.raw_name}-${index}`}
                  className={`explanation-ingredient explanation-ingredient--${tone}`}
                >
                  <summary className="explanation-ingredient__summary">
                    <span className="explanation-ingredient__name">{item.raw_name}</span>
                    <span className="explanation-ingredient__badges">
                      <span className={`meta-pill meta-pill--${tone}`}>
                        {KIND_LABELS[item.kind]}
                      </span>
                      <span className="explanation-ingredient__source">
                        {formatSource(item.source)}
                      </span>
                      <Icon name="chevron-down" size={16} className="explanation-ingredient__chevron" />
                    </span>
                  </summary>
                  <div className="explanation-ingredient__body">
                    {item.canonical_name &&
                    item.canonical_name.toLowerCase() !== item.raw_name.toLowerCase() ? (
                      <p className="muted">Referencia: {item.canonical_name}</p>
                    ) : null}
                    <p>
                      <strong>Aporte nutricional:</strong> {item.nutritional_value}
                    </p>
                    <p>
                      <strong>Explicación:</strong> {item.why_explanation}
                    </p>
                    <p>
                      <strong>Efectos en la salud:</strong> {item.health_effects}
                    </p>
                    {item.allergy_precautions.length > 0 ? (
                      <div className="explanation-ingredient__precautions">
                        <strong>Precauciones de alergia:</strong>
                        <ul>
                          {item.allergy_precautions.map((tip) => (
                            <li key={tip}>{tip}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </div>
                </details>
              );
            })}
          </div>
        </div>
      ) : null}
    </section>
  );
}

export default IngredientExplanationPanel;
