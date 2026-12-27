import {
  useEffect,
  useId,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
} from 'react';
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
import { Button, Card, Icon, Input, ScoreBadge, Textarea, type IconName } from '../../components/ui';

const POST_TYPE_OPTIONS: readonly { value: PostType; icon: IconName }[] = [
  { value: 'discovery', icon: 'sparkles' },
  { value: 'warning', icon: 'alert-triangle' },
  { value: 'misleading_claim', icon: 'shield-alert' },
  { value: 'alternative', icon: 'check' },
  { value: 'review', icon: 'message' },
];

const MAX_CONTENT_LENGTH = 2000;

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
  const altProductId = useId();
  const fileInputId = useId();

  const [selectedProduct, setSelectedProduct] = useState<ProductRef | null>(() =>
    readProductRef(location.state),
  );
  const [postType, setPostType] = useState<PostType>(() => readPostType(location.state));
  const [alternativeId, setAlternativeId] = useState('');
  const [altFilter, setAltFilter] = useState('');
  const [content, setContent] = useState('');
  const [image, setImage] = useState<Blob | null>(null);
  const [uploadedImageId, setUploadedImageId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);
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

  function processFile(file: File | undefined): void {
    if (file === undefined) return;
    if (!file.type.startsWith('image/')) return;
    compressToWebP(file)
      .then(applyImage)
      .catch(() => applyImage(file));
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>): void {
    const file = event.target.files?.[0];
    event.target.value = '';
    processFile(file);
  }

  function handleDragOver(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setDragActive(true);
  }

  function handleDragLeave(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setDragActive(false);
  }

  function handleDrop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setDragActive(false);
    const file = event.dataTransfer.files?.[0];
    processFile(file);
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
  const normalizedFilter = altFilter.trim().toLowerCase();
  const candidateAlternatives = (productsQuery.data?.products ?? []).filter((item) => {
    if (item.id === selectedProduct?.id) return false;
    if (normalizedFilter === '') return true;
    const haystack = `${item.name} ${item.brand ?? ''}`.toLowerCase();
    return haystack.includes(normalizedFilter);
  });

  return (
    <>
      <div className="page-header">
        <h1 className="page-title">Nueva publicación</h1>
      </div>
      <Card className="compose-form">
        <form onSubmit={handleSubmit} noValidate>
          <fieldset className="compose-type-fieldset">
            <legend className="field__label">Tipo de publicación</legend>
            <div className="compose-type-chips" role="radiogroup" aria-label="Tipo de publicación">
              {POST_TYPE_OPTIONS.map((option) => {
                const selected = option.value === postType;
                return (
                  <button
                    key={option.value}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    className={`compose-type-chip ${selected ? 'is-active' : ''}`.trim()}
                    onClick={() => setPostType(option.value)}
                  >
                    <Icon name={option.icon} size={16} />
                    <span>{POST_TYPE_LABELS[option.value]}</span>
                  </button>
                );
              })}
            </div>
          </fieldset>
          <div className="compose-content-group">
            <Textarea
              label="¿Qué quieres compartir?"
              rows={4}
              maxLength={MAX_CONTENT_LENGTH}
              placeholder="Cuéntale a la comunidad…"
              value={content}
              onChange={(event) => setContent(event.target.value)}
            />
            <span
              className={`compose-counter ${content.length >= MAX_CONTENT_LENGTH ? 'is-limit' : ''}`.trim()}
              aria-live="polite"
            >
              {content.length} / {MAX_CONTENT_LENGTH}
            </span>
          </div>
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
                <Icon name="x" size={16} />
              </button>
            </div>
          ) : null}
          <div className="field">
            <label className="field__label" htmlFor={altProductId}>
              Alternativa más saludable (opcional)
            </label>
            <Input
              label="Buscar alternativa"
              type="search"
              placeholder="Filtrar alternativas por nombre o marca…"
              value={altFilter}
              onChange={(event) => setAltFilter(event.target.value)}
              aria-label="Filtrar alternativa más saludable"
            />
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
          <div
            className={`compose-dropzone ${dragActive ? 'is-dragging' : ''}`.trim()}
            onDragOver={handleDragOver}
            onDragLeave={handleDragLeave}
            onDrop={handleDrop}
          >
            <input
              id={fileInputId}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              capture="environment"
              className="visually-hidden"
              onChange={handleFile}
            />
            {previewUrl !== null ? (
              <div className="compose-preview">
                <img src={previewUrl} alt="Imagen seleccionada" />
                <div className="compose-preview__actions">
                  <label htmlFor={fileInputId} className="btn btn--secondary btn--sm">
                    <Icon name="camera" size={16} />
                    <span>Cambiar imagen</span>
                  </label>
                  <button
                    type="button"
                    className="btn btn--ghost btn--sm compose-preview__remove"
                    aria-label="Quitar imagen"
                    onClick={() => applyImage(null)}
                  >
                    <Icon name="trash" size={16} />
                    <span>Quitar</span>
                  </button>
                </div>
              </div>
            ) : (
              <label htmlFor={fileInputId} className="compose-dropzone__label">
                <Icon name="upload" size={24} />
                <span className="compose-dropzone__title">
                  Arrastra una imagen o haz clic para subir
                </span>
                <span className="compose-dropzone__hint">JPEG, PNG o WebP</span>
              </label>
            )}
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
