import { z, type ZodType, type ZodTypeDef } from 'zod';
import {
  ApiError,
  type AnalyzeOptions,
  type ApiBackend,
  type FeedParams,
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
  confirmVisualMatchRequestSchema,
  createCommentRequestSchema,
  createPostRequestSchema,
  explainIngredientsRequestSchema,
  feedResponseSchema,
  imageUploadResponseSchema,
  likeResponseSchema,
  loginRequestSchema,
  meResponseSchema,
  postResponseSchema,
  productExplanationSchema,
  productResponseSchema,
  productsResponseSchema,
  registerRequestSchema,
  verificationSummarySchema,
  verifyProductRequestSchema,
} from './schemas';

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';
const CDN_URL = import.meta.env.VITE_CDN_URL?.replace(/\/+$/, '') ?? '';
const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';
const JSON_TIMEOUT_MS = 10000;
const UPLOAD_TIMEOUT_MS = 20000;
const RETRY_DELAYS_MS = [300, 900];
const RETRYABLE_STATUSES = new Set([502, 503, 504]);

export const IS_MOCK = USE_MOCK;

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

interface RequestOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
  headers?: Record<string, string>;
  timeoutMs?: number;
  idempotencyKey?: string;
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
    try {
      const response = await fetch(url, { ...init, signal: controller.signal });
      if (allowRetry && attempt < maxAttempts - 1 && RETRYABLE_STATUSES.has(response.status)) {
        await sleep(RETRY_DELAYS_MS[attempt]);
        continue;
      }
      return response;
    } catch (error) {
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

function handleUnauthorized(path: string): void {
  if (path === '/auth/login' || path === '/auth/register') return;
  if (getToken() === null) return;
  clearToken();
  if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
    window.location.assign('/login');
  }
}

function extractError(body: unknown, status: number): ApiError {
  if (
    typeof body === 'object' &&
    body !== null &&
    typeof (body as Record<string, unknown>).detail === 'string' &&
    typeof (body as Record<string, unknown>).code === 'string'
  ) {
    const record = body as { detail: string; code: string };
    return new ApiError(status, record.code, record.detail);
  }
  return new ApiError(status, 'INTERNAL_ERROR', `Error inesperado (${status})`);
}

async function request<T>(
  path: string,
  schema: ZodType<T, ZodTypeDef, unknown>,
  init: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json', ...init.headers };
  const token = getToken();
  if (token !== null) headers.Authorization = `Bearer ${token}`;
  if (init.body !== undefined) headers['Content-Type'] = 'application/json';
  if (init.idempotencyKey !== undefined) headers['Idempotency-Key'] = init.idempotencyKey;

  const method = init.method ?? 'GET';
  const allowRetry = method === 'GET' || headers['Idempotency-Key'] !== undefined;
  const timeoutMs = init.timeoutMs ?? (init.formData !== undefined ? UPLOAD_TIMEOUT_MS : JSON_TIMEOUT_MS);

  let response: Response;
  try {
    response = await fetchWithTimeoutAndRetry(
      `${BASE_URL}${path}`,
      {
        method,
        headers,
        body: init.formData ?? (init.body === undefined ? undefined : JSON.stringify(init.body)),
      },
      { timeoutMs, retries: 2, allowRetry },
    );
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'No se pudo conectar con el servidor');
  }

  if (response.status === 204) {
    return undefined as T;
  }

  let body: unknown = null;
  const text = await response.text();
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = null;
    }
  }

  if (!response.ok) {
    if (response.status === 401) {
      handleUnauthorized(path);
    }
    throw extractError(body, response.status);
  }

  return schema.parse(body);
}

function withQuery(path: string, params: ListParams): string {
  const query = new URLSearchParams();
  if (params.cursor !== undefined) query.set('cursor', params.cursor);
  if (params.limit !== undefined) query.set('limit', String(params.limit));
  const suffix = query.toString();
  return suffix ? `${path}?${suffix}` : path;
}

