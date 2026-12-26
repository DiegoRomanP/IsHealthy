import { useEffect, useState, type ChangeEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { compressToWebP } from '../../lib/image';
import { NUTRITION_ROWS } from '../../lib/nutrition';
import { classificationLabels, classificationTones, harmTone } from '../../lib/score';
import {
  NOVA_LABELS,
  RECOGNITION_SOURCE_LABELS,
  VERIFICATION_LABELS,
  VERIFICATION_TONES,
  novaTone,
} from '../../lib/badges';
import { Button, Card, ScoreGauge, ScoreIcon, Spinner } from '../../components/ui';
import type { AnalysisResponse, PostType, ProductRef } from '../../services/schemas';
import BarcodeScanner from './BarcodeScanner';
import CameraCapture from './CameraCapture';
import ClaimAlertsCard from './ClaimAlertsCard';
import VisualMatchBanner from './VisualMatchBanner';

function suggestedPostType(result: AnalysisResponse['analysis']): PostType {
  if ((result.claim_alerts?.length ?? 0) > 0) return 'misleading_claim';
  if (result.score < 40) return 'warning';
  return 'discovery';
}

export default function AnalyzePage(): JSX.Element {
  const navigate = useNavigate();
  const [image, setImage] = useState<Blob | null>(null);
  const [barcode, setBarcode] = useState('');
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);
  const [activeResponse, setActiveResponse] = useState<AnalysisResponse | null>(null);
  const [confirmed, setConfirmed] = useState(false);

  const analysis = useMutation({
    mutationFn: ({ blob, code, forceOcr }: { blob: Blob; code?: string; forceOcr?: boolean }) =>
      api.analyzeImage(blob, {
        barcode: code && code.trim() !== '' ? code.trim() : undefined,
        forceOcr,
      }),
    onSuccess: (data) => {
      setActiveResponse(data);
      setConfirmed(
        data.analysis.requires_confirmation === false &&
          (data.status === 'completed' || data.status == null),
      );
    },
  });

  const confirmMatch = useMutation({
    mutationFn: ({
      jobId,
      action,
      productId,
    }: {
      jobId: string;
      action: 'confirm' | 'force_ocr';
      productId?: string;
    }) =>
      action === 'confirm' && productId !== undefined
        ? api.confirmVisualMatch(jobId, { action: 'confirm', product_id: productId })
        : api.confirmVisualMatch(jobId, { action: 'force_ocr' }),
    onSuccess: (data, variables) => {
      if (data.analysis) {
        setActiveResponse(data.analysis);
      }
      setConfirmed(variables.action === 'confirm');
    },
  });

  useEffect(() => {
    if (image === null) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(image);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [image]);

  async function handleImageSource(source: Blob): Promise<void> {
    analysis.reset();
    confirmMatch.reset();
    setActiveResponse(null);
    setConfirmed(false);
    try {
      const compressed = await compressToWebP(source);
      setImage(compressed);
    } catch {
      setImage(source);
    }
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>): void {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file !== undefined) {
      void handleImageSource(file);
    }
  }

  function handleReset(): void {
    analysis.reset();
    confirmMatch.reset();
    setActiveResponse(null);
    setConfirmed(false);
    setImage(null);
    setBarcode('');
  }

  function handleConfirmCandidate(productId: string): void {
    const jobId = activeResponse?.job_id;
    if (jobId != null && jobId !== '') {
      confirmMatch.mutate({ jobId, action: 'confirm', productId });
      return;
    }
    setConfirmed(true);
  }

  function handleForceOcr(): void {
    const jobId = activeResponse?.job_id;
    if (jobId != null && jobId !== '') {
      confirmMatch.mutate({ jobId, action: 'force_ocr' });
      return;
    }
    if (image !== null) {
      analysis.mutate({ blob: image, code: barcode, forceOcr: true });
    }
  }

  function handlePublish(): void {
    const result = activeResponse?.analysis;
    if (result === undefined) return;
    const product: ProductRef = {
      id: result.product.id,
      name: result.product.name,
      brand: result.product.brand,
      score: result.score,
      classification: result.classification,
    };
    navigate('/compose', { state: { product, post_type: suggestedPostType(result) } });
  }

  const result = activeResponse?.analysis;
  const isBusy = analysis.isPending || confirmMatch.isPending;

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Analizar producto</h1>
        <p className="page-subtitle">
          Sube la foto de una etiqueta o escanea el código de barras para revisar sus ingredientes.
        </p>
      </div>

      {result === undefined ? (
        <Card className="analyze-panel">
          <div className="analyze-actions">
            <label className="btn btn--secondary">
              📁 Subir foto
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                className="visually-hidden"
                onChange={handleFile}
              />
            </label>
            <Button variant="secondary" onClick={() => setCameraOpen(true)}>
              📷 Usar cámara
            </Button>
          </div>
          <BarcodeScanner value={barcode} onChange={setBarcode} disabled={analysis.isPending} />
          {previewUrl !== null ? (
            <div className="analyze-preview">
              <img src={previewUrl} alt="Foto seleccionada para analizar" />
            </div>
          ) : null}
          {previewUrl === null ? (
            <p className="muted">
              JPG, PNG o WebP. En móvil, &quot;Subir foto&quot; abre la cámara; en desktop usa
              &quot;Usar cámara&quot;.
            </p>
          ) : null}
          {analysis.isPending ? (
            <div className="analyze-loading">
              <Spinner size="lg" />
              <span>Analizando etiqueta…</span>
            </div>
          ) : null}
          {analysis.isError ? (
            <p className="form-error" role="alert">
              {errorMessage(analysis.error)}
            </p>
          ) : null}
          {previewUrl !== null && !analysis.isPending ? (
            <div className="analyze-actions">
              <Button
                variant="primary"
                onClick={() => image !== null && analysis.mutate({ blob: image, code: barcode })}
              >
                Analizar
              </Button>
              <Button variant="ghost" onClick={handleReset}>
                Quitar foto
              </Button>
            </div>
          ) : null}
        </Card>
      ) : (
        <Card className="analyze-panel analyze-result">
          <VisualMatchBanner
            productId={result.product.id}
            disclaimer={result.disclaimer}
            confidence={result.confidence}
            recognitionSource={result.recognition_source}
            requiresConfirmation={result.requires_confirmation}
            candidates={activeResponse?.candidates ?? []}
            loading={isBusy}
            confirmed={confirmed}
            onConfirm={handleConfirmCandidate}
            onForceOcr={handleForceOcr}
          />

          {confirmMatch.isError ? (
            <p className="form-error" role="alert">
              {errorMessage(confirmMatch.error)}
            </p>
          ) : null}

          <header className="analyze-result__header">
            <ScoreGauge score={result.score} />
            <div className="analyze-result__summary">
              <div className="badge-row">
                <span
                  className={`classification classification--${classificationTones[result.classification]}`}
                >
                  <ScoreIcon tone={classificationTones[result.classification]} size={15} />
                  {classificationLabels[result.classification]}
                </span>
                {result.nova_group != null ? (
                  <span className={`meta-pill meta-pill--${novaTone(result.nova_group)}`}>
                    {NOVA_LABELS[result.nova_group] ?? `NOVA ${result.nova_group}`}
                  </span>
                ) : null}
                {result.verification_status !== undefined ? (
                  <span
                    className={`meta-pill meta-pill--${VERIFICATION_TONES[result.verification_status]}`}
                  >
                    {VERIFICATION_LABELS[result.verification_status]}
                  </span>
                ) : null}
              </div>
              <h2 className="analyze-result__product">
                {result.product.name}
                {result.product.brand !== null ? (
                  <span className="muted"> · {result.product.brand}</span>
                ) : null}
              </h2>
              <div className="badge-row">
                {activeResponse?.cached ? <span className="cached-pill">⚡ resultado en caché</span> : null}
                {result.recognition_source !== undefined ? (
                  <span className="cached-pill">
                    {RECOGNITION_SOURCE_LABELS[result.recognition_source]}
                  </span>
                ) : null}
                {result.barcode != null ? <span className="cached-pill">EAN {result.barcode}</span> : null}
              </div>
              <div className="analyze-actions">
                <Button variant="primary" onClick={handlePublish}>
                  📢 Publicar alerta al feed
                </Button>
                <Button variant="secondary" onClick={handleReset}>
                  Analizar otra foto
                </Button>
              </div>
            </div>
          </header>

          <ClaimAlertsCard alerts={result.claim_alerts} />

          <section className="analyze-section" aria-label="Ingredientes a vigilar">
            <h3>Ingredientes a vigilar</h3>
            {result.ingredients.length === 0 ? (
              <p className="muted">La etiqueta no declara ingredientes.</p>
            ) : (
              <>
                {result.ingredients.every((ingredient) => !ingredient.matched) ? (
                  <p className="muted">
                    Ningún ingrediente coincide con la lista de vigilancia. Buena señal.
                  </p>
                ) : null}
                <ul className="ingredient-list">
                  {result.ingredients.map((ingredient, index) => (
                    <li key={`${ingredient.name}-${index}`} className="ingredient">
                      <span className="ingredient__name">{ingredient.name}</span>
                      {ingredient.matched ? (
                        <span
                          className={`ingredient__badge ingredient__badge--${
                            ingredient.harm_score !== null ? harmTone(ingredient.harm_score) : 'warn'
                          }`}
                        >
                          {ingredient.category ?? 'a vigilar'}
                        </span>
                      ) : (
                        <span className="ingredient__badge ingredient__badge--none">no vigilado</span>
                      )}
                      {ingredient.matched && ingredient.description !== null ? (
                        <p className="ingredient__description">{ingredient.description}</p>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </>
            )}
          </section>

          <section className="analyze-section" aria-label="Información nutricional">
            <h3>
              Nutrición <span className="muted">por {result.nutrition.serving_size ?? 'porción'}</span>
            </h3>
            <dl className="nutrition-grid">
              {NUTRITION_ROWS.filter((row) => row.key !== 'serving_size').map((row) => (
                <div key={row.key} className="nutrition-grid__item">
                  <dt>{row.label}</dt>
                  <dd>
                    {result.nutrition[row.key] === null
                      ? 'no declarado'
                      : `${result.nutrition[row.key]} ${row.unit}`}
                  </dd>
                </div>
              ))}
            </dl>
          </section>

          {result.warnings.length > 0 ? (
            <section className="analyze-section" aria-label="Avisos">
              <h3>⚠️ Avisos</h3>
              <ul className="warning-list">
                {result.warnings.map((warning, index) => (
                  <li key={`${warning.type}-${warning.code}-${index}`} className="warning-list__item">
                    {warning.message}
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </Card>
      )}

      {cameraOpen ? (
        <CameraCapture
          onCapture={(blob) => {
            setCameraOpen(false);
            void handleImageSource(blob);
          }}
          onClose={() => setCameraOpen(false)}
        />
      ) : null}
    </>
  );
}
