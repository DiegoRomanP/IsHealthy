import { z } from 'zod';
import {
  ApiError,
  type AnalyzeImageOptions,
  type ApiBackend,
  type FeedParams,
  type ImageInput,
  type ListParams,
  type SearchParams,
} from './backend';
import { clearToken, getToken } from './token';
import { getMockImageUrl, mockBackend } from './mock';
import {
  alternativesResponseSchema,
  analysisJobSchema,
  analysisResponseSchema,
  authResponseSchema,
  commentResponseSchema,
  commentsResponseSchema,
  feedResponseSchema,
  imageUploadResponseSchema,
  likeResponseSchema,
  meResponseSchema,
  postResponseSchema,
  productResponseSchema,
  productsResponseSchema,
  verificationSummarySchema,
} from './schemas';

const BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1';
const CDN_URL = process.env.EXPO_PUBLIC_CDN_URL?.replace(/\/+$/, '') ?? '';
const USE_MOCK = (process.env.EXPO_PUBLIC_USE_MOCK ?? 'true') !== 'false';
const JSON_TIMEOUT_MS = 10000;
const UPLOAD_TIMEOUT_MS = 20000;
const RETRY_DELAYS_MS = [300, 900];
const RETRYABLE_STATUSES = new Set([502, 503, 504]);

let lastRttMs = 0;

export function getLastRttMs(): number {
  return lastRttMs;
}

const confirmVisualMatchResponseSchema = z.object({
  job: analysisJobSchema,
  analysis: analysisResponseSchema.nullable().optional(),
});

const presignImageResponseSchema = z.object({
  image_id: z.string(),
  upload_url: z.string(),
  expires_in: z.number(),
  public_url: z.string(),
  thumb_url: z.string(),
});

interface ApiErrorBody {
  detail?: unknown;
  code?: unknown;
}

interface FetchRetryOptions {
  timeoutMs: number;
  retries?: number;
  allowRetry?: boolean;
}

function createIdempotencyKey(): string {
  if (typeof globalThis.crypto !== 'undefined' && typeof globalThis.crypto.randomUUID === 'function') {
    return globalThis.crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function fetchWithTimeoutAndRetry(
  url: string,
  init: RequestInit,
  { timeoutMs, retries = 2, allowRetry = false }: FetchRetryOptions,
): Promise<Response> {
  const maxAttempts = allowRetry ? 1 + Math.min(retries, RETRY_DELAYS_MS.length) : 1;
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const startedAt = Date.now();
    try {
      const response = await fetch(url, { ...init, signal: controller.signal });
      lastRttMs = Math.max(0, Date.now() - startedAt);
      if (allowRetry && attempt < maxAttempts - 1 && RETRYABLE_STATUSES.has(response.status)) {
        await sleep(RETRY_DELAYS_MS[attempt]);
        continue;
      }
      return response;
    } catch (error) {
      lastRttMs = Math.max(0, Date.now() - startedAt);
      if (!allowRetry || attempt >= maxAttempts - 1) {
        throw error;
      }
      await sleep(RETRY_DELAYS_MS[attempt]);
    } finally {
      clearTimeout(timer);
    }
  }
  throw new Error('Retry loop exited unexpectedly');
}

function normalizeImageContentType(mimeType: string): 'image/jpeg' | 'image/png' | 'image/webp' {
  if (mimeType === 'image/jpeg' || mimeType === 'image/png' || mimeType === 'image/webp') {
    return mimeType;
  }
  return 'image/webp';
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return await response.json();
  } catch {
    throw new ApiError(500, 'INTERNAL_ERROR', 'Respuesta del servidor inválida');
  }
}

type UnauthorizedHandler = () => void;

let unauthorizedHandler: UnauthorizedHandler | null = null;

export function setUnauthorizedHandler(handler: UnauthorizedHandler | null): void {
  unauthorizedHandler = handler;
}

async function handleUnauthorized(path: string): Promise<void> {
  if (path === '/auth/login' || path === '/auth/register') return;
  await clearToken();
  unauthorizedHandler?.();
}

async function readApiError(response: Response): Promise<ApiError> {
  let code: string | null = null;
  let message = `Error HTTP ${response.status}`;
  try {
    const parsed: unknown = await response.json();
    if (typeof parsed === 'object' && parsed !== null) {
      const body = parsed as ApiErrorBody;
      if (typeof body.detail === 'string') message = body.detail;
      if (typeof body.code === 'string') code = body.code;
    }
  } catch {
    return new ApiError(response.status, code, message);
  }
  return new ApiError(response.status, code, message);
}

