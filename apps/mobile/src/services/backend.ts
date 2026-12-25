import type {
  AnalysisResponse,
  AuthResponse,
  CommentsResponse,
  CommentResponse,
  CreateCommentRequest,
  CreatePostRequest,
  FeedResponse,
  ImageUploadResponse,
  LikeResponse,
  LoginRequest,
  MeResponse,
  PostResponse,
  ProductResponse,
  ProductsResponse,
  RegisterRequest,
} from './schemas';

/**
 * Imagen lista para subir: URI local del asset (expo-image-picker /
 * expo-camera) + mime. El web usa Blob; en RN el FormData nativo acepta
 * `{ uri, name, type }` — el backend recibe el mismo multipart 'image'.
 * width/height (opcional, del asset o del resultado de compresión) permiten
 * redimensionar antes de subir sin releer el archivo.
 */
export interface ImageInput {
  uri: string;
  mimeType: string;
  fileName?: string;
  width?: number;
  height?: number;
}

/** Error del contrato: cualquier endpoint responde `{ detail, code }`. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string | null,
    message: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return 'Ocurrió un error inesperado';
}

export interface ListParams {
  cursor?: string;
  limit?: number;
}

export interface SearchParams extends ListParams {
  q?: string;
}

/**
 * Interfaz única del backend: la implementan el cliente HTTP real (api.ts) y
 * el mock in-memory (mock.ts) con las MISMAS shapes de .docs/backend/api.md.
 */
export interface ApiBackend {
  register(input: RegisterRequest): Promise<AuthResponse>;
  login(input: LoginRequest): Promise<AuthResponse>;
  getMe(): Promise<MeResponse>;
  getFeed(params: ListParams): Promise<FeedResponse>;
  createPost(input: CreatePostRequest): Promise<PostResponse>;
  getPost(id: string): Promise<PostResponse>;
  deletePost(id: string): Promise<void>;
  getComments(postId: string, params: ListParams): Promise<CommentsResponse>;
  createComment(postId: string, input: CreateCommentRequest): Promise<CommentResponse>;
  likePost(postId: string): Promise<LikeResponse>;
  unlikePost(postId: string): Promise<void>;
  analyzeImage(image: ImageInput): Promise<AnalysisResponse>;
  uploadImage(image: ImageInput): Promise<ImageUploadResponse>;
  getProduct(id: string): Promise<ProductResponse>;
  searchProducts(params: SearchParams): Promise<ProductsResponse>;
}
