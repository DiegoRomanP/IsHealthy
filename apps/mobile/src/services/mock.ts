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
import { base64UrlDecode, base64UrlEncode } from './base64';
import { getToken } from './token';
import {
  DEFAULT_RECOGNITION_DISCLAIMER,
  alternativesResponseSchema,
  analysisJobSchema,
  analysisResponseSchema,
  authResponseSchema,
  commentResponseSchema,
  commentsResponseSchema,
  confirmVisualMatchRequestSchema,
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
  verificationSummarySchema,
  verifyProductRequestSchema,
} from './schemas';
import type {
  Analysis,
  AnalysisJob,
  Classification,
  Comment,
  Nutrition,
  Post,
  ProductDetail,
  ProductRef,
  User,
  VerificationStatus,
  VerificationVerdict,
  VisualCandidate,
} from './schemas';

const DEMO_PASSWORD = 'S3creta!2026';

let idSeq = 0;

function cuid(seed: string): string {
  idSeq += 1;
  return `c${seed}${String(idSeq)}`.padEnd(25, 'x').slice(0, 25);
}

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

type SeedProduct = Omit<
  ProductDetail,
  'brand' | 'fingerprint' | 'score' | 'classification' | 'nutrition'
> & {
  brand: string;
  fingerprint: string;
  score: number;
  classification: Classification;
  nutrition: Nutrition;
};

