import { useEffect, useState, type ChangeEvent, type DragEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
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
import { Button, Card, Icon, ScoreGauge, ScoreIcon, Spinner } from '../../components/ui';
import type { AnalysisResponse, PostType, ProductRef } from '../../services/schemas';
import BarcodeScanner from './BarcodeScanner';
import CameraCapture from './CameraCapture';
import ClaimAlertsCard from './ClaimAlertsCard';
import IngredientExplanationPanel from './IngredientExplanationPanel';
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
  const [isDragging, setIsDragging] = useState(false);
  const [ingredientFilter, setIngredientFilter] = useState<'all' | 'watched'>('all');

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

  function handleDragOver(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setIsDragging(true);
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setIsDragging(false);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setIsDragging(false);
    const file = event.dataTransfer.files?.[0];
    if (file !== undefined && file.type.startsWith('image/')) {
      void handleImageSource(file);
    }
  }

  function handleReset(): void {
    analysis.reset();
    confirmMatch.reset();
    setActiveResponse(null);
    setConfirmed(false);
    setIngredientFilter('all');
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

  const explanationQuery = useQuery({
    queryKey: [
      'analysis-explanation',
      result?.product.id ?? null,
      result?.product.name ?? '',
      result?.ingredients.map((item) => item.name).join('|') ?? '',
    ],
    enabled:
      result !== undefined &&
      (Boolean(result.product.id) || result.ingredients.length > 0),
    queryFn: async () => {
      if (!result) return null;
      if (result.product.id && typeof api.getProductExplanation === 'function') {
        return api.getProductExplanation(result.product.id);
      }
      if (result.ingredients.length > 0 && typeof api.explainIngredients === 'function') {
        return api.explainIngredients({
          product_name: result.product.name,
          ingredients: result.ingredients.map((item) => item.name),
          nutrition: result.nutrition,
        });
      }
      return null;
    },
    retry: false,
    staleTime: 60_000,
  });

  const watchedCount = result?.ingredients.filter((ingredient) => ingredient.matched).length ?? 0;
  const hasBarcode = barcode.trim().length >= 8;
  const canAnalyze = image !== null || hasBarcode;
  const visibleIngredients =
    result === undefined
      ? []
      : ingredientFilter === 'watched'
        ? result.ingredients.filter((ingredient) => ingredient.matched)
        : result.ingredients;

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
          <div
            className={`analyze-dropzone ${isDragging ? 'is-dragging' : ''}`.trim()}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
          >
            <Icon name="upload" size={24} className="analyze-dropzone__icon" />
            <p className="analyze-dropzone__title">Arrastra una foto de la etiqueta aquí</p>
            <p className="muted analyze-dropzone__hint">JPG, PNG o WebP</p>
            <div className="analyze-actions">
              <label className="btn btn--secondary btn--md">
                <Icon name="upload" size={18} />
                Subir foto
                <input
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  capture="environment"
                  className="visually-hidden"
                  onChange={handleFile}
                />
              </label>
              <Button variant="secondary" onClick={() => setCameraOpen(true)}>
                <Icon name="camera" size={18} />
                Usar cámara
              </Button>
            </div>
          </div>
          <BarcodeScanner value={barcode} onChange={setBarcode} disabled={analysis.isPending} />
          {previewUrl !== null ? (
            <div className="analyze-preview">
              <img src={previewUrl} alt="Foto seleccionada para analizar" />
            </div>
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
          {canAnalyze && !analysis.isPending ? (
            <div className="analyze-actions">
              <Button
                variant="primary"
                onClick={() =>
                  analysis.mutate({ blob: image ?? new Blob(), code: barcode })
                }
              >
                Analizar
              </Button>
              {previewUrl !== null ? (
                <Button variant="ghost" onClick={handleReset}>
                  Quitar foto
                </Button>
              ) : null}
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
                {activeResponse?.cached ? (
                  <span className="cached-pill">
                    <Icon name="bolt" size={14} />
                    resultado en caché
                  </span>
                ) : null}
                {result.recognition_source !== undefined ? (
                  <span className="cached-pill">
                    {RECOGNITION_SOURCE_LABELS[result.recognition_source]}
                  </span>
                ) : null}
                {result.barcode != null ? <span className="cached-pill">EAN {result.barcode}</span> : null}
              </div>
              <div className="analyze-actions">
                <Button variant="primary" onClick={handlePublish}>
                  <Icon name="alert-triangle" size={18} />
                  Publicar alerta al feed
                </Button>
                <Button variant="secondary" onClick={handleReset}>
                  Analizar otra foto
                </Button>
              </div>
            </div>
          </header>

          <ClaimAlertsCard alerts={result.claim_alerts} />

          <section className="analyze-section" aria-label="Ingredientes a vigilar">
            <div className="analyze-section__header">
              <h3>Ingredientes a vigilar</h3>
              {result.ingredients.length > 0 ? (
                <div className="ingredient-filter" role="group" aria-label="Filtrar ingredientes">
                  <button
                    type="button"
                    className={`ingredient-filter__btn ${ingredientFilter === 'all' ? 'is-active' : ''}`.trim()}
                    aria-pressed={ingredientFilter === 'all'}
                    onClick={() => setIngredientFilter('all')}
                  >
                    Todos ({result.ingredients.length})
                  </button>
                  <button
                    type="button"
                    className={`ingredient-filter__btn ${ingredientFilter === 'watched' ? 'is-active' : ''}`.trim()}
                    aria-pressed={ingredientFilter === 'watched'}
                    onClick={() => setIngredientFilter('watched')}
                  >
                    A vigilar ({watchedCount})
                  </button>
                </div>
              ) : null}
            </div>
            {result.ingredients.length === 0 ? (
              <p className="muted">La etiqueta no declara ingredientes.</p>
            ) : (
              <>
                {result.ingredients.every((ingredient) => !ingredient.matched) ? (
                  <p className="muted">
                    Ningún ingrediente coincide con la lista de vigilancia. Buena señal.
                  </p>
                ) : null}
                {visibleIngredients.length === 0 ? (
                  <p className="muted">No hay ingredientes marcados para vigilar.</p>
                ) : (
                  <ul className="ingredient-list">
                    {visibleIngredients.map((ingredient, index) => (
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
                )}
              </>
            )}
          </section>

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
              <h3 className="heading-with-icon">
                <Icon name="alert-triangle" size={18} />
                Avisos
              </h3>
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