async function request<S extends z.ZodTypeAny>(
  path: string,
  schema: S,
  init?: RequestInit & { json?: unknown; idempotencyKey?: string; timeoutMs?: number },
): Promise<z.infer<S>> {
  const token = await getToken();
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token !== null) headers.Authorization = `Bearer ${token}`;
  if (init?.idempotencyKey !== undefined) headers['Idempotency-Key'] = init.idempotencyKey;
  let body = init?.body;
  if (init?.json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(init.json);
  }
  const method = init?.method ?? 'GET';
  const allowRetry = method === 'GET' || headers['Idempotency-Key'] !== undefined;
  const timeoutMs = init?.timeoutMs ?? JSON_TIMEOUT_MS;
  let response: Response;
  try {
    response = await fetchWithTimeoutAndRetry(
      `${BASE_URL}${path}`,
      { ...init, method, headers, body },
      { timeoutMs, retries: 2, allowRetry },
    );
  } catch {
    throw new ApiError(0, 'NETWORK', 'No se pudo conectar con el servidor');
  }
  if (!response.ok) {
    if (response.status === 401) {
      await handleUnauthorized(path);
    }
    throw await readApiError(response);
  }
  const data: unknown = response.status === 204 ? undefined : await readJson(response);
  const result = schema.safeParse(data);
  if (!result.success) {
    throw new ApiError(500, 'INTERNAL_ERROR', 'Respuesta del servidor inválida');
  }
  return result.data;
}

async function uploadMultipart<S extends z.ZodTypeAny>(
  path: string,
  image: ImageInput | null,
  schema: S,
  fields?: Record<string, string>,
): Promise<z.infer<S>> {
  const token = await getToken();
  const form = new FormData();
  if (image !== null) {
    form.append('image', {
      uri: image.uri,
      type: image.mimeType,
      name: image.fileName ?? 'upload.jpg',
    } as unknown as Blob);
  }
  if (fields) {
    for (const [key, value] of Object.entries(fields)) {
      form.append(key, value);
    }
  }
  let response: Response;
  try {
    response = await fetchWithTimeoutAndRetry(
      `${BASE_URL}${path}`,
      {
        method: 'POST',
        headers: token !== null ? { Authorization: `Bearer ${token}` } : undefined,
        body: form,
      },
      { timeoutMs: UPLOAD_TIMEOUT_MS, allowRetry: false },
    );
  } catch {
    throw new ApiError(0, 'NETWORK', 'No se pudo conectar con el servidor');
  }
  if (!response.ok) {
    if (response.status === 401) {
      await handleUnauthorized(path);
    }
    throw await readApiError(response);
  }
  const data = await readJson(response);
  const result = schema.safeParse(data);
  if (!result.success) {
    throw new ApiError(500, 'INTERNAL_ERROR', 'Respuesta del servidor inválida');
  }
  return result.data;
}

function withQuery(params: ListParams | FeedParams | SearchParams): string {
  const query = new URLSearchParams();
  if ('q' in params && params.q) query.set('q', params.q);
  if ('post_type' in params && params.post_type) query.set('post_type', params.post_type);
  if (params.limit !== undefined) query.set('limit', String(Math.trunc(params.limit)));
  if (params.cursor) query.set('cursor', params.cursor);
  const encoded = query.toString();
  return encoded ? `?${encoded}` : '';
}

