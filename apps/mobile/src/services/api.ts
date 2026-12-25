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
const USE_MOCK = (process.env.EXPO_PUBLIC_USE_MOCK ?? 'true') !== 'false';

const confirmVisualMatchResponseSchema = z.object({
  job: analysisJobSchema,
  analysis: analysisResponseSchema.nullable().optional(),
});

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
    return new ApiError(response.status, code, message);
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
  const data: unknown = response.status === 204 ? undefined : await readJson(response);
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
  fields?: Record<string, string>,
): Promise<z.infer<S>> {
  const token = await getToken();
  const form = new FormData();
  form.append('image', {
    uri: image.uri,
    type: image.mimeType,
    name: image.fileName ?? 'upload.jpg',
  } as unknown as Blob);
  if (fields) {
    for (const [key, value] of Object.entries(fields)) {
      form.append(key, value);
    }
  }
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
  analyzeImage(image: ImageInput, options?: AnalyzeImageOptions) {
    const fields: Record<string, string> = {};
    const trimmedBarcode = options?.barcode?.trim();
    if (trimmedBarcode) fields.barcode = trimmedBarcode;
    if (options?.forceOcr) fields.force_ocr = 'true';
    return uploadMultipart('/analysis', image, analysisResponseSchema, fields);
  },
  confirmVisualMatch(jobId, input) {
    return request(`/analysis/jobs/${encodeURIComponent(jobId)}/confirm`, confirmVisualMatchResponseSchema, {
      method: 'POST',
      json: input,
    });
  },
  uploadImage(image: ImageInput) {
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

export function imageUrl(imageId: string): string | null {
  if (USE_MOCK) return getMockImageUrl(imageId);
  return `${BASE_URL}/images/${encodeURIComponent(imageId)}`;
}
