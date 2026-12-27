import {
  useEffect,
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type DragEvent,
  type FormEvent,
  type KeyboardEvent,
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
  const productPickerId = useId();
  const fileInputId = useId();
  const chipRefs = useRef<(HTMLButtonElement | null)[]>([]);

  const [selectedProduct, setSelectedProduct] = useState<ProductRef | null>(() =>
    readProductRef(location.state),
  );
  const [productFilter, setProductFilter] = useState('');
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
      void queryClient.invalidateQueries({ queryKey: ['profile-posts'] });
      navigate('/', { replace: true, state: { toast: 'Publicación creada' } });
    },
  });

  function handleTypeKeyDown(event: KeyboardEvent<HTMLButtonElement>, index: number): void {
    const last = POST_TYPE_OPTIONS.length - 1;
    let nextIndex = index;
    if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
      nextIndex = index === last ? 0 : index + 1;
    } else if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
      nextIndex = index === 0 ? last : index - 1;
    } else if (event.key === 'Home') {
      nextIndex = 0;
    } else if (event.key === 'End') {
      nextIndex = last;
    } else {
      return;
    }
    event.preventDefault();
    const nextOption = POST_TYPE_OPTIONS[nextIndex];
    if (nextOption !== undefined) {
      setPostType(nextOption.value);
      chipRefs.current[nextIndex]?.focus();
    }
  }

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
  const normalizedProductFilter = productFilter.trim().toLowerCase();
  const catalogProducts = productsQuery.data?.products ?? [];
  const candidateProducts = catalogProducts.filter((item) => {
    if (normalizedProductFilter === '') return true;
    const haystack = `${item.name} ${item.brand ?? ''}`.toLowerCase();
    return haystack.includes(normalizedProductFilter);
  });
  const candidateAlternatives = catalogProducts.filter((item) => {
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
              {POST_TYPE_OPTIONS.map((option, index) => {
                const selected = option.value === postType;
                return (
                  <button
                    key={option.value}
                    ref={(el) => {
                      chipRefs.current[index] = el;
                    }}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    tabIndex={selected ? 0 : -1}
                    className={`compose-type-chip ${selected ? 'is-active' : ''}`.trim()}
                    onClick={() => setPostType(option.value)}
                    onKeyDown={(event) => handleTypeKeyDown(event, index)}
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
          ) : (
            <div className="field compose-product-picker">
              <label className="field__label" htmlFor={productPickerId}>
                Producto principal (opcional)
              </label>
              <Input
                label="Buscar producto"
                type="search"
                placeholder="Filtrar productos por nombre o marca…"
                value={productFilter}
                onChange={(event) => setProductFilter(event.target.value)}
              />
              <select
                id={productPickerId}
                className="field__input field__select"
                value=""
                onChange={(event) => {
                  const chosen = candidateProducts.find((item) => item.id === event.target.value);
                  if (chosen !== undefined) {
                    setSelectedProduct(chosen);
                    setProductFilter('');
                  }
                }}
              >
                <option value="">Seleccionar producto del catálogo</option>
                {candidateProducts.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.name}
                    {item.brand !== null ? ` · ${item.brand}` : ''}
                    {item.score !== null ? ` (Score ${item.score})` : ''}
                  </option>
                ))}
              </select>
              {normalizedProductFilter !== '' ? (
                <p className="compose-filter-hint" aria-live="polite">
                  {candidateProducts.length === 0
                    ? 'Sin coincidencias'
                    : `${candidateProducts.length} ${candidateProducts.length === 1 ? 'producto encontrado' : 'productos encontrados'}`}
                </p>
              ) : null}
            </div>
          )}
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
            {normalizedFilter !== '' ? (
              <p className="compose-filter-hint" aria-live="polite">
                {candidateAlternatives.length === 0
                  ? 'Sin coincidencias'
                  : `${candidateAlternatives.length} ${candidateAlternatives.length === 1 ? 'coincidencia' : 'coincidencias'}`}
              </p>
            ) : null}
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
