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
  if (error instanceof Error) return error.message;
  return 'Ocurrió un error inesperado';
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