const httpBackend: ApiBackend = {
  async register(input) {
    return request('/auth/register', authResponseSchema, {
      method: 'POST',
      body: registerRequestSchema.parse(input),
    });
  },

  async login(input) {
    return request('/auth/login', authResponseSchema, {
      method: 'POST',
      body: loginRequestSchema.parse(input),
    });
  },

  async getMe() {
    return request('/auth/me', meResponseSchema);
  },

  async getFeed(params: FeedParams) {
    const query = new URLSearchParams();
    if (params.cursor !== undefined) query.set('cursor', params.cursor);
    if (params.limit !== undefined) query.set('limit', String(params.limit));
    if (params.post_type !== undefined) query.set('post_type', params.post_type);
    const suffix = query.toString();
    return request(suffix ? `/feed?${suffix}` : '/feed', feedResponseSchema);
  },

  async createPost(input) {
    return request('/posts', postResponseSchema, {
      method: 'POST',
      body: createPostRequestSchema.parse(input),
      idempotencyKey: createIdempotencyKey(),
    });
  },

  async getPost(id: string) {
    return request(`/posts/${encodeURIComponent(id)}`, postResponseSchema);
  },

  async deletePost(id: string) {
    await request<void>(`/posts/${encodeURIComponent(id)}`, z.void(), { method: 'DELETE' });
  },

  async getComments(postId: string, params: ListParams) {
    return request(
      withQuery(`/posts/${encodeURIComponent(postId)}/comments`, params),
      commentsResponseSchema,
    );
  },

  async createComment(postId: string, input) {
    return request(`/posts/${encodeURIComponent(postId)}/comments`, commentResponseSchema, {
      method: 'POST',
      body: createCommentRequestSchema.parse(input),
      idempotencyKey: createIdempotencyKey(),
    });
  },

  async likePost(postId: string) {
    return request(`/posts/${encodeURIComponent(postId)}/like`, likeResponseSchema, {
      method: 'POST',
    });
  },

  async unlikePost(postId: string) {
    await request<void>(`/posts/${encodeURIComponent(postId)}/like`, z.void(), {
      method: 'DELETE',
    });
  },

  async analyzeImage(image: Blob, options?: AnalyzeOptions) {
    const formData = new FormData();
    if (image) {
      formData.append('image', image, 'photo.webp');
    }
    if (options?.barcode !== undefined && options.barcode.trim() !== '') {
      formData.append('barcode', options.barcode.trim());
    }
    if (options?.forceOcr === true) {
      formData.append('force_ocr', 'true');
    }
    const trimmedOcr = options?.ocrText?.trim();
    if (trimmedOcr) {
      formData.append('ocr_text', trimmedOcr);
    }
    return request('/analysis', analysisResponseSchema, {
      method: 'POST',
      formData,
      timeoutMs: UPLOAD_TIMEOUT_MS,
    });
  },

  async confirmVisualMatch(jobId: string, input) {
    return request(
      `/analysis/jobs/${encodeURIComponent(jobId)}/confirm`,
      confirmVisualMatchResponseSchema,
      {
        method: 'POST',
        body: confirmVisualMatchRequestSchema.parse(input),
      },
    );
  },

  async uploadImage(image: Blob) {
    const contentType = normalizeImageContentType(image.type);
    try {
      const presigned = await request('/images/presign', presignImageResponseSchema, {
        method: 'POST',
        body: { content_type: contentType, size_bytes: image.size },
        timeoutMs: JSON_TIMEOUT_MS,
      });
      let putResponse: Response;
      try {
        putResponse = await fetchWithTimeoutAndRetry(
          presigned.upload_url,
          {
            method: 'PUT',
            headers: { 'Content-Type': contentType },
            body: image,
          },
          { timeoutMs: UPLOAD_TIMEOUT_MS, allowRetry: false },
        );
      } catch {
        throw new ApiError(0, 'NETWORK_ERROR', 'No se pudo subir la imagen');
      }
      if (!putResponse.ok) {
        throw new ApiError(putResponse.status, 'INTERNAL_ERROR', `Error al subir la imagen (${putResponse.status})`);
      }
      return { image_id: presigned.image_id, url: presigned.public_url };
    } catch (error) {
      if (!(error instanceof ApiError) || (error.status !== 422 && error.status !== 404)) {
        throw error;
      }
    }
    const formData = new FormData();
    formData.append('image', image, 'photo.webp');
    return request('/images', imageUploadResponseSchema, {
      method: 'POST',
      formData,
      timeoutMs: UPLOAD_TIMEOUT_MS,
    });
  },

  async getProduct(id: string) {
    return request(`/products/${encodeURIComponent(id)}`, productResponseSchema);
  },

  async searchProducts(params: SearchParams) {
    const query = new URLSearchParams();
    if (params.q !== undefined) query.set('q', params.q);
    if (params.cursor !== undefined) query.set('cursor', params.cursor);
    if (params.limit !== undefined) query.set('limit', String(params.limit));
    const suffix = query.toString();
    return request(suffix ? `/products?${suffix}` : '/products', productsResponseSchema);
  },

  async verifyProduct(productId: string, input) {
    return request(`/products/${encodeURIComponent(productId)}/verify`, verificationSummarySchema, {
      method: 'POST',
      body: verifyProductRequestSchema.parse(input),
    });
  },

  async getProductAlternatives(productId: string, limit?: number) {
    const suffix = limit !== undefined ? `?limit=${encodeURIComponent(String(limit))}` : '';
    return request(
      `/products/${encodeURIComponent(productId)}/alternatives${suffix}`,
      alternativesResponseSchema,
    );
  },

  async getProductExplanation(productId: string) {
    return request(
      `/products/${encodeURIComponent(productId)}/explanation`,
      productExplanationSchema,
    );
  },

  async explainIngredients(input) {
    return request('/ingredients/explain', productExplanationSchema, {
      method: 'POST',
      body: explainIngredientsRequestSchema.parse(input),
    });
  },
};

export const api: ApiBackend = USE_MOCK ? mockBackend : httpBackend;

export function getImageUrl(imageId: string, variant: 'thumb' | 'full' = 'full'): string | null {
  if (USE_MOCK) return getMockImageUrl(imageId);
  if (CDN_URL) return `${CDN_URL}/media/${variant}/${encodeURIComponent(imageId)}.webp`;
  return `${BASE_URL}/images/${encodeURIComponent(imageId)}`;
}