const httpBackend: ApiBackend = {
  register(input) {
    return request('/auth/register', authResponseSchema, { method: 'POST', json: input });
  },
  login(input) {
    return request('/auth/login', authResponseSchema, { method: 'POST', json: input });
  },
  getMe() {
    return request('/auth/me', meResponseSchema);
  },
  getFeed(params: FeedParams) {
    return request(`/feed${withQuery(params)}`, feedResponseSchema);
  },
  createPost(input) {
    return request('/posts', postResponseSchema, {
      method: 'POST',
      json: input,
      idempotencyKey: createIdempotencyKey(),
    });
  },
  getPost(id: string) {
    return request(`/posts/${encodeURIComponent(id)}`, postResponseSchema);
  },
  deletePost(id: string) {
    return request(`/posts/${encodeURIComponent(id)}`, z.void(), { method: 'DELETE' });
  },
  getComments(postId: string, params: ListParams) {
    return request(
      `/posts/${encodeURIComponent(postId)}/comments${withQuery(params)}`,
      commentsResponseSchema,
    );
  },
  createComment(postId: string, input) {
    return request(`/posts/${encodeURIComponent(postId)}/comments`, commentResponseSchema, {
      method: 'POST',
      json: input,
      idempotencyKey: createIdempotencyKey(),
    });
  },
  likePost(postId: string) {
    return request(`/posts/${encodeURIComponent(postId)}/like`, likeResponseSchema, { method: 'POST' });
  },
  unlikePost(postId: string) {
    return request(`/posts/${encodeURIComponent(postId)}/like`, z.void(), { method: 'DELETE' });
  },
  analyzeImage(image: ImageInput, options?: AnalyzeImageOptions) {
    const fields: Record<string, string> = {};
    const trimmedBarcode = options?.barcode?.trim();
    if (trimmedBarcode) fields.barcode = trimmedBarcode;
    if (options?.forceOcr) fields.force_ocr = 'true';
    const trimmedOcr = options?.ocrText?.trim();
    if (trimmedOcr) fields.ocr_text = trimmedOcr;
    return uploadMultipart('/analysis', image, analysisResponseSchema, fields);
  },
  confirmVisualMatch(jobId, input) {
    return request(`/analysis/jobs/${encodeURIComponent(jobId)}/confirm`, confirmVisualMatchResponseSchema, {
      method: 'POST',
      json: input,
    });
  },
  async uploadImage(image: ImageInput) {
    const contentType = normalizeImageContentType(image.mimeType);
    try {
      const localResponse = await fetchWithTimeoutAndRetry(
        image.uri,
        {},
        { timeoutMs: UPLOAD_TIMEOUT_MS, allowRetry: false },
      );
      const blob = await localResponse.blob();
      if (blob.size > 0) {
        const presigned = await request('/images/presign', presignImageResponseSchema, {
          method: 'POST',
          json: { content_type: contentType, size_bytes: blob.size },
          timeoutMs: JSON_TIMEOUT_MS,
        });
        let putResponse: Response;
        try {
          putResponse = await fetchWithTimeoutAndRetry(
            presigned.upload_url,
            {
              method: 'PUT',
              headers: { 'Content-Type': contentType },
              body: blob,
            },
            { timeoutMs: UPLOAD_TIMEOUT_MS, allowRetry: false },
          );
        } catch {
          throw new ApiError(0, 'NETWORK', 'No se pudo subir la imagen');
        }
        if (!putResponse.ok) {
          throw new ApiError(putResponse.status, 'INTERNAL_ERROR', `Error HTTP ${putResponse.status}`);
        }
        return { image_id: presigned.image_id, url: presigned.public_url };
      }
    } catch (error) {
      if (!(error instanceof ApiError) || (error.status !== 422 && error.status !== 404)) {
        throw error;
      }
    }
    return uploadMultipart('/images', image, imageUploadResponseSchema);
  },
  getProduct(id: string) {
    return request(`/products/${encodeURIComponent(id)}`, productResponseSchema);
  },
  verifyProduct(productId, input) {
    return request(`/products/${encodeURIComponent(productId)}/verify`, verificationSummarySchema, {
      method: 'POST',
      json: input,
    });
  },
  getProductAlternatives(productId, limit = 10) {
    const query = new URLSearchParams({ limit: String(Math.trunc(limit)) });
    return request(
      `/products/${encodeURIComponent(productId)}/alternatives?${query.toString()}`,
      alternativesResponseSchema,
    );
  },
  searchProducts(params: SearchParams) {
    return request(`/products${withQuery(params)}`, productsResponseSchema);
  },
};

export const api: ApiBackend = USE_MOCK ? mockBackend : httpBackend;

export function imageUrl(imageId: string, variant: 'thumb' | 'full' = 'full'): string | null {
  if (USE_MOCK) return getMockImageUrl(imageId);
  if (CDN_URL) return `${CDN_URL}/media/${variant}/${encodeURIComponent(imageId)}.webp`;
  return `${BASE_URL}/images/${encodeURIComponent(imageId)}`;
}