const products: SeedProduct[] = [
  {
    id: stableId('arrozprem'),
    name: 'Arroz Integral Premium',
    brand: 'Molino Dorado',
    fingerprint: 'sha256:aa11bb22cc33dd44ee55ff6600112233445566778899aabbccddeeff00112233',
    score: 36,
    classification: 'no_saludable',
    barcode: '7790123456789',
    category: 'cereales',
    nova_group: 4,
    front_claims: ['100% integral', 'Fuente de fibra'],
    claim_alerts: [
      {
        code: 'MISLEADING_WHOLE_GRAIN',
        severity: 'high',
        claim_detected: '100% integral',
        evidence: ['harina refinada', 'maltodextrina', 'jarabe de glucosa'],
        explanation:
          'Declara ser integral en el frente, pero su ingrediente principal es harina refinada con azúcares añadidos.',
      },
    ],
    verification_status: 'disputed',
    nutrition: {
      serving_size: '50 g',
      calories_kcal: 195,
      sugars_g: 6.8,
      added_sugars_g: 5.5,
      sodium_mg: 260,
      saturated_fat_g: 1.4,
      fiber_g: 1.8,
      protein_g: 3.1,
    },
    warnings: [
      {
        type: 'claim',
        code: 'MISLEADING_WHOLE_GRAIN',
        message: 'Alerta: etiqueta "100% integral" contradice la lista de ingredientes.',
      },
      {
        type: 'nutrient',
        code: 'ADDED_SUGARS',
        message: 'Azúcares añadidos elevados: 5.5 g por porción (umbral saludable: 5 g).',
      },
    ],
    analysis_count: 9,
    created_at: isoAgo(60 * 24 * 6),
  },
  {
    id: stableId('arrozorg'),
    name: 'Arroz Integral Orgánico 100%',
    brand: 'Tierra Noble',
    fingerprint: 'sha256:bb22cc33dd44ee55ff6600112233445566778899aabbccddeeff001122334455',
    score: 91,
    classification: 'saludable',
    barcode: '7790987654321',
    category: 'cereales',
    nova_group: 1,
    front_claims: ['Grano entero', 'Sin aditivos'],
    claim_alerts: [],
    verification_status: 'community_verified',
    nutrition: {
      serving_size: '50 g',
      calories_kcal: 175,
      sugars_g: 0.4,
      added_sugars_g: 0,
      sodium_mg: 5,
      saturated_fat_g: 0.3,
      fiber_g: 3.8,
      protein_g: 4.1,
    },
    warnings: [],
    analysis_count: 14,
    created_at: isoAgo(60 * 24 * 10),
  },
  {
    id: stableId('barrita'),
    name: 'Barrita de cereal Crunchy',
    brand: 'NutriBar',
    fingerprint: 'sha256:9f3c1a7b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0',
    score: 28,
    classification: 'no_saludable',
    barcode: '7790555111222',
    category: 'snacks',
    nova_group: 4,
    front_claims: ['Energía natural'],
    claim_alerts: [
      {
        code: 'HIDDEN_SUGAR',
        severity: 'high',
        claim_detected: 'Energía natural',
        evidence: ['jarabe de maíz de alta fructosa', 'azúcar'],
        explanation:
          'Promete energía natural pero contiene jarabe de maíz de alta fructosa entre sus primeros ingredientes.',
      },
    ],
    verification_status: 'community_verified',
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
    barcode: '7790333444555',
    category: 'lacteos',
    nova_group: 1,
    front_claims: ['Sin azúcar añadida'],
    claim_alerts: [],
    verification_status: 'community_verified',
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
    barcode: '7790777888999',
    category: 'bebidas',
    nova_group: 4,
    front_claims: ['Hidratación pro'],
    claim_alerts: [],
    verification_status: 'unverified',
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
    barcode: '7790222333444',
    category: 'cereales',
    nova_group: 3,
    front_claims: ['Con avena'],
    claim_alerts: [],
    verification_status: 'unverified',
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
    barcode: '7790666777888',
    category: 'suplementos',
    nova_group: 3,
    front_claims: ['24g proteína'],
    claim_alerts: [],
    verification_status: 'community_verified',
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
    id: stableId('snackb'),
    name: 'Snack de frutos rojos BerryBite',
    brand: 'Fruta&Go',
    fingerprint: 'sha256:5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d',
    score: 74,
    classification: 'saludable',
    barcode: '7790111222333',
    category: 'snacks',
    nova_group: 2,
    front_claims: ['Fruta real'],
    claim_alerts: [],
    verification_status: 'unverified',
    nutrition: {
      serving_size: '30 g',
      calories_kcal: 112,
      sugars_g: 8.4,
      added_sugars_g: null,
      sodium_mg: 60,
      saturated_fat_g: 0.9,
      fiber_g: null,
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

function buildCandidates(primary: SeedProduct, secondary: SeedProduct): VisualCandidate[] {
  return [
    {
      product_id: primary.id,
      name: primary.name,
      brand: primary.brand,
      score: primary.score,
      classification: primary.classification,
      similarity: 0.82,
      image_id: null,
    },
    {
      product_id: secondary.id,
      name: secondary.name,
      brand: secondary.brand,
      score: secondary.score,
      classification: secondary.classification,
      similarity: 0.64,
      image_id: null,
    },
  ];
}

const demoAnalyses: Analysis[] = [
  {
    fingerprint: products[0].fingerprint,
    product: { id: products[0].id, name: products[0].name, brand: products[0].brand },
    ingredients: [
      {
        name: 'harina refinada de arroz',
        matched: true,
        harm_score: 65,
        category: 'moderado',
        description: 'Cereal refinado de alto índice glucémico; contradice el claim integral.',
      },
      {
        name: 'maltodextrina',
        matched: true,
        harm_score: 72,
        category: 'riesgoso',
        description: 'Carbohidrato ultraprocesado con rápida absorción de glucosa.',
      },
      {
        name: 'jarabe de glucosa',
        matched: true,
        harm_score: 78,
        category: 'riesgoso',
        description: 'Azúcar añadida líquida frecuente en ultraprocesados.',
      },
      {
        name: 'arroz integral (12%)',
        matched: false,
        harm_score: null,
        category: null,
        description: null,
      },
    ],
    nutrition: products[0].nutrition,
    score: products[0].score,
    classification: products[0].classification,
    warnings: products[0].warnings,
    claim_alerts: products[0].claim_alerts,
    nova_group: products[0].nova_group,
    barcode: products[0].barcode,
    category: products[0].category,
    recognition_source: 'visual',
    confidence: 0.72,
    requires_confirmation: true,
    disclaimer: DEFAULT_RECOGNITION_DISCLAIMER,
    verification_status: products[0].verification_status,
  },
  {
    fingerprint: products[2].fingerprint,
    product: { id: products[2].id, name: products[2].name, brand: products[2].brand },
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
    nutrition: products[2].nutrition,
    score: products[2].score,
    classification: products[2].classification,
    warnings: products[2].warnings,
    claim_alerts: products[2].claim_alerts,
    nova_group: products[2].nova_group,
    barcode: products[2].barcode,
    category: products[2].category,
    recognition_source: 'ocr_fast',
    confidence: 0.91,
    requires_confirmation: false,
    disclaimer: null,
    verification_status: products[2].verification_status,
  },
  {
    fingerprint: products[3].fingerprint,
    product: { id: products[3].id, name: products[3].name, brand: products[3].brand },
    ingredients: [
      { name: 'leche entera', matched: false, harm_score: null, category: null, description: null },
      { name: 'leche en polvo', matched: false, harm_score: null, category: null, description: null },
      { name: 'cultivos lácticos', matched: false, harm_score: null, category: null, description: null },
    ],
    nutrition: products[3].nutrition,
    score: products[3].score,
    classification: products[3].classification,
    warnings: products[3].warnings,
    claim_alerts: products[3].claim_alerts,
    nova_group: products[3].nova_group,
    barcode: products[3].barcode,
    category: products[3].category,
    recognition_source: 'ocr_fast',
    confidence: 0.94,
    requires_confirmation: false,
    disclaimer: null,
    verification_status: products[3].verification_status,
  },
  {
    fingerprint: products[7].fingerprint,
    product: { id: products[7].id, name: products[7].name, brand: products[7].brand },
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
    nutrition: products[7].nutrition,
    score: products[7].score,
    classification: products[7].classification,
    warnings: products[7].warnings,
    claim_alerts: products[7].claim_alerts,
    nova_group: products[7].nova_group,
    barcode: products[7].barcode,
    category: products[7].category,
    recognition_source: 'ocr_vlm',
    confidence: 0.88,
    requires_confirmation: false,
    disclaimer: null,
    verification_status: products[7].verification_status,
  },
];

const IMG_A = stableId('imga');
const IMG_B = stableId('imgb');
const IMG_C = stableId('imgc');
const imageIds = new Set<string>([IMG_A, IMG_B, IMG_C]);
const imageUris = new Map<string, string>();

const arrozPremium = products[0];
const arrozOrganico = products[1];
const barrita = products[2];
const yogur = products[3];
const isotonica = products[4];
const galletas = products[5];
const proteina = products[6];
const berryBite = products[7];

const posts: Post[] = [
  {
    id: stableId('post01'),
    user: ref(ana),
    content:
      'Ojo con este Arroz Integral Premium: promete "100% integral" en el frente pero lleva harina refinada, maltodextrina y jarabe de glucosa.',
    image_id: IMG_A,
    product: productRef(arrozPremium),
    post_type: 'misleading_claim',
    alternative_product: productRef(arrozOrganico),
    comments_count: 2,
    likes_count: 48,
    liked_by_me: true,
    created_at: isoAgo(5),
  },
  {
    id: stableId('post02'),
    user: ref(luis),
    content: 'Advertencia: la barrita NutriBar tiene jarabe de maíz de alta fructosa y 210 mg de sodio por porción.',
    image_id: null,
    product: productRef(barrita),
    post_type: 'warning',
    alternative_product: productRef(berryBite),
    comments_count: 1,
    likes_count: 29,
    liked_by_me: false,
    created_at: isoAgo(22),
  },
  {
    id: stableId('post03'),
    user: ref(sara),
    content: 'Mejor alternativa para el día a día: Arroz Integral Orgánico 100%, un solo ingrediente y NOVA 1.',
    image_id: null,
    product: productRef(arrozPremium),
    post_type: 'alternative',
    alternative_product: productRef(arrozOrganico),
    comments_count: 1,
    likes_count: 42,
    liked_by_me: false,
    created_at: isoAgo(48),
  },
  {
    id: stableId('post04'),
    user: ref(diego),
    content: 'Reseña honesta de PureProtein vainilla: buena disolución, 24 g de proteína y solo 0.8 g de azúcar añadida.',
    image_id: IMG_C,
    product: productRef(proteina),
    post_type: 'review',
    comments_count: 1,
    likes_count: 21,
    liked_by_me: false,
    created_at: isoAgo(95),
  },
  {
    id: stableId('post05'),
    user: ref(carla),
    content: 'Post-yoga: yogur natural con frutos rojos. Score 85 y lista de ingredientes mínima.',
    image_id: null,
    product: productRef(yogur),
    post_type: 'discovery',
    comments_count: 2,
    likes_count: 30,
    liked_by_me: false,
    created_at: isoAgo(180),
  },
  {
    id: stableId('post06'),
    user: ref(ana),
    content: 'Galletas de avena con aceite de palma. No son pésimas, pero conviene consumirlas con moderación.',
    image_id: null,
    product: productRef(galletas),
    post_type: 'review',
    comments_count: 1,
    likes_count: 17,
    liked_by_me: false,
    created_at: isoAgo(360),
  },
  {
    id: stableId('post07'),
    user: ref(luis),
    content: 'Electrolitos para el trail de mañana: ojo con los 19 g de azúcar añadida.',
    image_id: IMG_B,
    product: productRef(isotonica),
    post_type: 'warning',
    comments_count: 1,
    likes_count: 19,
    liked_by_me: false,
    created_at: isoAgo(640),
  },
  {
    id: stableId('post08'),
    user: ref(sara),
    content: 'Truco: si el frente presume "integral" o "fitness", revisa los tres primeros ingredientes.',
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

seedComment(stableId('post01'), luis, 'Qué buen hallazgo, yo lo compraba pensando que era 100% integral.', 4);
seedComment(stableId('post01'), sara, 'Gracias por enlazar la alternativa orgánica.', 2);
seedComment(stableId('post02'), diego, 'Yo cambié a frutos secos sin sal.', 18);
seedComment(stableId('post03'), carla, 'Totalmente recomendado, se nota la diferencia.', 35);
seedComment(stableId('post04'), ana, '¿Qué tal el sabor en batidos con agua?', 80);
seedComment(stableId('post05'), ana, 'Mi combinación favorita.', 160);
seedComment(stableId('post05'), diego, '¿Qué marca de yogur usas?', 140);
seedComment(stableId('post06'), luis, '62 no está mal, pero mejor ocasional.', 320);
seedComment(stableId('post07'), carla, 'Para fondos largos puede servir, para 5 km sobra.', 580);
seedComment(stableId('post08'), carla, 'Anotado en la nevera.', 1100);
seedComment(stableId('post08'), ana, 'Regla de oro.', 900);

const likedByMe = new Set<string>([stableId('post01')]);

interface VerificationState {
  confirms: number;
  disputes: number;
  votesByUser: Map<string, VerificationVerdict>;
}

const verificationByProduct = new Map<string, VerificationState>();

function seedVerification(productId: string, confirms: number, disputes: number): void {
  verificationByProduct.set(productId, {
    confirms,
    disputes,
    votesByUser: new Map(),
  });
}

seedVerification(arrozPremium.id, 1, 4);
seedVerification(arrozOrganico.id, 6, 0);
seedVerification(barrita.id, 4, 1);
seedVerification(yogur.id, 3, 0);

function computeVerificationStatus(confirms: number, disputes: number): VerificationStatus {
  if (disputes > confirms && disputes >= 2) return 'disputed';
  if (confirms >= 3 && confirms > disputes) return 'community_verified';
  return 'unverified';
}

const jobs = new Map<string, AnalysisJob>();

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
    throw new ApiError(400, 'VALIDATION_ERROR', 'Cursor inválido');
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
    return null;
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

async function hashImage(image: ImageInput): Promise<number> {
  let hash = 2166136261;
  for (let i = 0; i < image.uri.length; i += 1) {
    hash ^= image.uri.charCodeAt(i);
    hash = Math.imul(hash, 16777619) >>> 0;
  }
  return hash >>> 0;
}

const analysisCache = new Map<number, Analysis>();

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

  async getFeed(params: FeedParams) {
    await latency();
    await requireMe();
    const filtered = params.post_type
      ? posts.filter((item) => item.post_type === params.post_type)
      : posts;
    const { page, next_cursor } = paginate(filtered, params);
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
    let alternativeProduct: ProductRef | null = null;
    if (data.alternative_product_id) {
      const detail = products.find((item) => item.id === data.alternative_product_id);
      if (!detail) throw new ApiError(404, 'NOT_FOUND', 'El producto alternativo no existe');
      alternativeProduct = productRef(detail);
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
      alternative_product: alternativeProduct,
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
    if (posts[index].user.id !== me.id) {
      throw new ApiError(403, 'FORBIDDEN', 'Solo el autor puede borrar el post');
    }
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
    list.unshift(comment);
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

  async analyzeImage(image: ImageInput, options?: AnalyzeImageOptions) {
    await latency(700, 600);
    await requireMe();
    const barcode = options?.barcode?.trim() || null;
    const forceOcr = Boolean(options?.forceOcr);

    if (barcode !== null) {
      const matched = products.find((item) => item.barcode === barcode);
      if (matched) {
        const base =
          demoAnalyses.find((entry) => entry.product.id === matched.id) ?? demoAnalyses[0];
        const resultAnalysis: Analysis = {
          ...base,
          fingerprint: matched.fingerprint,
          product: { id: matched.id, name: matched.name, brand: matched.brand },
          nutrition: matched.nutrition,
          score: matched.score,
          classification: matched.classification,
          warnings: matched.warnings,
          claim_alerts: matched.claim_alerts,
          nova_group: matched.nova_group,
          barcode: matched.barcode,
          category: matched.category,
          recognition_source: 'barcode',
          confidence: 0.99,
          requires_confirmation: false,
          disclaimer: null,
          verification_status: matched.verification_status,
        };
        return analysisResponseSchema.parse({
          analysis: resultAnalysis,
          cached: false,
          status: 'completed',
          candidates: [],
        });
      }
    }

    const hash = await hashImage(image);
    const cached = !forceOcr ? analysisCache.get(hash) : undefined;
    const base = cached ?? demoAnalyses[0];
    const now = isoNow();
    const jobId = cuid('job');
    const candidates = forceOcr ? [] : buildCandidates(arrozPremium, arrozOrganico);
    const analysis: Analysis = forceOcr
      ? {
          ...base,
          recognition_source: 'ocr_vlm',
          confidence: 0.96,
          requires_confirmation: false,
          disclaimer: null,
          barcode: barcode ?? base.barcode,
        }
      : {
          ...base,
          recognition_source: 'visual',
          confidence: 0.72,
          requires_confirmation: true,
          disclaimer: DEFAULT_RECOGNITION_DISCLAIMER,
          barcode: barcode ?? base.barcode,
        };

    analysisCache.set(hash, analysis);

    const job: AnalysisJob = analysisJobSchema.parse({
      id: jobId,
      status: analysis.requires_confirmation ? 'needs_confirmation' : 'completed',
      image_id: cuid('scan'),
      barcode,
      result_product_id: analysis.product.id,
      candidates,
      ocr_provider: forceOcr ? 'vlm_free' : 'visual_embed',
      latency_ms: 820,
      error_code: null,
      created_at: now,
      updated_at: now,
    });
    jobs.set(jobId, job);

    return analysisResponseSchema.parse({
      analysis,
      cached: cached !== undefined && !forceOcr,
      job_id: jobId,
      status: job.status,
      candidates,
    });
  },

  async confirmVisualMatch(jobId, input) {
    await latency(300, 350);
    await requireMe();
    const data = parseRequest(confirmVisualMatchRequestSchema, input);
    const existing = jobs.get(jobId);
    if (!existing) throw new ApiError(404, 'NOT_FOUND', 'Trabajo de análisis no encontrado');
    const now = isoNow();

    if (data.action === 'confirm') {
      const selected = products.find((item) => item.id === data.product_id);
      if (!selected) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
      const base =
        demoAnalyses.find((entry) => entry.product.id === selected.id) ?? demoAnalyses[0];
      const updatedJob: AnalysisJob = {
        ...existing,
        status: 'completed',
        result_product_id: selected.id,
        updated_at: now,
      };
      jobs.set(jobId, updatedJob);
      const analysis = analysisResponseSchema.parse({
        analysis: {
          ...base,
          fingerprint: selected.fingerprint,
          product: { id: selected.id, name: selected.name, brand: selected.brand },
          nutrition: selected.nutrition,
          score: selected.score,
          classification: selected.classification,
          warnings: selected.warnings,
          claim_alerts: selected.claim_alerts,
          nova_group: selected.nova_group,
          barcode: selected.barcode,
          category: selected.category,
          recognition_source: 'visual',
          confidence: 1,
          requires_confirmation: false,
          disclaimer: null,
          verification_status: selected.verification_status,
        },
        cached: false,
        job_id: jobId,
        status: 'completed',
        candidates: [],
      });
      return { job: updatedJob, analysis };
    }

    const updatedJob: AnalysisJob = {
      ...existing,
      status: 'completed',
      ocr_provider: 'ocr_vlm',
      candidates: [],
      updated_at: now,
    };
    jobs.set(jobId, updatedJob);
    const analysis = analysisResponseSchema.parse({
      analysis: {
        ...demoAnalyses[0],
        recognition_source: 'ocr_vlm',
        confidence: 0.96,
        requires_confirmation: false,
        disclaimer: null,
      },
      cached: false,
      job_id: jobId,
      status: 'completed',
      candidates: [],
    });
    return { job: updatedJob, analysis };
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

  async verifyProduct(productId, input) {
    await latency(200, 200);
    const me = await requireMe();
    const data = parseRequest(verifyProductRequestSchema, input);
    const product = products.find((item) => item.id === productId);
    if (!product) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');

    const state = verificationByProduct.get(productId) ?? {
      confirms: 0,
      disputes: 0,
      votesByUser: new Map<string, VerificationVerdict>(),
    };
    const previous = state.votesByUser.get(me.id);
    if (previous === 'confirm') state.confirms = Math.max(0, state.confirms - 1);
    else if (previous !== undefined) state.disputes = Math.max(0, state.disputes - 1);

    if (data.verdict === 'confirm') state.confirms += 1;
    else state.disputes += 1;
    state.votesByUser.set(me.id, data.verdict);
    verificationByProduct.set(productId, state);

    const status = computeVerificationStatus(state.confirms, state.disputes);
    product.verification_status = status;

    return verificationSummarySchema.parse({
      status,
      confirms_count: state.confirms,
      disputes_count: state.disputes,
      user_verdict: data.verdict,
    });
  },

  async getProductAlternatives(productId, limit = 10) {
    await latency(150, 150);
    await requireMe();
    const target = products.find((item) => item.id === productId);
    if (!target) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
    const maxItems = Math.min(Math.max(Math.trunc(limit), 1), 50);

    const sameCategory = products
      .filter((item) => item.id !== target.id && item.category === target.category && item.score > target.score)
      .sort((a, b) => b.score - a.score);
    const others = products
      .filter((item) => item.id !== target.id && item.category !== target.category && item.score > target.score)
      .sort((a, b) => b.score - a.score);

    const alternatives = [...sameCategory, ...others].slice(0, maxItems).map(productRef);
    return alternativesResponseSchema.parse({ alternatives });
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

export function getMockImageUrl(imageId: string): string | null {
  return imageUris.get(imageId) ?? null;
}
