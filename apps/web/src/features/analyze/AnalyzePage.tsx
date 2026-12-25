import { useEffect, useState, type ChangeEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { useMutation } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { compressToWebP } from '../../lib/image';
import { NUTRITION_ROWS } from '../../lib/nutrition';
import { classificationLabels, classificationTones, harmTone } from '../../lib/score';
import { Button, Card, ScoreGauge, Spinner } from '../../components/ui';
import type { ProductRef } from '../../services/schemas';
import CameraCapture from './CameraCapture';

/**
 * Analizar producto: foto (archivo o cámara) → POST /analysis →
 * gauge del score + ingredientes a vigilar + nutrición + avisos.
 * "Publicar al feed" navega a /compose con el producto precargado.
 */
export default function AnalyzePage(): JSX.Element {
  const navigate = useNavigate();
  const [image, setImage] = useState<Blob | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [cameraOpen, setCameraOpen] = useState(false);

  const analysis = useMutation({
    mutationFn: (blob: Blob) => api.analyzeImage(blob),
  });

  // Preview con cleanup de objectURL (efecto puro, compatible con StrictMode).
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
    try {
      const compressed = await compressToWebP(source);
      setImage(compressed);
    } catch {
      // Navegador sin soporte WebP en canvas: usa el original.
      setImage(source);
    }
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>): void {
    const file = event.target.files?.[0];
    event.target.value = ''; // permite re-seleccionar el mismo archivo
    if (file !== undefined) {
      void handleImageSource(file);
    }
  }

  function handleReset(): void {
    analysis.reset();
    setImage(null);
  }

  function handlePublish(): void {
    const result = analysis.data?.analysis;
    if (result === undefined) return;
    const product: ProductRef = {
      id: result.product.id,
      name: result.product.name,
      brand: result.product.brand,
      score: result.score,
      classification: result.classification,
    };
    navigate('/compose', { state: { product } });
  }

  const result = analysis.data?.analysis;

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Analizar producto</h1>
        <p className="page-subtitle">Sube la foto de una etiqueta y te decimos qué tan saludable es.</p>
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
          {previewUrl !== null ? (
            <div className="analyze-preview">
              <img src={previewUrl} alt="Foto seleccionada para analizar" />
            </div>
          ) : null}
          {previewUrl === null ? (
            <p className="muted">
              JPG, PNG o WebP. En móvil, "Subir foto" abre la cámara; en desktop usa "Usar cámara".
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
              <Button variant="primary" onClick={() => image !== null && analysis.mutate(image)}>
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
          <header className="analyze-result__header">
            <ScoreGauge score={result.score} />
            <div className="analyze-result__summary">
              <span className={`classification classification--${classificationTones[result.classification]}`}>
                {classificationLabels[result.classification]}
              </span>
              <h2 className="analyze-result__product">
                {result.product.name}
                {result.product.brand !== null ? (
                  <span className="muted"> · {result.product.brand}</span>
                ) : null}
              </h2>
              {analysis.data?.cached ? <span className="cached-pill">⚡ resultado en caché</span> : null}
              <div className="analyze-actions">
                <Button variant="primary" onClick={handlePublish}>
                  📢 Publicar al feed
                </Button>
                <Button variant="secondary" onClick={handleReset}>
                  Analizar otra foto
                </Button>
              </div>
            </div>
          </header>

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
            <h3>Nutrición <span className="muted">por {result.nutrition.serving_size ?? 'porción'}</span></h3>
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
