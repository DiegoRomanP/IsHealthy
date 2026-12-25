import { z, type ZodType, type ZodTypeDef } from 'zod';
import { ApiError, type ApiBackend, type ListParams, type SearchParams } from './backend';
import { clearToken, getToken } from './token';
import { mockBackend, getMockImageUrl } from './mock';
import {
  analysisResponseSchema,
  authResponseSchema,
  commentResponseSchema,
  commentsResponseSchema,
  createCommentRequestSchema,
  createPostRequestSchema,
  feedResponseSchema,
  imageUploadResponseSchema,
  likeResponseSchema,
  loginRequestSchema,
  meResponseSchema,
  postResponseSchema,
  productResponseSchema,
  productsResponseSchema,
  registerRequestSchema,
} from './schemas';

/**
 * Cliente HTTP tipado contra /api/v1 (.docs/backend/api.md) + selector mock/real.
 *
 * - baseURL desde VITE_API_URL (default http://localhost:8000/api/v1).
 * - Token Bearer desde localStorage (services/token).
 * - Todo error se normaliza a ApiError con {detail, code}.
 * - Con VITE_USE_MOCK !== 'false' (default) delega al mock in-memory
 *   con la MISMA interfaz y los mismos shapes.
 */

const BASE_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1';

/** Mock por defecto: la app corre sin backend. Desactivar con VITE_USE_MOCK=false. */
const USE_MOCK = import.meta.env.VITE_USE_MOCK !== 'false';

export const IS_MOCK = USE_MOCK;

// ---------- núcleo fetch ----------

interface RequestOptions {
  method?: string;
  body?: unknown;
  formData?: FormData;
}

/**
 * Interceptor global de 401: limpia la sesión y redirige a /login una sola vez.
 * Excluye login/register (un 401 ahí son credenciales incorrectas) y evita
 * redirigir si ya estamos en /login (sin bucles).
 */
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
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = getToken();
  if (token !== null) headers.Authorization = `Bearer ${token}`;
  if (init.body !== undefined) headers['Content-Type'] = 'application/json';

  let response: Response;
  try {
    response = await fetch(`${BASE_URL}${path}`, {
      method: init.method ?? 'GET',
      headers,
      body: init.formData ?? (init.body === undefined ? undefined : JSON.stringify(init.body)),
    });
  } catch {
    throw new ApiError(0, 'NETWORK_ERROR', 'No se pudo conectar con el servidor');
  }

  // 204 No Content (DELETE post/like): sin cuerpo que parsear.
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

// ---------- implementación HTTP ----------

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

  async getFeed(params: ListParams) {
    return request(withQuery('/feed', params), feedResponseSchema);
  },

  async createPost(input) {
    return request('/posts', postResponseSchema, {
      method: 'POST',
      body: createPostRequestSchema.parse(input),
    });
  },

  async getPost(id: string) {
    return request(`/posts/${encodeURIComponent(id)}`, postResponseSchema);
  },

  async deletePost(id: string) {
    await request<void>(`/posts/${encodeURIComponent(id)}`, z.void(), { method: 'DELETE' });
  },

  async getComments(postId: string, params: ListParams) {
    return request(withQuery(`/posts/${encodeURIComponent(postId)}/comments`, params), commentsResponseSchema);
  },

  async createComment(postId: string, input) {
    return request(`/posts/${encodeURIComponent(postId)}/comments`, commentResponseSchema, {
      method: 'POST',
      body: createCommentRequestSchema.parse(input),
    });
  },

  async likePost(postId: string) {
    return request(`/posts/${encodeURIComponent(postId)}/like`, likeResponseSchema, { method: 'POST' });
  },

  async unlikePost(postId: string) {
    await request<void>(`/posts/${encodeURIComponent(postId)}/like`, z.void(), { method: 'DELETE' });
  },

  async analyzeImage(image: Blob) {
    const formData = new FormData();
    formData.append('image', image, 'photo.webp');
    return request('/analysis', analysisResponseSchema, { method: 'POST', formData });
  },

  async uploadImage(image: Blob) {
    const formData = new FormData();
    formData.append('image', image, 'photo.webp');
    return request('/images', imageUploadResponseSchema, { method: 'POST', formData });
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
};

/** Backend activo: mock in-memory o HTTP real. */
export const api: ApiBackend = USE_MOCK ? mockBackend : httpBackend;

/** URL para <img>: mock → objectURL; real → endpoint de imágenes. */
export function getImageUrl(imageId: string): string | null {
  return USE_MOCK ? getMockImageUrl(imageId) : `${BASE_URL}/images/${encodeURIComponent(imageId)}`;
}
