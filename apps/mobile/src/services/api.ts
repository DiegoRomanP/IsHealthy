import { z } from 'zod';
import { ApiError, type ApiBackend, type ImageInput, type ListParams, type SearchParams } from './backend';
import { clearToken, getToken } from './token';
import { getMockImageUrl, mockBackend } from './mock';
import {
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
} from './schemas';

/**
 * Cliente HTTP del contrato v1 (.docs/backend/api.md) con el mismo patrón mock-first
 * del web: USE_MOCK (default) devuelve el backend en memoria; si no, fetch
 * real con Bearer token y validación Zod de cada respuesta.
 */

const BASE_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000/api/v1';
const USE_MOCK = (process.env.EXPO_PUBLIC_USE_MOCK ?? 'true') !== 'false';

// ---------- fetch + normalización de errores ----------

interface ApiErrorBody {
  detail?: unknown;
  code?: unknown;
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
    // sin cuerpo JSON → mensaje genérico
  }
  return new ApiError(response.status, code, message);
}

async function request<S extends z.ZodTypeAny>(
  path: string,
  schema: S,
  init?: RequestInit & { json?: unknown },
): Promise<z.infer<S>> {
  const token = await getToken();
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (token !== null) headers.Authorization = `Bearer ${token}`;
  let body = init?.body;
  if (init?.json !== undefined) {
    headers['Content-Type'] = 'application/json';
    body = JSON.stringify(init.json);
  }
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, { ...init, headers, body });
  } catch {
    throw new ApiError(0, 'NETWORK', 'No se pudo conectar con el servidor');
  }
  if (!response.ok) {
    if (response.status === 401) {
      await handleUnauthorized(path);
    }
    throw await readApiError(response);
  }
  const data: unknown =
    response.status === 204
      ? undefined
      : await readJson(response);
  const result = schema.safeParse(data);
  if (!result.success) {
    throw new ApiError(500, 'INTERNAL_ERROR', 'Respuesta del servidor inválida');
  }
  return result.data;
}

async function uploadMultipart<S extends z.ZodTypeAny>(
  path: string,
  image: ImageInput,
  schema: S,
): Promise<z.infer<S>> {
  const token = await getToken();
  const form = new FormData();
  form.append('image', {
    uri: image.uri,
    type: image.mimeType,
    name: image.fileName ?? 'upload.jpg',
  } as unknown as Blob);
  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: 'POST',
      headers: token !== null ? { Authorization: `Bearer ${token}` } : undefined,
      body: form,
    });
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

function withQuery(params: ListParams | SearchParams): string {
  const query = new URLSearchParams();
  if ('q' in params && params.q) query.set('q', params.q);
  if (params.limit !== undefined) query.set('limit', String(Math.trunc(params.limit)));
  if (params.cursor) query.set('cursor', params.cursor);
  const encoded = query.toString();
  return encoded ? `?${encoded}` : '';
}

// ---------- backend HTTP ----------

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
  getFeed(params: ListParams) {
    return request(`/feed${withQuery(params)}`, feedResponseSchema);
  },
  createPost(input) {
    return request('/posts', postResponseSchema, { method: 'POST', json: input });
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
    });
  },
  likePost(postId: string) {
    return request(`/posts/${encodeURIComponent(postId)}/like`, likeResponseSchema, { method: 'POST' });
  },
  unlikePost(postId: string) {
    return request(`/posts/${encodeURIComponent(postId)}/like`, z.void(), { method: 'DELETE' });
  },
  analyzeImage(image: ImageInput) {
    return uploadMultipart('/analysis', image, analysisResponseSchema);
  },
  uploadImage(image: ImageInput) {
    return uploadMultipart('/images', image, imageUploadResponseSchema);
  },
  getProduct(id: string) {
    return request(`/products/${encodeURIComponent(id)}`, productResponseSchema);
  },
  searchProducts(params: SearchParams) {
    return request(`/products${withQuery(params)}`, productsResponseSchema);
  },
};

/** Backend activo: mock (default) o HTTP real según EXPO_PUBLIC_USE_MOCK. */
export const api: ApiBackend = USE_MOCK ? mockBackend : httpBackend;

/** URL para renderizar una imagen: URI local del asset en mock, endpoint de imágenes en real. */
export function imageUrl(imageId: string): string | null {
  if (USE_MOCK) return getMockImageUrl(imageId);
  return `${BASE_URL}/images/${encodeURIComponent(imageId)}`;
}
