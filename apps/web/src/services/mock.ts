import { z } from 'zod';
import {
  ApiError,
  type AnalyzeOptions,
  type ApiBackend,
  type FeedParams,
  type ListParams,
  type SearchParams,
} from './backend';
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
import type {
  AllergenAlert,
  Analysis,
  AnalysisJob,
  Classification,
  Comment,
  IngredientExplanation,
  Nutrition,
  NutritiousVerdict,
  Post,
  ProductDetail,
  ProductExplanation,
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

async function latency(min = 80, span = 180): Promise<void> {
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

type SeedProduct = Omit<ProductDetail, 'brand' | 'score' | 'classification' | 'nutrition'> & {
  brand: string;
  score: number;
  classification: Classification;
  nutrition: Nutrition;
};

const products: SeedProduct[] = [
  {
    id: stableId('arrozf'),
    name: 'Arroz Integral Premium',
    brand: 'Molino Falso',
    fingerprint: 'sha256:7a8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9',
    score: 31,
    classification: 'no_saludable',
    barcode: '7501055300013',
    category: 'cereales',
    nova_group: 4,
    front_claims: ['integral'],
    claim_alerts: [
      {
        code: 'MISLEADING_WHOLE_GRAIN',
        severity: 'high',
        claim_detected: 'integral',
        evidence: ['arroz blanco pulido', 'colorante caramelo e150d', 'benzoato de sodio'],
        explanation:
          'Se anuncia como integral pero su primer ingrediente es arroz blanco pulido y contiene colorante caramelo E150d.',
      },
    ],
    verification_status: 'unverified',
    nutrition: {
      serving_size: '50 g',
      calories_kcal: 185,
      sugars_g: 2.4,
      added_sugars_g: 1.5,
      sodium_mg: 290,
      saturated_fat_g: 0.4,
      fiber_g: 0.8,
      protein_g: 3.1,
    },
    warnings: [
      {
        type: 'ingredient',
        code: 'CARAMELO_E150D',
        message: 'Contiene colorante caramelo E150d usado para oscurecer el grano.',
      },
      {
        type: 'nutrient',
        code: 'SODIUM',
        message: 'Sodio elevado: 290 mg por porción (umbral saludable: 120 mg).',
      },
    ],
    analysis_count: 5,
    created_at: isoAgo(60 * 24 * 14),
  },
  {
    id: stableId('arrozo'),
    name: 'Arroz Integral Orgánico 100%',
    brand: 'Tierra Viva',
    fingerprint: 'sha256:8b9c0d1e2f3a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0',
    score: 74,
    classification: 'saludable',
    barcode: '7501055300099',
    category: 'cereales',
    nova_group: 1,
    front_claims: ['100% integral', 'orgánico'],
    claim_alerts: [],
    verification_status: 'community_verified',
    nutrition: {
      serving_size: '50 g',
      calories_kcal: 175,
      sugars_g: 0.4,
      added_sugars_g: 0,
      sodium_mg: 5,
      saturated_fat_g: 0.3,
      fiber_g: 3.5,
      protein_g: 4.1,
    },
    warnings: [],
    analysis_count: 7,
    created_at: isoAgo(60 * 24 * 13),
  },
  {
    id: stableId('barrita'),
    name: 'Barrita de cereal Crunchy',
    brand: 'NutriBar',
    fingerprint: 'sha256:9f3c1a7b1c2d3e4f5a6b7c8d9e0f1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0',
    score: 28,
    classification: 'no_saludable',
    category: 'snacks',
    nova_group: 4,
    front_claims: ['cereal'],
    claim_alerts: [],
    verification_status: 'unverified',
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
    category: 'lacteos',
    nova_group: 1,
    front_claims: ['natural'],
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
    category: 'bebidas',
    nova_group: 4,
    front_claims: [],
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
    category: 'snacks',
    nova_group: 3,
    front_claims: ['avena'],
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
    category: 'suplementos',
    nova_group: 4,
    front_claims: ['alta proteína'],
    claim_alerts: [],
    verification_status: 'unverified',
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
    category: 'snacks',
    nova_group: 3,
    front_claims: [],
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

function fallbackIngredientsForProduct(product: SeedProduct): Analysis['ingredients'] {
  if (product.id === products[1].id) {
    return [
      {
        name: 'arroz integral orgánico',
        matched: false,
        harm_score: null,
        category: null,
        description: null,
      },
    ];
  }
  if (product.id === products[5].id) {
    return [
      {
        name: 'hojuelas de avena integral',
        matched: false,
        harm_score: null,
        category: null,
        description: null,
      },
      {
        name: 'miel de abeja',
        matched: true,
        harm_score: 45,
        category: 'moderado',
        description: 'Endulzante natural que sigue aportando azúcares libres.',
      },
      {
        name: 'aceite de palma',
        matched: true,
        harm_score: 60,
        category: 'moderado',
        description: 'Fuente de grasas saturadas.',
      },
    ];
  }
  if (product.id === products[6].id) {
    return [
      {
        name: 'concentrado de proteína de suero de leche',
        matched: false,
        harm_score: null,
        category: null,
        description: null,
      },
      {
        name: 'extracto natural de vainilla',
        matched: false,
        harm_score: null,
        category: null,
        description: null,
      },
      {
        name: 'lecitina de soya',
        matched: false,
        harm_score: null,
        category: null,
        description: null,
      },
    ];
  }
  return [
    {
      name: product.name.toLowerCase(),
      matched: false,
      harm_score: null,
      category: null,
      description: null,
    },
  ];
}

function buildAnalysisForProduct(
  product: SeedProduct,
  overrides: Partial<Analysis> = {},
): Analysis {
  const base = demoAnalyses.find((item) => item.product.id === product.id);
  if (base !== undefined) {
    return { ...base, ...overrides };
  }
  return {
    fingerprint: product.fingerprint,
    product: { id: product.id, name: product.name, brand: product.brand },
    ingredients: fallbackIngredientsForProduct(product),
    nutrition: product.nutrition,
    score: product.score,
    classification: product.classification,
    warnings: product.warnings,
    claim_alerts: product.claim_alerts ?? [],
    nova_group: product.nova_group ?? null,
    barcode: product.barcode ?? null,
    category: product.category ?? null,
    verification_status: product.verification_status ?? 'unverified',
    ...overrides,
  };
}

const demoAnalyses: Analysis[] = [
  {
    fingerprint: products[0].fingerprint,
    product: { id: products[0].id, name: products[0].name, brand: products[0].brand },
    ingredients: [
      {
        name: 'arroz blanco pulido',
        matched: true,
        harm_score: 65,
        category: 'refinado',
        description: 'Grano refinado sin salvado ni germen; contradice la promesa integral.',
      },
      {
        name: 'colorante caramelo e150d',
        matched: true,
        harm_score: 80,
        category: 'riesgoso',
        description: 'Colorante de sulfito amónico usado para aparentar color integral.',
      },
      {
        name: 'benzoato de sodio',
        matched: true,
        harm_score: 55,
        category: 'moderado',
        description: 'Conservador sintético innecesario en un arroz sin procesar.',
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
    confidence: 0.91,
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
    category: products[2].category,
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
    category: products[3].category,
    verification_status: products[3].verification_status,
  },
  {
    fingerprint: products[4].fingerprint,
    product: { id: products[4].id, name: products[4].name, brand: products[4].brand },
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
    nutrition: products[4].nutrition,
    score: products[4].score,
    classification: products[4].classification,
    warnings: products[4].warnings,
    claim_alerts: products[4].claim_alerts,
    nova_group: products[4].nova_group,
    category: products[4].category,
    verification_status: products[4].verification_status,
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
    category: products[7].category,
    verification_status: products[7].verification_status,
  },
];

const jobs = new Map<string, AnalysisJob>();
const verificationsByProduct = new Map<string, Map<string, VerificationVerdict>>();

verificationsByProduct.set(
  products[1].id,
  new Map([
    [ana.id, 'confirm'],
    [luis.id, 'confirm'],
    [sara.id, 'confirm'],
  ]),
);
verificationsByProduct.set(
  products[3].id,
  new Map([
    [ana.id, 'confirm'],
    [carla.id, 'confirm'],
    [diego.id, 'confirm'],
  ]),
);

function computeVerificationSummary(productId: string, userId: string | null) {
  const votes = verificationsByProduct.get(productId) ?? new Map<string, VerificationVerdict>();
  let confirms = 0;
  let disputes = 0;
  for (const verdict of votes.values()) {
    if (verdict === 'confirm') confirms += 1;
    else disputes += 1;
  }
  let status: VerificationStatus = 'unverified';
  if (disputes >= 2) status = 'disputed';
  else if (confirms >= 3) status = 'community_verified';
  const product = products.find((item) => item.id === productId);
  if (product) product.verification_status = status;
  return verificationSummarySchema.parse({
    status,
    confirms_count: confirms,
    disputes_count: disputes,
    user_verdict: userId === null ? null : (votes.get(userId) ?? null),
  });
}

function buildCandidates(primary: SeedProduct): VisualCandidate[] {
  const sameCategory = products.filter(
    (item) => item.id !== primary.id && item.category === primary.category,
  );
  const secondary = sameCategory[0] ?? products.find((item) => item.id !== primary.id);
  const candidates: VisualCandidate[] = [
    {
      product_id: primary.id,
      name: primary.name,
      brand: primary.brand,
      score: primary.score,
      classification: primary.classification,
      similarity: 0.91,
      image_id: null,
    },
  ];
  if (secondary !== undefined) {
    candidates.push({
      product_id: secondary.id,
      name: secondary.name,
      brand: secondary.brand,
      score: secondary.score,
      classification: secondary.classification,
      similarity: 0.78,
      image_id: null,
    });
  }
  return candidates;
}

const IMG_A = stableId('imga');
const IMG_B = stableId('imgb');
const IMG_C = stableId('imgc');
const imageIds = new Set<string>([IMG_A, IMG_B, IMG_C]);
const imageUrls = new Map<string, string>();

const posts: Post[] = [
  {
    id: stableId('post00'),
    user: ref(ana),
    content:
      'Ojo con este arroz: se vende como "integral" pero su primer ingrediente es arroz blanco pulido con colorante caramelo E150d.',
    image_id: null,
    product: productRef(products[0]),
    post_type: 'misleading_claim',
    alternative_product: productRef(products[1]),
    comments_count: 1,
    likes_count: 29,
    liked_by_me: false,
    created_at: isoAgo(3),
  },
  {
    id: stableId('post01'),
    user: ref(ana),
    content: 'Mi colación de hoy: el score de esta barrita quedó en 28 por azúcares añadidos.',
    image_id: IMG_A,
    product: productRef(products[2]),
    post_type: 'warning',
    alternative_product: productRef(products[7]),
    comments_count: 2,
    likes_count: 13,
    liked_by_me: true,
    created_at: isoAgo(5),
  },
  {
    id: stableId('post01b'),
    user: ref(sara),
    content: 'Cambié el arroz "integral" procesado por esta versión orgánica 100% integral (NOVA 1).',
    image_id: null,
    product: productRef(products[0]),
    post_type: 'alternative',
    alternative_product: productRef(products[1]),
    comments_count: 0,
    likes_count: 37,
    liked_by_me: false,
    created_at: isoAgo(18),
  },
  {
    id: stableId('post02'),
    user: ref(sara),
    content: 'Desayuno cargado de proteína: reseña rápida, se disuelve bien y dio score 78.',
    image_id: null,
    product: productRef(products[6]),
    post_type: 'review',
    comments_count: 1,
    likes_count: 42,
    liked_by_me: false,
    created_at: isoAgo(38),
  },
  {
    id: stableId('post03'),
    user: ref(diego),
    content: 'Día de pierna. El score de la barrita que comía de recompensa me abrió los ojos.',
    image_id: null,
    product: null,
    post_type: 'warning',
    comments_count: 0,
    likes_count: 8,
    liked_by_me: false,
    created_at: isoAgo(95),
  },
  {
    id: stableId('post04'),
    user: ref(luis),
    content: 'Electrolitos para el trail de mañana.',
    image_id: IMG_B,
    product: productRef(products[4]),
    post_type: 'review',
    comments_count: 1,
    likes_count: 21,
    liked_by_me: false,
    created_at: isoAgo(150),
  },
  {
    id: stableId('post05'),
    user: ref(carla),
    content: 'Post-yoga: yogur natural con frutos rojos. Score 85.',
    image_id: null,
    product: productRef(products[3]),
    post_type: 'discovery',
    comments_count: 2,
    likes_count: 30,
    liked_by_me: false,
    created_at: isoAgo(260),
  },
  {
    id: stableId('post06'),
    user: ref(ana),
    content: 'Galletas de avena anunciadas como saludables... el score dice otra cosa.',
    image_id: null,
    product: productRef(products[5]),
    post_type: 'misleading_claim',
    comments_count: 1,
    likes_count: 17,
    liked_by_me: false,
    created_at: isoAgo(420),
  },
  {
    id: stableId('post07'),
    user: ref(diego),
    content: 'Nuevo suplemento escaneado: 78/100. Aprobado.',
    image_id: IMG_C,
    product: productRef(products[6]),
    post_type: 'discovery',
    comments_count: 0,
    likes_count: 12,
    liked_by_me: false,
    created_at: isoAgo(700),
  },
  {
    id: stableId('post08'),
    user: ref(sara),
    content: 'Truco: si no puedes pronunciar los ingredientes, revisa el nivel NOVA.',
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
    content: 'Semana 4 sin ultraprocesados. Se puede.',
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
    content: 'Analicé la misma barrita desde otro ángulo y obtuvo el mismo score.',
    image_id: null,
    product: productRef(products[2]),
    post_type: 'review',
    comments_count: 0,
    likes_count: 9,
    liked_by_me: false,
    created_at: isoAgo(3000),
  },
  {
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

seedComment(stableId('post00'), luis, 'Buen hallazgo, casi lo compro la semana pasada.', 2);
seedComment(stableId('post01'), luis, '¿Qué score le dio?', 4);
seedComment(stableId('post01'), sara, 'Yo le daría 30.', 2);
seedComment(stableId('post02'), diego, '¿Cuántos gramos de proteína por scoop?', 30);
seedComment(stableId('post04'), carla, '¿No es mucha azúcar para un trail corto?', 140);
seedComment(stableId('post05'), ana, 'Mi combinación favorita.', 240);
seedComment(stableId('post05'), diego, '¿Qué marca de yogur usas?', 200);
seedComment(stableId('post06'), luis, '62 no está mal, pero yo las evitaría en cutting.', 400);
seedComment(stableId('post08'), carla, 'Anotado en la nevera.', 1100);
seedComment(stableId('post08'), ana, 'La regla de oro.', 900);
seedComment(stableId('post09'), diego, '¡Vamos! La constancia gana.', 2000);

const likedByMe = new Set<string>([stableId('post01')]);

interface CursorPayload {
  created_at: string;
  id: string;
}

function encodeCursor(item: CursorPayload): string {
  return btoa(JSON.stringify({ created_at: item.created_at, id: item.id }))
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
}

function decodeCursor(cursor: string): CursorPayload {
  try {
    const b64 = cursor.replace(/-/g, '+').replace(/_/g, '/');
    const parsed: unknown = JSON.parse(atob(b64));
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
  return btoa(JSON.stringify({ sub: userId }));
}

function decodeToken(token: string): string | null {
  try {
    const parsed: unknown = JSON.parse(atob(token));
    if (typeof parsed === 'object' && parsed !== null && 'sub' in parsed) {
      const sub = (parsed as Record<string, unknown>).sub;
      if (typeof sub === 'string') return sub;
    }
  } catch {
    return null;
  }
  return null;
}

function requireMe(): User {
  const token = getToken();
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

async function hashBlob(blob: Blob): Promise<number> {
  const buffer = await blob.slice(0, 4096).arrayBuffer();
  const view = new Uint8Array(buffer);
  let hash = 2166136261;
  for (let i = 0; i < view.length; i += 1) {
    hash ^= view[i];
    hash = Math.imul(hash, 16777619) >>> 0;
  }
  return hash >>> 0;
}

const analysisCache = new Map<number, number>();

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
    await latency(40, 80);
    return meResponseSchema.parse({ user: requireMe() });
  },

  async getFeed(params: FeedParams) {
    await latency();
    requireMe();
    const filtered =
      params.post_type === undefined
        ? posts
        : posts.filter((post) => post.post_type === params.post_type);
    const synced = filtered.map((post) => ({
      ...post,
      liked_by_me: likedByMe.has(post.id),
    }));
    const { page, next_cursor } = paginate(synced, params);
    return feedResponseSchema.parse({ posts: page, next_cursor });
  },

  async createPost(input) {
    await latency();
    const me = requireMe();
    const data = parseRequest(createPostRequestSchema, input);
    let product: ProductRef | null = null;
    if (data.product_id) {
      const detail = products.find((item) => item.id === data.product_id);
      if (!detail) throw new ApiError(404, 'NOT_FOUND', 'El producto no existe');
      product = productRef(detail);
    }
    let alternativeProduct: ProductRef | null = null;
    if (data.alternative_product_id) {
      const alt = products.find((item) => item.id === data.alternative_product_id);
      if (!alt) throw new ApiError(404, 'NOT_FOUND', 'La alternativa no existe');
      alternativeProduct = productRef(alt);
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
    requireMe();
    const post = posts.find((item) => item.id === id);
    if (!post) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    return postResponseSchema.parse({
      post: { ...post, liked_by_me: likedByMe.has(post.id) },
    });
  },

  async deletePost(id: string) {
    await latency();
    const me = requireMe();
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
    requireMe();
    if (!posts.some((item) => item.id === postId)) {
      throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    }
    const list = commentsByPost.get(postId) ?? [];
    const { page, next_cursor } = paginate(list, params);
    return commentsResponseSchema.parse({ comments: page, next_cursor });
  },

  async createComment(postId: string, input) {
    await latency();
    const me = requireMe();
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
    await latency(40, 120);
    requireMe();
    const post = posts.find((item) => item.id === postId);
    if (!post) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    if (!likedByMe.has(postId)) {
      likedByMe.add(postId);
      post.likes_count += 1;
      post.liked_by_me = true;
    }
    return likeResponseSchema.parse({
      post_id: post.id,
      likes_count: post.likes_count,
      liked_by_me: true,
    });
  },

  async unlikePost(postId: string) {
    await latency(40, 120);
    requireMe();
    const post = posts.find((item) => item.id === postId);
    if (!post) throw new ApiError(404, 'NOT_FOUND', 'Post no encontrado');
    if (likedByMe.delete(postId)) {
      post.likes_count = Math.max(0, post.likes_count - 1);
      post.liked_by_me = false;
    }
  },

  async analyzeImage(image: Blob, options?: AnalyzeOptions) {
    await latency(350, 350);
    requireMe();
    const barcode = options?.barcode?.trim();
    const forceOcr = options?.forceOcr === true;

    let selectedProduct: SeedProduct;
    let cached = false;

    if (barcode) {
      selectedProduct = products.find((item) => item.barcode === barcode) ?? products[0];
    } else {
      const hash = await hashBlob(image);
      const cachedIndex = analysisCache.get(hash);
      const index = cachedIndex ?? hash % demoAnalyses.length;
      analysisCache.set(hash, index);
      cached = cachedIndex !== undefined && !forceOcr;
      const targetId = demoAnalyses[index].product.id;
      selectedProduct = products.find((item) => item.id === targetId) ?? products[0];
    }

    const candidates = forceOcr ? [] : buildCandidates(selectedProduct);
    const jobId = cuid('job');
    const now = isoNow();
    const job: AnalysisJob = analysisJobSchema.parse({
      id: jobId,
      status: forceOcr ? 'completed' : 'needs_confirmation',
      image_id: IMG_A,
      barcode: barcode ?? selectedProduct.barcode ?? null,
      result_product_id: selectedProduct.id,
      candidates,
      ocr_provider: forceOcr ? 'mock_ocr_fast' : null,
      latency_ms: 420,
      error_code: null,
      created_at: now,
      updated_at: now,
    });
    jobs.set(jobId, job);

    const analysis = buildAnalysisForProduct(selectedProduct, {
      recognition_source: forceOcr ? 'ocr_fast' : barcode ? 'barcode' : 'visual',
      confidence: forceOcr ? 0.96 : barcode ? 1 : 0.91,
      requires_confirmation: !forceOcr,
      disclaimer: forceOcr ? null : DEFAULT_RECOGNITION_DISCLAIMER,
      verification_status: selectedProduct.verification_status ?? 'unverified',
      barcode: barcode ?? selectedProduct.barcode ?? null,
    });

    return analysisResponseSchema.parse({
      analysis,
      cached,
      job_id: jobId,
      status: job.status,
      candidates,
    });
  },

  async confirmVisualMatch(jobId: string, input) {
    await latency(120, 180);
    requireMe();
    const data = parseRequest(confirmVisualMatchRequestSchema, input);
    const existingJob = jobs.get(jobId);
    const now = isoNow();

    if (data.action === 'confirm') {
      const product = products.find((item) => item.id === data.product_id);
      if (!product) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
      const updatedJob: AnalysisJob = analysisJobSchema.parse({
        id: existingJob?.id ?? jobId,
        status: 'completed',
        image_id: existingJob?.image_id ?? IMG_A,
        barcode: existingJob?.barcode ?? product.barcode ?? null,
        result_product_id: product.id,
        candidates: existingJob?.candidates ?? buildCandidates(product),
        ocr_provider: existingJob?.ocr_provider ?? null,
        latency_ms: existingJob?.latency_ms ?? 210,
        error_code: null,
        created_at: existingJob?.created_at ?? now,
        updated_at: now,
      });
      jobs.set(updatedJob.id, updatedJob);
      const analysis = buildAnalysisForProduct(product, {
        recognition_source: 'visual',
        confidence: 0.91,
        requires_confirmation: false,
        disclaimer: DEFAULT_RECOGNITION_DISCLAIMER,
        verification_status: product.verification_status ?? 'unverified',
      });
      return {
        job: updatedJob,
        analysis: analysisResponseSchema.parse({
          analysis,
          cached: false,
          job_id: updatedJob.id,
          status: updatedJob.status,
          candidates: updatedJob.candidates,
        }),
      };
    }

    const fallbackProduct =
      products.find((item) => item.id === existingJob?.result_product_id) ?? products[0];
    const updatedJob: AnalysisJob = analysisJobSchema.parse({
      id: existingJob?.id ?? jobId,
      status: 'completed',
      image_id: existingJob?.image_id ?? IMG_A,
      barcode: existingJob?.barcode ?? fallbackProduct.barcode ?? null,
      result_product_id: fallbackProduct.id,
      candidates: [],
      ocr_provider: 'mock_ocr_fast',
      latency_ms: 520,
      error_code: null,
      created_at: existingJob?.created_at ?? now,
      updated_at: now,
    });
    jobs.set(updatedJob.id, updatedJob);
    const analysis = buildAnalysisForProduct(fallbackProduct, {
      recognition_source: 'ocr_fast',
      confidence: 0.96,
      requires_confirmation: false,
      disclaimer: null,
      verification_status: fallbackProduct.verification_status ?? 'unverified',
    });
    return {
      job: updatedJob,
      analysis: analysisResponseSchema.parse({
        analysis,
        cached: false,
        job_id: updatedJob.id,
        status: updatedJob.status,
        candidates: [],
      }),
    };
  },

  async uploadImage(image: Blob) {
    await latency();
    requireMe();
    const id = cuid('image');
    imageIds.add(id);
    imageUrls.set(id, URL.createObjectURL(image));
    return imageUploadResponseSchema.parse({ image_id: id, url: `/api/v1/images/${id}` });
  },

  async getProduct(id: string) {
    await latency();
    requireMe();
    const detail = products.find((item) => item.id === id);
    if (!detail) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
    return productResponseSchema.parse({ product: detail });
  },

  async searchProducts(params: SearchParams) {
    await latency();
    requireMe();
    const q = (params.q ?? '').trim().toLowerCase();
    const filtered = q
      ? products.filter((item) => `${item.name} ${item.brand}`.toLowerCase().includes(q))
      : products;
    const { page, next_cursor } = paginate(filtered, params);
    return productsResponseSchema.parse({ products: page.map(productRef), next_cursor });
  },

  async verifyProduct(productId: string, input) {
    await latency(80, 120);
    const me = requireMe();
    const data = parseRequest(verifyProductRequestSchema, input);
    const exists = products.some((item) => item.id === productId);
    if (!exists) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
    const votes = verificationsByProduct.get(productId) ?? new Map<string, VerificationVerdict>();
    votes.set(me.id, data.verdict);
    verificationsByProduct.set(productId, votes);
    return computeVerificationSummary(productId, me.id);
  },

  async getProductAlternatives(productId: string, limit = 5) {
    await latency(60, 120);
    requireMe();
    const current = products.find((item) => item.id === productId);
    if (!current) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
    const alternatives = products
      .filter(
        (item) =>
          item.id !== current.id &&
          item.category != null &&
          item.category === current.category &&
          item.score > current.score,
      )
      .sort((a, b) => b.score - a.score)
      .slice(0, limit)
      .map(productRef);
    return alternativesResponseSchema.parse({ alternatives });
  },

  async getProductExplanation(productId: string) {
    await latency(60, 120);
    requireMe();
    const product = products.find((item) => item.id === productId);
    if (!product) throw new ApiError(404, 'NOT_FOUND', 'Producto no encontrado');
    const analysis = buildAnalysisForProduct(product);
    return buildMockExplanation(
      product.id,
      product.name,
      product.score,
      analysis.ingredients.map((item) => item.name),
    );
  },

  async explainIngredients(input) {
    await latency(60, 120);
    requireMe();
    const data = parseRequest(explainIngredientsRequestSchema, input);
    const matched = products.find(
      (item) => item.name.toLowerCase() === data.product_name.toLowerCase(),
    );
    return buildMockExplanation(
      matched?.id ?? null,
      data.product_name,
      matched?.score ?? 50,
      data.ingredients,
    );
  },
};

function buildMockExplanation(
  productId: string | null,
  productName: string,
  score: number,
  ingredientNames: string[],
): ProductExplanation {
  const verdict: NutritiousVerdict =
    score >= 70 ? 'nutritivo' : score >= 45 ? 'moderado' : 'poco_nutritivo';

  const positiveFactors: string[] = [];
  const negativeFactors: string[] = [];
  const allergenAlerts: AllergenAlert[] = [];
  const glutenTriggers: string[] = [];
  const milkTriggers: string[] = [];

  const ingredientExplanations: IngredientExplanation[] = ingredientNames.map((rawName) => {
    const lower = rawName.toLowerCase();
    if (lower.includes('trigo') || lower.includes('avena') || lower.includes('gluten')) {
      glutenTriggers.push(rawName);
    }
    if (lower.includes('leche') || lower.includes('láct') || lower.includes('lact')) {
      milkTriggers.push(rawName);
    }
    if (lower.includes('caramelo') || lower.includes('e-129') || lower.includes('e150d') || lower.includes('e102')) {
      negativeFactors.push(`Contiene ${rawName}, un colorante artificial.`);
      return {
        raw_name: rawName,
        canonical_name: lower,
        kind: 'colorante',
        is_nutritious: false,
        nutritional_value: 'Sin aporte nutricional relevante.',
        why_explanation: 'Colorante usado con fines estéticos en productos ultraprocesados.',
        allergens: [],
        allergy_precautions: [],
        health_effects: 'Su consumo frecuente no aporta beneficios nutricionales.',
        source: 'curated_efsa_codex',
        known: true,
      };
    }
    if (lower.includes('benzoato') || lower.includes('conserva')) {
      negativeFactors.push(`Contiene ${rawName}, un conservante sintético.`);
      return {
        raw_name: rawName,
        canonical_name: lower,
        kind: 'conservante',
        is_nutritious: false,
        nutritional_value: 'Sin aporte nutricional.',
        why_explanation: 'Conservante añadido para prolongar la vida útil en anaquel.',
        allergens: [],
        allergy_precautions: [],
        health_effects: 'En exceso puede resultar irritante para personas sensibles.',
        source: 'curated_efsa_codex',
        known: true,
      };
    }
    if (lower.includes('jarabe') || lower.includes('azúcar') || lower.includes('azucar')) {
      negativeFactors.push(`Aporta azúcares añadidos (${rawName}).`);
      return {
        raw_name: rawName,
        canonical_name: lower,
        kind: 'riesgoso',
        is_nutritious: false,
        nutritional_value: 'Calorías rápidas sin fibra ni micronutrientes.',
        why_explanation: 'Endulzante añadido que eleva rápidamente la glucemia.',
        allergens: [],
        allergy_precautions: [],
        health_effects: 'Asociado a mayor riesgo metabólico cuando se consume en exceso.',
        source: 'curated_oms_fao',
        known: true,
      };
    }
    if (lower.includes('palma')) {
      negativeFactors.push(`Contiene ${rawName}, fuente de grasas saturadas.`);
      return {
        raw_name: rawName,
        canonical_name: 'aceite de palma',
        kind: 'ingrediente_culinario',
        is_nutritious: false,
        nutritional_value: 'Aporta principalmente grasas saturadas.',
        why_explanation: 'Grasa vegetal frecuente en ultraprocesados por su textura y estabilidad.',
        allergens: [],
        allergy_precautions: [],
        health_effects: 'Conviene moderar su consumo diario.',
        source: 'curated_oms_fao',
        known: true,
      };
    }
    if (lower.includes('sal') || lower.includes('citrato de sodio')) {
      return {
        raw_name: rawName,
        canonical_name: lower,
        kind: 'ingrediente_culinario',
        is_nutritious: null,
        nutritional_value: 'Aporta sodio.',
        why_explanation: 'Usado para potenciar sabor o regular acidez.',
        allergens: [],
        allergy_precautions: [],
        health_effects: 'El exceso de sodio favorece la elevación de la presión arterial.',
        source: 'curated_oms_fao',
        known: true,
      };
    }
    if (lower.includes('arroz blanco') || lower.includes('pulido')) {
      negativeFactors.push(
        `Contiene ${rawName}, un grano refinado de índice glucémico elevado.`,
      );
      return {
        raw_name: rawName,
        canonical_name: 'arroz blanco pulido',
        kind: 'ingrediente_culinario',
        is_nutritious: false,
        nutritional_value: 'Aporta carbohidratos simples con poca fibra tras el refinado.',
        why_explanation:
          'Grano refinado sin salvado ni germen; eleva la glucemia más rápido que el grano entero.',
        allergens: [],
        allergy_precautions: [],
        health_effects: 'Su consumo frecuente debe moderarse frente a opciones integrales.',
        source: 'curated_oms_fao',
        known: true,
      };
    }
    if (lower.includes('integral') || lower.includes('arándano') || lower.includes('cultivo')) {
      positiveFactors.push(`Incluye ${rawName}, un ingrediente de buen valor nutricional.`);
    }
    return {
      raw_name: rawName,
      canonical_name: lower,
      kind: 'alimento',
      is_nutritious: true,
      nutritional_value: 'Aporta energía y nutrientes propios del alimento base.',
      why_explanation: 'Ingrediente reconocido dentro de la formulación del producto.',
      allergens: lower.includes('leche') ? ['lacteos'] : lower.includes('trigo') ? ['gluten'] : [],
      allergy_precautions: lower.includes('leche')
        ? ['Evitar en caso de alergia a la proteína de la leche o intolerancia severa a la lactosa.']
        : lower.includes('trigo')
          ? ['Evitar en personas con enfermedad celíaca o sensibilidad al gluten.']
          : [],
      health_effects: 'Adecuado dentro de una alimentación equilibrada.',
      source: 'curated_oms_fao',
      known: true,
    };
  });

  if (glutenTriggers.length > 0) {
    allergenAlerts.push({
      allergen: 'gluten',
      label: 'Gluten',
      triggered_by: glutenTriggers,
      precautions: ['Evitar en personas con enfermedad celíaca o sensibilidad al gluten.'],
    });
  }
  if (milkTriggers.length > 0) {
    allergenAlerts.push({
      allergen: 'lacteos',
      label: 'Lácteos',
      triggered_by: milkTriggers,
      precautions: ['Evitar en caso de alergia a la leche o intolerancia a la lactosa.'],
    });
  }

  const summary =
    verdict === 'nutritivo'
      ? `${productName} presenta un perfil nutritivo favorable con ingredientes simples y pocos aditivos.`
      : verdict === 'moderado'
        ? `${productName} tiene un perfil moderado: conviene revisar el tamaño de la porción y los ingredientes a vigilar.`
        : `${productName} es poco nutritivo por la presencia de aditivos, colorantes o azúcares añadidos.`;

  return productExplanationSchema.parse({
    product_id: productId,
    product_name: productName,
    is_nutritious_verdict: verdict,
    summary,
    positive_factors: positiveFactors,
    negative_factors: negativeFactors,
    allergen_alerts: allergenAlerts,
    ingredient_explanations: ingredientExplanations,
  });
}

export function getMockImageUrl(imageId: string): string | null {
  return imageUrls.get(imageId) ?? null;
}
