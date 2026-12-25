import { z } from 'zod';
import { ApiError, type ApiBackend, type ImageInput, type ListParams, type SearchParams } from './backend';
import { base64UrlDecode, base64UrlEncode } from './base64';
import { getToken } from './token';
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
import type {
  Analysis,
  Classification,
  Comment,
  Nutrition,
  Post,
  ProductDetail,
  ProductRef,
  User,
} from './schemas';

/**
 * Mock in-memory del contrato completo (.docs/backend/api.md). Misma interfaz y shapes
 * que el cliente HTTP real (y que el mock del web): toda respuesta se valida
 * con los schemas Zod.
 *
 * - No persiste entre reinicios (salvo el token en AsyncStorage, que queda
 *   huérfano → 401 limpio).
 * - Login: usuarios sembrados con contraseña demo; un email desconocido crea
 *   un usuario efímero para que la demo sea usable sin registro.
 * - Adaptaciones RN: token async desde AsyncStorage, base64url propio (Hermes
 *   no tiene btoa/atob) y las imágenes se referencian por URI local.
 */

const DEMO_PASSWORD = 'S3creta!2026';

// ---------- utilidades ----------

let idSeq = 0;
/** id estilo cuid2 (25 chars) para entidades creadas en runtime. */
function cuid(seed: string): string {
  idSeq += 1;
  return `c${seed}${String(idSeq)}`.padEnd(25, 'x').slice(0, 25);
}
/** id estilo cuid2 estable (para semillas). */
function stableId(seed: string): string {
  return `c${seed}`.padEnd(25, 'm').slice(0, 25);
}

