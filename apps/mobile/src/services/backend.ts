import { ZodError } from 'zod';
import type {
  AlternativesResponse,
  AnalysisJob,
  AnalysisResponse,
  AuthResponse,
  CommentResponse,
  CommentsResponse,
  ConfirmVisualMatchRequest,
  CreateCommentRequest,
  CreatePostRequest,
  FeedResponse,
  ImageUploadResponse,
  LikeResponse,
  LoginRequest,
  MeResponse,
  PostResponse,
  PostType,
  ProductResponse,
  ProductsResponse,
  RegisterRequest,
  VerificationSummary,
  VerifyProductRequest,
} from './schemas';

export interface ImageInput {
  uri: string;
  mimeType: string;
  fileName?: string;
  width?: number;
  height?: number;
}

export interface AnalyzeImageOptions {
  barcode?: string;
  forceOcr?: boolean;
  ocrText?: string;
}

export interface ConfirmVisualMatchResponse {
  job: AnalysisJob;
  analysis?: AnalysisResponse | null;
}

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
  if (error instanceof ZodError) {
    console.error('[schema-validation]', error.issues);
    return 'La respuesta del servidor no tiene el formato esperado. Inténtalo de nuevo.';
  }
  if (error instanceof TypeError) {
    return 'No se pudo conectar con el servidor. Verifica tu conexión.';
  }
  if (error instanceof Error) {
    const trimmed = error.message.trim();
    if (!trimmed || trimmed.startsWith('[') || trimmed.startsWith('{')) {
      return 'Ocurrió un error inesperado. Inténtalo de nuevo.';
    }
    return error.message;
  }
  return 'Ocurrió un error inesperado. Inténtalo de nuevo.';
}

export interface ListParams {
  cursor?: string;
  limit?: number;
}

export interface FeedParams extends ListParams {
  post_type?: PostType;
}

export interface SearchParams extends ListParams {
  q?: string;
}

export interface ApiBackend {
  register(input: RegisterRequest): Promise<AuthResponse>;
  login(input: LoginRequest): Promise<AuthResponse>;
  getMe(): Promise<MeResponse>;
  getFeed(params: FeedParams): Promise<FeedResponse>;
  createPost(input: CreatePostRequest): Promise<PostResponse>;
  getPost(id: string): Promise<PostResponse>;
  deletePost(id: string): Promise<void>;
  getComments(postId: string, params: ListParams): Promise<CommentsResponse>;
  createComment(postId: string, input: CreateCommentRequest): Promise<CommentResponse>;
  likePost(postId: string): Promise<LikeResponse>;
  unlikePost(postId: string): Promise<void>;
  analyzeImage(image: ImageInput, options?: AnalyzeImageOptions): Promise<AnalysisResponse>;
  confirmVisualMatch(jobId: string, input: ConfirmVisualMatchRequest): Promise<ConfirmVisualMatchResponse>;
  uploadImage(image: ImageInput): Promise<ImageUploadResponse>;
  getProduct(id: string): Promise<ProductResponse>;
  verifyProduct(productId: string, input: VerifyProductRequest): Promise<VerificationSummary>;
  getProductAlternatives(productId: string, limit?: number): Promise<AlternativesResponse>;
  searchProducts(params: SearchParams): Promise<ProductsResponse>;
}
