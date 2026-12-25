import { useEffect, useId, useState, type ChangeEvent, type FormEvent } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../services/api';
import { errorMessage } from '../../services/backend';
import {
  createPostRequestSchema,
  postTypeSchema,
  productRefSchema,
  type CreatePostRequest,
  type PostType,
  type ProductRef,
} from '../../services/schemas';
import { POST_TYPE_LABELS } from '../../lib/badges';
import { firstIssueMessage, safeParse } from '../../lib/forms';
import { compressToWebP } from '../../lib/image';
import { Button, Card, ScoreBadge, Textarea } from '../../components/ui';

const POST_TYPE_OPTIONS: readonly PostType[] = [
  'discovery',
  'warning',
  'misleading_claim',
  'alternative',
  'review',
];

function readProductRef(state: unknown): ProductRef | null {
  if (typeof state !== 'object' || state === null) return null;
  return safeParse(productRefSchema, (state as Record<string, unknown>).product);
}

function readPostType(state: unknown): PostType {
  if (typeof state !== 'object' || state === null) return 'discovery';
  return safeParse(postTypeSchema, (state as Record<string, unknown>).post_type) ?? 'discovery';
}

export default function ComposePage(): JSX.Element {
  const navigate = useNavigate();
  const location = useLocation();
  const queryClient = useQueryClient();
  const postTypeId = useId();
  const altProductId = useId();

  const [selectedProduct, setSelectedProduct] = useState<ProductRef | null>(() =>
    readProductRef(location.state),
  );
  const [postType, setPostType] = useState<PostType>(() => readPostType(location.state));
  const [alternativeId, setAlternativeId] = useState('');
  const [content, setContent] = useState('');
  const [image, setImage] = useState<Blob | null>(null);
  const [uploadedImageId, setUploadedImageId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const productsQuery = useQuery({
    queryKey: ['products', 'compose-options'],
    queryFn: () => api.searchProducts({ limit: 30 }),
    staleTime: 60_000,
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

  const createPost = useMutation({
    mutationFn: (input: CreatePostRequest) => api.createPost(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['feed'] });
      navigate('/', { replace: true });
    },
  });

  function applyImage(nextImage: Blob | null): void {
    setUploadedImageId(null);
    setImage(nextImage);
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>): void {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (file === undefined) return;
    compressToWebP(file)
      .then(applyImage)
      .catch(() => applyImage(file));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setFormError(null);
    createPost.reset();
    setSubmitting(true);
    try {
      const trimmed = content.trim();
      const precheck = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: uploadedImageId ?? (image !== null ? 'pending' : undefined),
        product_id: selectedProduct?.id,
        post_type: postType,
        alternative_product_id: alternativeId !== '' ? alternativeId : undefined,
      });
      if (!precheck.success) {
        setFormError(firstIssueMessage(precheck.error));
        return;
      }

      let imageId = uploadedImageId;
      if (image !== null && imageId === null) {
        const upload = await api.uploadImage(image);
        imageId = upload.image_id;
        setUploadedImageId(imageId);
      }

      const parsed = createPostRequestSchema.safeParse({
        content: trimmed === '' ? undefined : trimmed,
        image_id: imageId,
        product_id: selectedProduct?.id,
        post_type: postType,
        alternative_product_id: alternativeId !== '' ? alternativeId : undefined,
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
  const candidateAlternatives = (productsQuery.data?.products ?? []).filter(
    (item) => item.id !== selectedProduct?.id,
  );

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Nueva publicación</h1>
      </div>
      <Card className="compose-form">
        <form onSubmit={handleSubmit} noValidate>
          <div className="field">
            <label className="field__label" htmlFor={postTypeId}>
              Tipo de publicación
            </label>
            <select
              id={postTypeId}
              className="field__input field__select"
              value={postType}
              onChange={(event) => {
                const parsed = safeParse(postTypeSchema, event.target.value);
                if (parsed !== null) setPostType(parsed);
              }}
            >
              {POST_TYPE_OPTIONS.map((option) => (
                <option key={option} value={option}>
                  {POST_TYPE_LABELS[option]}
                </option>
              ))}
            </select>
          </div>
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
          <div className="field">
            <label className="field__label" htmlFor={altProductId}>
              Alternativa más saludable (opcional)
            </label>
            <select
              id={altProductId}
              className="field__input field__select"
              value={alternativeId}
              onChange={(event) => setAlternativeId(event.target.value)}
            >
              <option value="">Sin alternativa seleccionada</option>
              {candidateAlternatives.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.name}
                  {item.brand !== null ? ` · ${item.brand}` : ''}
                  {item.score !== null ? ` (Score ${item.score})` : ''}
                </option>
              ))}
            </select>
          </div>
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
