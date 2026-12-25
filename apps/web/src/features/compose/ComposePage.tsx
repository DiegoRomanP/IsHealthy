import { useEffect, useState, type ChangeEvent, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import { createPostRequestSchema, productRefSchema, type CreatePostRequest, type ProductRef } from '../../services/schemas';
import { firstIssueMessage, safeParse } from '../../lib/forms';
import { compressToWebP } from '../../lib/image';
import { Button, Card, ScoreBadge, Textarea } from '../../components/ui';

/** Lee el producto precargado desde location.state (viene de "Publicar al feed"). */
function readProductRef(state: unknown): ProductRef | null {
  if (typeof state !== 'object' || state === null) return null;
  return safeParse(productRefSchema, (state as Record<string, unknown>).product);
}

/**
 * Crear publicación: texto (≤2000), imagen opcional y producto analizado
 * opcional (precargado desde /analyze). ≥1 de los tres, como en el contrato.
 */
export default function ComposePage(): JSX.Element {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();

  const [selectedProduct, setSelectedProduct] = useState<ProductRef | null>(() =>
    readProductRef(location.state),
  );
  const [content, setContent] = useState('');
  const [image, setImage] = useState<Blob | null>(null);
  const [uploadedImageId, setUploadedImageId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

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

  const createPost = useMutation({
    mutationFn: (input: CreatePostRequest) => api.createPost(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['feed'] });
      navigate('/', { replace: true });
    },
  });

  function applyImage(nextImage: Blob | null): void {
    // Cambiar/quitar la imagen invalida el image_id ya subido.
    setUploadedImageId(null);
    setImage(nextImage);
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>): void {
    const file = event.target.files?.[0];
    event.target.value = ''; // permite re-seleccionar el mismo archivo
    if (file === undefined) return;
    compressToWebP(file)
      .then(applyImage)
      .catch(() => applyImage(file)); // sin soporte WebP: usa el original
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setFormError(null);
    createPost.reset();
    setSubmitting(true);
    try {
      const trimmed = content.trim();
      // Valida el request ANTES de subir la imagen. El placeholder 'pending'
      // permite que un post solo-imagen pase la regla “al menos uno de tres”.
      const precheck = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: uploadedImageId ?? (image !== null ? 'pending' : undefined),
        product_id: selectedProduct?.id,
      });
      if (!precheck.success) {
        setFormError(firstIssueMessage(precheck.error));
        return;
      }

      let imageId = uploadedImageId;
      if (image !== null && imageId === null) {
        const upload = await api.uploadImage(image);
        imageId = upload.image_id;
        setUploadedImageId(imageId); // reintentos reutilizan este image_id
      }

      const parsed = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: imageId,
        product_id: selectedProduct?.id,
      });
      if (!parsed.success) {
        setFormError(firstIssueMessage(parsed.error));
        return;
      }

      await createPost.mutateAsync(parsed.data);
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  }

  const shownError =
    formError ?? (createPost.isError ? errorMessage(createPost.error) : null);

  const canPublish = content.trim() !== '' || image !== null || selectedProduct !== null;

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Nueva publicación</h1>
      </div>
      <Card className="compose-form">
        <form onSubmit={handleSubmit} noValidate>
          <Textarea
            label="¿Qué quieres compartir?"
            rows={4}
            maxLength={2000}
            placeholder="Cuéntale a la comunidad…"
            value={content}
            onChange={(event) => setContent(event.target.value)}
          />
          {selectedProduct !== null ? (
            <div className="product-chip">
              <ScoreBadge
                score={selectedProduct.score}
                classification={selectedProduct.classification}
                size="sm"
              />
              <span className="product-chip__name">
                {selectedProduct.name}
                {selectedProduct.brand !== null ? ` · ${selectedProduct.brand}` : ''}
              </span>
              <button
                type="button"
                className="product-chip__remove"
                aria-label="Quitar producto"
                onClick={() => setSelectedProduct(null)}
              >
                ✕
              </button>
            </div>
          ) : null}
          <div className="compose-media">
            <label className="btn btn--secondary btn--sm">
              📷 {image === null ? 'Agregar imagen' : 'Cambiar imagen'}
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp"
                capture="environment"
                className="visually-hidden"
                onChange={handleFile}
              />
            </label>
            {previewUrl !== null ? (
              <div className="compose-preview">
                <img src={previewUrl} alt="Imagen seleccionada" />
                <button
                  type="button"
                  className="btn btn--ghost btn--sm"
                  onClick={() => applyImage(null)}
                >
                  Quitar
                </button>
              </div>
            ) : null}
          </div>
          {shownError !== null ? (
            <p className="form-error" role="alert">
              {shownError}
            </p>
          ) : null}
          <Button type="submit" loading={submitting || createPost.isPending} disabled={!canPublish}>
            Publicar
          </Button>
        </form>
      </Card>
    </>
  );
}