function isoAgo(minutes: number): string {
  return new Date(Date.now() - minutes * 60_000).toISOString().replace(/\.\d{3}Z$/, 'Z');
}
function isoNow(): string {
  return new Date().toISOString().replace(/\.\d{3}Z$/, 'Z');
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
async function latency(min = 100, span = 250): Promise<void> {
  await sleep(min + Math.random() * span);
}

function parseRequest<S extends z.ZodTypeAny>(schema: S, input: unknown): z.infer<S> {
  const result = schema.safeParse(input);
  if (!result.success) {
    const message = result.error.issues[0]?.message ?? 'Datos inválidos';
    throw new ApiError(400, 'VALIDATION_ERROR', message);
  }
  return result.data;
}

// ---------- store ----------

const users = new Map<string, User>();
const registered = new Map<string, { user: User; password: string }>();

function seedUser(email: string, username: string, daysAgo: number, password = DEMO_PASSWORD): User {
  const user: User = {
    id: stableId(username),
    email,
    username,
    created_at: isoAgo(daysAgo * 24 * 60),
  };
  users.set(user.id, user);
  registered.set(email, { user, password });
  return user;
}

const ana = seedUser('ana@ejemplo.com', 'ana_fit', 32);
const luis = seedUser('luis@ejemplo.com', 'luis_run', 28);
const sara = seedUser('sara@ejemplo.com', 'sara_verde', 21);
const diego = seedUser('diego@ejemplo.com', 'diego_gym', 18);
const carla = seedUser('carla@ejemplo.com', 'carla_yoga', 12);

function ref(user: User): { id: string; username: string } {
  return { id: user.id, username: user.username };
}

// ---------- productos ----------

type SeedProduct = Omit<ProductDetail, 'brand' | 'fingerprint' | 'score' | 'classification' | 'nutrition'> & {
  brand: string;
  fingerprint: string;
  score: number;
  classification: Classification;
  nutrition: Nutrition;
};

const products: SeedProduct[] = [
  {
    id: stableId('barrita'),
    name: 'Barrita de cereal Crunchy',
    brand: 'NutriBar',
    fingerprint: 'sha256:9f3c1a7b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0',
    score: 28,
    classification: 'no_saludable',
    nutrition: {
      serving_size: '40 g',
      calories_kcal: 180,
      sugars_g: 8.2,
      added_sugars_g: 6.0,
      sodium_mg: 210,
      saturated_fat_g: 1.2,
      fiber_g: 2.0,
      protein_g: 3.5,
    },
    warnings: [
      {
        type: 'ingredient',
        code: 'JARABE_MAIZ_ALTA_FRUCTOSA',
        message: 'Contiene jarabe de maíz de alta fructosa (riesgoso).',
      },
      {
        type: 'nutrient',
        code: 'ADDED_SUGARS',
        message: 'Azúcares añadidos elevados: 6.0 g por porción (umbral saludable: 5 g).',
      },
      {
        type: 'nutrient',
        code: 'SODIUM',
        message: 'Sodio elevado: 210 mg por porción (umbral saludable: 120 mg).',
      },
    ],
    analysis_count: 3,
    created_at: isoAgo(60 * 24 * 12),
  },
  {
    id: stableId('yogur'),
    name: 'Yogur natural entero',
    brand: 'Lácteos del Valle',
    fingerprint: 'sha256:1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c',
    score: 85,
    classification: 'saludable',
    nutrition: {
      serving_size: '125 g',
      calories_kcal: 75,
      sugars_g: 5.2,
      added_sugars_g: 0,
      sodium_mg: 55,
      saturated_fat_g: 3.8,
      fiber_g: 0,
      protein_g: 4.3,
    },
    warnings: [],
    analysis_count: 2,
    created_at: isoAgo(60 * 24 * 9),
  },
  {
    id: stableId('isotoni'),
    name: 'Bebida isotónica ElectroMax',
    brand: 'MaxSport',
    fingerprint: 'sha256:2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d',
    score: 55,
    classification: 'moderado',
    nutrition: {
      serving_size: '500 ml',
      calories_kcal: 130,
      sugars_g: 21.0,
      added_sugars_g: 19.0,
      sodium_mg: 250,
      saturated_fat_g: 0,
      fiber_g: 0,
      protein_g: 0,
    },
    warnings: [
      {
        type: 'nutrient',
        code: 'ADDED_SUGARS',
        message: 'Azúcares añadidos elevados: 19.0 g por porción (umbral saludable: 5 g).',
      },
    ],
    analysis_count: 1,
    created_at: isoAgo(60 * 24 * 5),
  },
  {
    id: stableId('galleta'),
    name: 'Galletas de avena y miel',
    brand: 'Granola House',
    fingerprint: 'sha256:3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e',
    score: 62,
    classification: 'moderado',
    nutrition: {
      serving_size: '30 g',
      calories_kcal: 130,
      sugars_g: 6.0,
      added_sugars_g: 4.0,
      sodium_mg: 90,
      saturated_fat_g: 1.0,
      fiber_g: 1.5,
      protein_g: 2.0,
    },
    warnings: [
      {
        type: 'ingredient',
        code: 'ACEITE_PALMA',
        message: 'Contiene aceite de palma (moderado).',
      },
    ],
    analysis_count: 2,
    created_at: isoAgo(60 * 24 * 3),
  },
  {
    id: stableId('proteina'),
    name: 'Proteína en polvo vainilla',
    brand: 'PureProtein',
    fingerprint: 'sha256:4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f',
    score: 78,
    classification: 'saludable',
    nutrition: {
      serving_size: '30 g',
      calories_kcal: 115,
      sugars_g: 1.5,
      added_sugars_g: 0.8,
      sodium_mg: 120,
      saturated_fat_g: 0.8,
      fiber_g: 1.0,
      protein_g: 24.0,
    },
    warnings: [],
    analysis_count: 4,
    created_at: isoAgo(60 * 24 * 2),
  },
  {
    // Producto con nutrición parcialmente no declarada: ejercita los nulls
    // legítimos del contrato (nutritionSchema acepta null desde la revisión).
    id: stableId('snackb'),
    name: 'Snack de frutos rojos BerryBite',
    brand: 'Fruta&Go',
    fingerprint: 'sha256:5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d',
    score: 74,
    classification: 'saludable',
    nutrition: {
      serving_size: '30 g',
      calories_kcal: 112,
      sugars_g: 8.4,
      added_sugars_g: null, // no declarado por el fabricante
      sodium_mg: 60,
      saturated_fat_g: 0.9,
      fiber_g: null, // no declarado por el fabricante
      protein_g: 1.2,
    },
    warnings: [],
    analysis_count: 1,
    created_at: isoAgo(60 * 24 * 1),
  },
];

function productRef(detail: ProductDetail): ProductRef {
  return {
    id: detail.id,
    name: detail.name,
    brand: detail.brand,
    score: detail.score,
    classification: detail.classification,
  };
}

// ---------- análisis de ejemplo (POST /analysis) ----------

const demoAnalyses: Analysis[] = [
  {
    fingerprint: products[0].fingerprint,
    product: { id: products[0].id, name: products[0].name, brand: products[0].brand },
    ingredients: [
      {
        name: 'jarabe de maíz de alta fructosa',
        matched: true,
        harm_score: 85,
        category: 'riesgoso',
        description: 'Azúcar añadido ultraprocesado ligado a resistencia a la insulina.',
      },
      {
        name: 'azúcar',
        matched: true,
        harm_score: 70,
        category: 'riesgoso',
        description: 'Azúcar añadida: aporta calorías vacías sin nutrientes.',
      },
      {
        name: 'harina de trigo integral',
        matched: false,
        harm_score: null,
        category: null,
        description: null,
      },
      {
        name: 'aceite vegetal (palma)',
        matched: true,
        harm_score: 60,
        category: 'moderado',
        description: 'Alta en grasas saturadas; frecuente en ultraprocesados.',
      },
      {
        name: 'sal',
        matched: true,
        harm_score: 40,
        category: 'moderado',
        description: 'Aporta sodio; en exceso eleva la presión arterial.',
      },
    ],
    nutrition: products[0].nutrition,
    score: products[0].score,
    classification: products[0].classification,
    warnings: products[0].warnings,
  },
  {
    fingerprint: products[1].fingerprint,
    product: { id: products[1].id, name: products[1].name, brand: products[1].brand },
    ingredients: [
      { name: 'leche entera', matched: false, harm_score: null, category: null, description: null },
      { name: 'leche en polvo', matched: false, harm_score: null, category: null, description: null },
      { name: 'cultivos lácticos', matched: false, harm_score: null, category: null, description: null },
    ],
    nutrition: products[1].nutrition,
    score: products[1].score,
    classification: products[1].classification,
    warnings: products[1].warnings,
  },
  {
    fingerprint: products[2].fingerprint,
    product: { id: products[2].id, name: products[2].name, brand: products[2].brand },
    ingredients: [
      { name: 'agua carbonatada', matched: false, harm_score: null, category: null, description: null },
      {
        name: 'azúcar',
        matched: true,
        harm_score: 70,
        category: 'riesgoso',
        description: 'Azúcar añadida en bebidas: la forma más rápida de exceder el límite diario.',
      },
      {
        name: 'citrato de sodio',
        matched: true,
        harm_score: 35,
        category: 'moderado',
        description: 'Regulador de acidez; aceptable en cantidades moderadas.',
      },
      {
        name: 'colorante E-129',
        matched: true,
        harm_score: 75,
        category: 'riesgoso',
        description: 'Colorante artificial asociado a hiperactividad en niños.',
      },
    ],
    nutrition: products[2].nutrition,
    score: products[2].score,
    classification: products[2].classification,
    warnings: products[2].warnings,
  },
  {
    // Análisis con nutrición parcialmente null: misma forma que devuelve el
    // análisis real (FakeGemini incluido) tras aceptar nulls en nutritionSchema.
    fingerprint: products[5].fingerprint,
    product: { id: products[5].id, name: products[5].name, brand: products[5].brand },
    ingredients: [
      { name: 'arándanos deshidratados', matched: false, harm_score: null, category: null, description: null },
      {
        name: 'azúcar',
        matched: true,
        harm_score: 70,
        category: 'riesgoso',
        description: 'Azúcar añadida en fruta deshidratada: fácil de exceder por porción.',
      },
    ],
    nutrition: products[5].nutrition,
    score: products[5].score,
    classification: products[5].classification,
    warnings: products[5].warnings,
  },
];

// ---------- posts y comentarios (feed DESC: índice 0 = más reciente) ----------

const IMG_A = stableId('imga');
const IMG_B = stableId('imgb');
const IMG_C = stableId('imgc');
const imageIds = new Set<string>([IMG_A, IMG_B, IMG_C]);
const imageUris = new Map<string, string>(); // URI local de imágenes subidas en esta sesión

const posts: Post[] = [
  {
    id: stableId('post01'),
    user: ref(ana),
    content: 'Mi colación de hoy 👀 ¿le darían un buen score?',
    image_id: IMG_A,
    product: productRef(products[0]),
    post_type: 'discovery',
    comments_count: 2,
    likes_count: 13,
    liked_by_me: true,
    created_at: isoAgo(5),
  },
  {
    id: stableId('post02'),
    user: ref(sara),
    content: 'Desayuno cargado de proteína 🥣 el análisis de esta proteína dio 78.',
    image_id: null,
    product: productRef(products[4]),
    post_type: 'discovery',
    comments_count: 1,
    likes_count: 42,
    liked_by_me: false,
    created_at: isoAgo(38),
  },
  {
    id: stableId('post03'),
    user: ref(diego),
    content: 'Día de pierna 🦵 El score de la barrita que comía "de recompensa" me abrió los ojos.',
    image_id: null,
    product: null,
    post_type: 'discovery',
    comments_count: 0,
    likes_count: 8,
    liked_by_me: false,
    created_at: isoAgo(95),
  },
  {
    id: stableId('post04'),
    user: ref(luis),
    content: 'Electrolitos para el trail de mañana 🏃‍♂️',
    image_id: IMG_B,
    product: productRef(products[2]),
    post_type: 'discovery',
    comments_count: 1,
    likes_count: 21,
    liked_by_me: false,
    created_at: isoAgo(150),
  },
  {
    id: stableId('post05'),
    user: ref(carla),
    content: 'Post-yoga: yogur natural con frutos rojos. Score 85 ✨',
    image_id: null,
    product: productRef(products[1]),
    post_type: 'discovery',
    comments_count: 2,
    likes_count: 30,
    liked_by_me: false,
    created_at: isoAgo(260),
  },
  {
    id: stableId('post06'),
    user: ref(ana),
    content: 'Galletas de avena "saludables"... el score dice otra cosa 🍪',
    image_id: null,
    product: productRef(products[3]),
    post_type: 'discovery',
    comments_count: 1,
    likes_count: 17,
    liked_by_me: false,
    created_at: isoAgo(420),
  },
  {
    id: stableId('post07'),
    user: ref(diego),
    content: 'Nuevo suplemento escaneado: 78/100. Aprobado 💪',
    image_id: IMG_C,
    product: productRef(products[4]),
    post_type: 'discovery',
    comments_count: 0,
    likes_count: 12,
    liked_by_me: false,
    created_at: isoAgo(700),
  },
  {
    id: stableId('post08'),
    user: ref(sara),
    content: 'Truco: si no puedes pronunciar los ingredientes, probablemente no deberías comerlos 🧐',
    image_id: null,
    product: null,
    post_type: 'discovery',
    comments_count: 2,
    likes_count: 55,
    liked_by_me: false,
    created_at: isoAgo(1200),
  },
  {
    id: stableId('post09'),
    user: ref(luis),
    content: 'Semana 4 sin ultraprocesados. Se puede 💪',
    image_id: null,
    product: null,
    post_type: 'discovery',
    comments_count: 1,
    likes_count: 34,
    liked_by_me: false,
    created_at: isoAgo(2100),
  },
  {
    id: stableId('post10'),
    user: ref(carla),
    content: 'Analicé la misma barrita desde otro ángulo y obtuvo el mismo score. Determinista como prometieron 😄',
    image_id: null,
    product: productRef(products[0]),
    post_type: 'discovery',
    comments_count: 0,
    likes_count: 9,
    liked_by_me: false,
    created_at: isoAgo(3000),
  },
  {
    // Post solo-imagen: content null es válido (contrato v1) y ejercita el
    // render de PostCard sin texto.
    id: stableId('post11'),
    user: ref(diego),
    content: null,
    image_id: IMG_A,
    product: null,
    post_type: 'discovery',
    comments_count: 0,
    likes_count: 3,
    liked_by_me: false,
    created_at: isoAgo(3300),
  },
];

// comentarios por post, índice 0 = más reciente (keyset created_at DESC)
const commentsByPost = new Map<string, Comment[]>();
function seedComment(postId: string, user: User, content: string, minutesAgo: number): void {
  const list = commentsByPost.get(postId) ?? [];
  list.push({
    id: stableId(`cmt${postId}${minutesAgo}`),
    post_id: postId,
    user: ref(user),
    content,
    created_at: isoAgo(minutesAgo),
  });
  commentsByPost.set(postId, list);
}
seedComment(stableId('post01'), luis, '¿Qué score le dio?', 4);
seedComment(stableId('post01'), sara, 'Yo le daría 30 😅', 2);
seedComment(stableId('post02'), diego, '¿Cuántos gramos de proteína por scoop?', 30);
seedComment(stableId('post04'), carla, '¿No es mucha azúcar para un trail corto?', 140);
seedComment(stableId('post05'), ana, 'Mi combinación favorita 🙌', 240);
seedComment(stableId('post05'), diego, '¿Qué marca de yogur usas?', 200);
seedComment(stableId('post06'), luis, '62 no está mal, pero yo las evitaría en cutting.', 400);
seedComment(stableId('post08'), carla, 'Anotado en la nevera 📝', 1100);
seedComment(stableId('post08'), ana, 'La regla de oro 🙌', 900);
seedComment(stableId('post09'), diego, '¡Vamos! La constancia gana.', 2000);

const likedByMe = new Set<string>([stableId('post01')]);

// ---------- paginación keyset (cursor opaco base64url) ----------

interface CursorPayload {
  created_at: string;
  id: string;
}

function encodeCursor(item: CursorPayload): string {
  return base64UrlEncode(JSON.stringify({ created_at: item.created_at, id: item.id }));
}

function decodeCursor(cursor: string): CursorPayload {
  try {
    const parsed: unknown = JSON.parse(base64UrlDecode(cursor));
    if (typeof parsed === 'object' && parsed !== null && 'created_at' in parsed && 'id' in parsed) {
      const record = parsed as Record<string, unknown>;
      if (typeof record.created_at === 'string' && typeof record.id === 'string') {
        return { created_at: record.created_at, id: record.id };
      }
    }
  } catch {
    // cursor corrupto → 400 abajo
  }
  throw new ApiError(400, 'VALIDATION_ERROR', 'Cursor inválido');
}

function paginate<T extends CursorPayload>(
  items: readonly T[],
  params: ListParams,
): { page: T[]; next_cursor: string | null } {
  const limit = Math.min(Math.max(Math.trunc(params.limit ?? 20), 1), 50);
  let start = 0;
  if (params.cursor) {
    const cursor = decodeCursor(params.cursor);
    const index = items.findIndex((item) => item.created_at === cursor.created_at && item.id === cursor.id);
    if (index === -1) throw new ApiError(400, 'VALIDATION_ERROR', 'Cursor inválido');
    start = index + 1;
  }
  const page = items.slice(start, start + limit);
  const nextItem = items[start + limit];
  return { page, next_cursor: nextItem ? encodeCursor(nextItem) : null };
}

// ---------- auth del mock ----------

function encodeToken(userId: string): string {
  return base64UrlEncode(JSON.stringify({ sub: userId }));
}

function decodeToken(token: string): string | null {
  try {
    const parsed: unknown = JSON.parse(base64UrlDecode(token));
    if (typeof parsed === 'object' && parsed !== null && 'sub' in parsed) {
      const sub = (parsed as Record<string, unknown>).sub;
      if (typeof sub === 'string') return sub;
    }
  } catch {
    // token corrupto → 401 abajo
  }
  return null;
}

async function requireMe(): Promise<User> {
  const token = await getToken();
  const userId = token === null ? null : decodeToken(token);
  const user = userId === null ? undefined : users.get(userId);
  if (!user) throw new ApiError(401, 'UNAUTHORIZED', 'Token inválido o expirado');
  return user;
}

function usernameTaken(username: string): boolean {
  for (const user of users.values()) {
    if (user.username === username) return true;
  }
  return false;
}

function sanitizeUsername(email: string): string {
  const raw = email.split('@')[0]?.toLowerCase().replace(/[^a-z0-9_]/g, '') ?? 'user';
  return raw.length >= 3 ? raw.slice(0, 20) : `${raw}_fit`.slice(0, 20);
}

// ---------- hash de imagen (selección determinista del análisis demo) ----------

/** FNV-1a sobre la URI del asset: misma foto → mismo análisis (cache del mock). */
async function hashImage(image: ImageInput): Promise<number> {
  let hash = 2166136261;
  for (let i = 0; i < image.uri.length; i += 1) {
    hash ^= image.uri.charCodeAt(i);
    hash = Math.imul(hash, 16777619) >>> 0;
  }
  return hash >>> 0;
}

const analysisCache = new Map<number, number>(); // hash imagen → índice de demoAnalyses

// ---------- implementación del backend ----------

export const mockBackend: ApiBackend = {
  async register(input) {
    await latency();
    const data = parseRequest(registerRequestSchema, input);
    if (registered.has(data.email)) {
      throw new ApiError(409, 'ALREADY_EXISTS', 'Ese email ya está registrado');
    }
    if (usernameTaken(data.username)) {
      throw new ApiError(409, 'ALREADY_EXISTS', 'Ese username ya está tomado');
    }
    const user: User = {
      id: cuid('user'),
      email: data.email,
      username: data.username,
      created_at: isoNow(),
    };
    users.set(user.id, user);
    registered.set(data.email, { user, password: data.password });
    return authResponseSchema.parse({ user, token: encodeToken(user.id) });
  },

  async login(input) {
    await latency();
    const data = parseRequest(loginRequestSchema, input);
    const record = registered.get(data.email);
    if (record) {
      if (record.password !== data.password) {
        throw new ApiError(401, 'UNAUTHORIZED', 'Credenciales incorrectas');
      }
      return authResponseSchema.parse({ user: record.user, token: encodeToken(record.user.id) });
    }
    // Modo demo: credenciales nuevas crean un usuario efímero.
    const user: User = {
      id: cuid('demo'),
      email: data.email,
      username: sanitizeUsername(data.email),
      created_at: isoNow(),
    };
    users.set(user.id, user);
    return authResponseSchema.parse({ user, token: encodeToken(user.id) });
  },

  async getMe() {
    await latency(50, 100);
    return meResponseSchema.parse({ user: await requireMe() });
  },

  async getFeed(params: ListParams) {
    await latency();
    await requireMe();
    const { page, next_cursor } = paginate(posts, params);
    return feedResponseSchema.parse({ posts: page, next_cursor });
  },

  async createPost(input) {
    await latency();
    const me = await requireMe();
    const data = parseRequest(createPostRequestSchema, input);
    let product: ProductRef | null = null;
    if (data.product_id) {
      const detail = products.find((item) => item.id === data.product_id);
      if (!detail) throw new ApiError(404, 'NOT_FOUND', 'El producto no existe');
      product = productRef(detail);
    }
    if (data.image_id && !imageIds.has(data.image_id)) {
      throw new ApiError(404, 'NOT_FOUND', 'La imagen no existe');
    }
    const post: Post = {
      id: cuid('post'),
      user: ref(me),
      content: data.content ?? null,
      image_id: data.image_id ?? null,
      product,
      post_type: data.post_type ?? 'discovery',
      comments_count: 0,
      likes_count: 0,
      liked_by_me: false,
      created_at: isoNow(),
    };
    posts.unshift(post);
    return postResponseSchema.parse({ post });
  },

  async getPost(id: string) {
    await latency();
    await requireMe();
    const post = posts.find((item) => item.id === id);
    if (!post) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    return postResponseSchema.parse({ post });
  },

  async deletePost(id: string) {
    await latency();
    const me = await requireMe();
    const index = posts.findIndex((item) => item.id === id);
    if (index === -1) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    if (posts[index].user.id !== me.id) throw new ApiError(403, 'FORBIDDEN', 'Solo el autor puede borrar el post');
    posts.splice(index, 1);
    commentsByPost.delete(id);
  },

  async getComments(postId: string, params: ListParams) {
    await latency();
    await requireMe();
    if (!posts.some((item) => item.id === postId)) {
      throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    }
    const list = commentsByPost.get(postId) ?? [];
    const { page, next_cursor } = paginate(list, params);
    return commentsResponseSchema.parse({ comments: page, next_cursor });
  },

  async createComment(postId: string, input) {
    await latency();
    const me = await requireMe();
    const data = parseRequest(createCommentRequestSchema, input);
    const post = posts.find((item) => item.id === postId);
    if (!post) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    const comment: Comment = {
      id: cuid('cmt'),
      post_id: postId,
      user: ref(me),
      content: data.content,
      created_at: isoNow(),
    };
    const list = commentsByPost.get(postId) ?? [];
    list.unshift(comment); // DESC: el más reciente va primero
    commentsByPost.set(postId, list);
    post.comments_count += 1;
    return commentResponseSchema.parse({ comment });
  },

  async likePost(postId: string) {
    await latency(50, 150);
    await requireMe();
    const post = posts.find((item) => item.id === postId);
    if (!post) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    if (!likedByMe.has(postId)) {
      likedByMe.add(postId);
      post.likes_count += 1;
    }
    return likeResponseSchema.parse({
      post_id: post.id,
      likes_count: post.likes_count,
      liked_by_me: true,
    });
  },

  async unlikePost(postId: string) {
    await latency(50, 150);
    await requireMe();
    const post = posts.find((item) => item.id === postId);
    if (!post) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    if (likedByMe.delete(postId)) {
      post.likes_count = Math.max(0, post.likes_count - 1);
    }
  },

  async analyzeImage(image: ImageInput) {
    await latency(900, 900);
    await requireMe();
    const hash = await hashImage(image);
    const cachedIndex = analysisCache.get(hash);
    const index = cachedIndex ?? hash % demoAnalyses.length;
    analysisCache.set(hash, index);
    return analysisResponseSchema.parse({
      analysis: demoAnalyses[index],
      cached: cachedIndex !== undefined,
    });
  },

  async uploadImage(image: ImageInput) {
    await latency();
    await requireMe();
    const id = cuid('image');
    imageIds.add(id);
    imageUris.set(id, image.uri);
    return imageUploadResponseSchema.parse({ image_id: id, url: `/api/v1/images/${id}` });
  },

  async getProduct(id: string) {
    await latency();
    await requireMe();
    const detail = products.find((item) => item.id === id);
    if (!detail) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
    return productResponseSchema.parse({ product: detail });
  },

  async searchProducts(params: SearchParams) {
    await latency();
    await requireMe();
    const q = (params.q ?? '').trim().toLowerCase();
    const filtered = q
      ? products.filter((item) => `${item.name} ${item.brand ?? ''}`.toLowerCase().includes(q))
      : products;
    const { page, next_cursor } = paginate(filtered, params);
    return productsResponseSchema.parse({ products: page.map(productRef), next_cursor });
  },
};

/** URI de imagen para <Image>: URI local del asset en mock, endpoint de imágenes en real. */
export function getMockImageUrl(imageId: string): string | null {
  return imageUris.get(imageId) ?? null;
}
