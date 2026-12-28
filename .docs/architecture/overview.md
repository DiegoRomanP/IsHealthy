# Arquitectura — IsFitNess

IsFitNess es una app social (web + mobile) donde los usuarios fotografían envases de productos; una **cascada gratuita de 5 etapas** (caché SHA-256/pHash → código de barras/Open Food Facts → SigLIP 2 + `pgvector` HNSW → RT-DETR/YOLOX + RapidOCR PP-OCRv5 → fallback VLM conectable) extrae ingredientes, tabla nutricional y claims frontales; y un **motor determinista** con catálogo de 125 ingredientes audita claims engañosos, estima grupo NOVA (1..4) y califica qué tan saludable es el producto (score 0-100 + alertas), que luego puede verificarse y compartirse en un feed social. Ver [ADR-0001](./adr-0001-free-ocr-cascade.md).

**Metas no funcionales:** ~1000 usuarios, tiempos de carga bajos, mismo contrato de API y mismos patrones en web y mobile.

---

## 1. Diagrama general

```mermaid
flowchart TB
    WEB["Web · React 18 + TypeScript (Vite)"]
    MOB["Mobile · React Native + Expo + TypeScript"]
    EDGE["Nginx / CDN · TLS, gzip/brotli, assets estáticos"]

    subgraph API["apps/api · FastAPI · arquitectura hexagonal"]
        direction TB
        PRES["presentation/ · routers FastAPI<br/>auth · feed · posts · comments · analysis · products"]
        APP["application/ · casos de uso + DTOs<br/>RegisterUser · LoginUser · CreatePost · GetFeed<br/>CommentOnPost · LikePost · AnalyzeProductPhoto · ScoreProduct"]
        DOM["domain/ · entidades puras + puertos<br/>User · Post · Comment · Like · Product · Ingredient · HealthScore"]
        INFRA["infrastructure/ · adaptadores<br/>SQLAlchemy repos · Redis cache · MinIO storage<br/>GeminiVisionClient · JWT auth"]
        PRES --> APP
        APP --> DOM
        INFRA -.->|implementa puertos| DOM
    end

    PG[("PostgreSQL 16 + pgvector<br/>usuarios · posts · products · embeddings · verifications · jobs")]
    RD[("Redis 7<br/>cache · rate limit · Redis Streams / ARQ")]
    S3[("MinIO<br/>imágenes S3-compatible")]
    WRK["apps/ocr-worker · CPU-first<br/>Barcode · SigLIP 2 ONNX · RT-DETR/YOLOX · RapidOCR PP-OCRv5"]
    OFF["Open Food Facts API<br/>fallback por código de barras"]
    VLM["VLM conectable (opcional)<br/>PaddleOCR-VL / Qwen2.5-VL-3B"]

    WEB -->|HTTPS · REST + JWT + SSE| EDGE
    MOB -->|HTTPS · REST + JWT + SSE| EDGE
    EDGE --> PRES

    INFRA --> PG
    INFRA --> RD
    INFRA --> S3
    INFRA -->|enqueue/events| RD
    RD --> WRK
    WRK --> PG
    WRK --> S3
    WRK -->|HTTP| OFF
    WRK -.->|fallback| VLM
```

Regla de dependencias (hexagonal): `presentation → application → domain`, y `infrastructure` implementa los puertos que `domain` define. **Nada de `domain` importa FastAPI, SQLAlchemy, Redis ni ningún framework.** El motor de scoring vive en `domain` como función pura (ver `.docs/backend/scoring.md`).

**Monorepo (pnpm workspace):**

```
IsFitNess/
├── apps/
│   ├── api/        # Python 3.11 · FastAPI · SQLAlchemy 2 · Pydantic v2
│   ├── ocr-worker/ # Worker asíncrono CPU-first (Redis Streams/ARQ, ONNX, RapidOCR)
│   ├── web/        # React 18 + TypeScript + Vite
│   └── mobile/     # React Native 0.76 + Expo SDK 52 + TypeScript
├── packages/
│   └── shared/     # contratos compartidos entre web y mobile (validación Zod, tipos)
├── docker-compose.yml   # pgvector/pgvector:pg16 · redis:7-alpine · minio · ocr-worker (profile worker)
└── .docs/         # architecture/ · backend/ · frontend/ · research/
```

El servicio `ocr-worker` se ejecuta bajo el perfil `worker` en `docker-compose.yml` para mantener ligera la API HTTP. Todo modelo de visión solo extrae o indexa señales; el scoring, la clasificación NOVA y la auditoría de claims son funciones puras deterministas en `domain/`.

---

## 2. Backend — layout hexagonal

`apps/api/src/isfitness/`:

```
apps/api/src/isfitness/
├── domain/                      # Núcleo puro, sin dependencias externas
│   ├── entities/
│   │   ├── user.py              # User
│   │   ├── post.py              # Post
│   │   ├── comment.py           # Comment
│   │   ├── like.py               # Like
│   │   ├── product.py           # Product (con HealthScore, ClaimAlert, NOVA, metadata v2)
│   │   ├── ingredient.py        # Ingredient (BD de 125 ingredientes)
│   │   ├── claim_alert.py       # ClaimAlert (auditoría determinista de claims)
│   │   ├── verification.py      # ProductVerification · VerificationSummary
│   │   ├── analysis_job.py      # VisualCandidate · AnalysisJob
│   │   └── health_score.py      # HealthScore (score 0-100, clasificación, warnings)
│   ├── ports/                   # Interfaces que el dominio define
│   │   ├── repositories.py      # User · Post · Comment · Like · Product · Ingredient
│   │   │                       #   ProductVerificationRepository · AnalysisJobRepository
│   │   ├── cache.py            # AnalysisCache · FeedCache
│   │   ├── storage.py           # ImageStorage (MinIO)
│   │   ├── extractor.py         # ProductExtractor + ExtractedProductData
│   │   ├── vision_pipeline.py   # BarcodeReader · RegionDetector · OcrEngine · VisualEmbedder · PerceptualHasher
│   │   ├── visual_index.py      # VisualIndexRepository (pgvector HNSW / pHash)
│   │   ├── open_food_facts.py   # OpenFoodFactsClient
│   │   ├── job_queue.py         # AnalysisJobQueue (enqueue / publish_event / subscribe_events)
│   │   └── hasher.py            # PasswordHasher
│   └── scoring/
│       └── engine.py            # Motor determinista: misma entrada → mismo score
│                               #   Entrada: ExtractedProductData + lista[Ingredient] (pura, sin red)
└── application/                 # Casos de uso, orquestación
    ├── use_cases/
    │   ├── register_user.py     # RegisterUser
    │   ├── login_user.py        # LoginUser
    │   ├── create_post.py       # CreatePost
    │   ├── get_feed.py          # GetFeed (cursor pagination)
    │   ├── comment_on_post.py   # CommentOnPost
    │   ├── like_post.py         # LikePost
    │   ├── analyze_product_photo.py  # AnalyzeProductPhoto: subida → extracción → ScoreProduct → cache
    │   └── score_product.py     # ScoreProduct: carga IngredientRepository → engine.py
    ├── dtos/                    # DTOs planos de entrada/salida de casos de uso
    └── errors.py                # Excepciones de dominio (NotFoundError, AlreadyExistsError, RateLimitedError…)
├── infrastructure/              # Adaptadores concretos
│   ├── persistence/             # Modelos SQLAlchemy 2 + repositorios (implementan ports/repositories.py)
│   ├── cache/                   # RedisCache (cache-aside para feed y análisis)
│   ├── storage/                 # MinioStorage (implementa ports/storage.py)
│   ├── vision/                  # GeminiVisionClient (implementa ports/vision.py, JSON mode)
│   ├── auth/                    # JWT (python-jose) + PasswordHasher (passlib/bcrypt)
│   └── config.py                # Settings (pydantic-settings) + wiring de dependencias
└── presentation/                # Capa HTTP
    ├── routers/
    │   ├── auth.py              # POST /auth/register · POST /auth/login · GET /auth/me
    │   ├── feed.py              # GET /feed
    │   ├── posts.py             # POST /posts · GET /posts/{id} · DELETE /posts/{id}
    │   ├── comments.py          # GET/POST /posts/{id}/comments
    │   ├── analysis.py          # POST /analysis (multipart) + POST /posts/{id}/like + DELETE
    │   └── products.py          # GET /products/{id} · GET /products?q=
    ├── schemas/                 # Pydantic v2 — espejo exacto de .docs/backend/api.md
    └── dependencies.py          # DI: current_user, repos, use cases (FastAPI Depends)
```

```mermaid
flowchart LR
    subgraph PRES["presentation/"]
        RT["routers + schemas Pydantic"]
    end
    subgraph APP["application/"]
        UC["casos de uso + DTOs"]
    end
    subgraph DOM["domain/"]
        ENT["entidades puras"]
        PRT["puertos (interfaces)"]
        ENG["motor de scoring (puro)"]
    end
    subgraph INFRA["infrastructure/"]
        REPO["repositorios SQLAlchemy"]
        CCH["cache Redis"]
        STO["storage MinIO"]
        GV["GeminiVisionClient"]
        JW["JWT auth"]
    end
    RT -->|Depends inyecta| UC
    UC --> ENT
    UC --> ENG
    REPO -->|implementa| PRT
    CCH -->|implementa| PRT
    STO -->|implementa| PRT
    GV -->|implementa| PRT
    JW -->|implementa| PRT
```

**Mapeo routers ↔ casos de uso:**

| Router | Caso(s) de uso |
|---|---|
| `auth.py` | RegisterUser, LoginUser (+ GET /me con `current_user`) |
| `feed.py` | GetFeed |
| `posts.py` | CreatePost (+ GET/DELETE con `PostRepository`) |
| `comments.py` | CommentOnPost (+ GET con `CommentRepository`) |
| `analysis.py` | AnalyzeProductPhoto (+ likes: LikePost / UnlikePost) |
| `products.py` | `ProductRepository` (GET por id, búsqueda por q) |

---

## 3. Flujo del análisis v2 (cascada de 5 etapas)

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente web o mobile
    participant API as POST /api/v1/analysis
    participant R as Redis / Streams
    participant DB as PostgreSQL + pgvector
    participant S3 as MinioStorage
    participant W as ocr-worker
    participant E as Motor determinista + Claims Auditor

    C->>API: multipart image (+ barcode opcional, force_ocr=false)
    API->>S3: PUT imagen en bucket isfitness-media
    API->>R: Etapa 1: lookup SHA-256 / pHash
    alt cache hit
        API-->>C: 200 {analysis, cached: true, recognition_source: "cache"}
    else barcode provisto o detectado
        API->>DB: Etapa 2: lookup products.barcode (o fallback Open Food Facts)
        API-->>C: 200 {analysis, cached: true/false, recognition_source: "barcode" | "open_food_facts"}
    else !force_ocr y embedding visual coincide
        API->>DB: Etapa 3: SigLIP 2 + pgvector HNSW
        API-->>C: 200 {analysis, candidates[], requires_confirmation, disclaimer, recognition_source: "visual"}
    else OCR asíncrono requerido
        API->>DB: INSERT analysis_jobs (status: "queued")
        API->>R: ENQUEUE payload en Redis Streams / ARQ
        API-->>C: 202 {job_id, status: "queued"}
        C->>API: GET /api/v1/analysis/jobs/{job_id}/stream (SSE)
        W->>S3: GET imagen
        W->>W: Etapa 4: RT-DETR/YOLOX + RapidOCR PP-OCRv5
        opt ocr_confidence bajo
            W->>W: Etapa 5: fallback VLM conectable
        end
        W->>E: Scoring + NOVA + Claims Auditor
        W->>DB: Upsert Product + ProductVisualEmbedding + update analysis_jobs
        W->>R: PUBLISH evento de estado
        API-->>C: SSE event completed / needs_confirmation
    end
```

Puntos clave del flujo v2:

1. **Fast-path (`200`) vs asíncrono (`202`):** cache exacto, código de barras y matches visuales confiables responden `200`; cuando se requiere OCR en CPU se devuelve `202` con `job_id`, observable vía `GET /api/v1/analysis/jobs/{job_id}` o SSE (`/stream`).
2. **Transparencia visual:** todo match visual incluye `confidence`, `disclaimer` obligatorio y `requires_confirmation`. El cliente puede confirmar (`action: "confirm"`) o pedir re-análisis (`action: "force_ocr"`) en `POST /api/v1/analysis/jobs/{job_id}/confirm`.
3. **Motor determinista + Claims Auditor:** `domain/scoring/` calcula score (`0..100`), `nova_group` (`1..4`) y `claim_alerts[]` de forma pura y reproducible.
4. **Verificación comunitaria y alertas sociales:** los usuarios pueden enviar veredictos en `POST /api/v1/products/{id}/verify`, consultar `GET /api/v1/products/{id}/alternatives` y publicar posts tipados (`warning`, `misleading_claim`, `review`, `alternative`, `discovery`).

---

## 4. Frontends — feature-based (web y mobile)

Ambos frontends comparten **layout, patrones y contrato**; solo cambia el runtime (DOM vs React Native):

```
src/                      # apps/web y apps/mobile (misma estructura)
├── features/             # Una carpeta por feature vertical
│   ├── auth/             #   componentes + hooks + api de la feature
│   ├── feed/
│   ├── posts/
│   ├── analysis/
│   └── products/
├── hooks/                # Hooks transversales (useAuth, useCamera, useDebounce)
├── services/
│   └── api/              # fetch wrapper con Bearer token + Zod schemas + TanStack Query client
├── components/
│   └── ui/               # Primitivas compartidas (Button, Card, Badge, ScoreRing, Sheet, Avatar)
└── lib/                  # utilidades puras (formato de fechas, score→color)
```

- **Estado de servidor: TanStack Query** en ambos frontends (no Redux global): cada endpoint de `.docs/backend/api.md` es una query key (`['feed', cursor]`, `['post', id]`, `['analysis', fingerprint]`) con `staleTime` por recurso. El estado local efímero (formularios) es `useState`/hooks de feature.
- **Responsive mobile-first:** el diseño se define para 360px y se escala por breakpoints (web) y por dimensiones nativas (mobile). Componentes `ui/` con la misma API en ambos runtimes.
- **`packages/shared`** aloja los schemas Zod y tipos TypeScript derivados del contrato (`.docs/backend/api.md`), consumidos por web y mobile para validar respuestas en runtime; evita divergencia entre clientes.
- **Validación:** Pydantic v2 (server) es la autoridad; Zod (client) refleja los mismos shapes para validar respuestas y formularios. Ambos derivan de `.docs/backend/api.md` como única fuente de verdad (OpenAPI-first).

---

## 5. Patrones transversales

| Patrón | Aplicación en IsFitNess |
|---|---|
| **Repository** | `domain/ports/repositories.py` define interfaces; `infrastructure/persistence/` las implementa con SQLAlchemy 2. Los casos de uso solo conocen los puertos. |
| **DI con `Depends`** | `presentation/dependencies.py` construye repos, cache, storage, vision y casos de uso con `Depends`, inyectados en los routers. Ningún router instancia un adaptador directamente. |
| **Pydantic (server) + Zod (client)** | Request/response schemas en `presentation/schemas/` (Pydantic v2); espejo Zod en `packages/shared`. Contrato único: `.docs/backend/api.md`. |
| **Cache-aside** | Los casos de uso consultan Redis primero; si hay miss, consultan la BD y repueblan Redis con TTL. Invalidación por TTL corto (feed) o por huella estable (análisis). |
| **Optimistic updates** | TanStack Query muta la UI antes de la respuesta (like, comment) y hace rollback automático si el servidor responde error. |
| **Cursor pagination** | Todas las listas (feed, comentarios, productos) usan keyset `(created_at DESC, id DESC)` con `next_cursor` opaco; sin OFFSET. Detalle en `.docs/backend/api.md`. |

---

## 6. Estrategia de rendimiento

Caché en capas (de la petición a la BD):

| Capa | Mecanismo | Valores |
|---|---|---|
| L1 · Cliente | TanStack Query `staleTime` (feed 30 s, post 60 s, análisis ∞ — es determinista) | evita re-fetch al navegar |
| L2 · Servidor | Redis cache-aside: `feed:v{version}:viewer={viewer_id}:cursor={cursor}:limit={limit}` TTL 30 s (la página cachea `liked_by_me`, por eso la clave incluye al solicitante); `analysis:{fingerprint}` TTL 7 días; `products:{id}` TTL 1 h | evita SQL repetitivo y re-Gemini por huella |
| L3 · Base de datos | Índices: `posts (created_at DESC, id DESC)`, `posts (user_id, created_at DESC)`, `comments (post_id, created_at DESC, id DESC)`, `likes (post_id, user_id) UNIQUE`, `products (fingerprint) UNIQUE`, `products (lower(name))` + trigram GIN para `q=`, `ingredients (name) UNIQUE` + GIN en `aliases` | keyset scan O(log n) |
| Rate limit | Contador Redis por usuario: análisis 10/hora, auth 30/hora | 429 RATE_LIMITED |

Además:

- **Code-splitting:** `React.lazy` por ruta (web); en mobile, `@react-native-async-storage` + navegación lazy por screen. Los bundles de web se dividen por feature.
- **Imágenes WebP:** el cliente convierte y comprime a WebP **antes** de subir (canvas en web, `expo-image-manipulator` en mobile): máx 1600 px de lado mayor, calidad 80, límite 8 MB verificado también server-side (413 PAYLOAD_TOO_LARGE). Redis cachea por huella, MinIO sirve el objeto una sola vez por imagen.
- **Compresión HTTP:** gzip/brotli en Nginx para JSON y assets estáticos.
- **Costo de Gemini acotado:** el cache por huella de producto garantiza que dos fotos del mismo producto no re-puntuen; el motor es local y barato (una sola vez por huella nueva).

Con este presupuesto, el pico de ~1000 usuarios se sirve mayoritariamente desde L1/L2; PostgreSQL solo ve tráfico de miss + escrituras de interacción social (post, like, comment).

---

## 7. Arquitectura objetivo AWS Serverless Always Free

Para despliegue en nube sin costos fijos de PostgreSQL ni Redis, el backend selecciona `DB_BACKEND=dynamodb` mediante `infra/aws/template.yaml` (AWS SAM, `python3.11`, `arm64`):

- **DynamoDB Single-Table (`IsFitNessTable`):** modo `PROVISIONED` con presupuesto exacto **Always Free de 25 RCU / 25 WCU totales** sumando tabla base y todos los GSIs:
  - Tabla base (`PK`, `SK`): `10 RCU / 10 WCU`
  - `GSI1` (`GSI1PK`, `GSI1SK`): `7 RCU / 7 WCU`
  - `GSI2` (`GSI2PK`, `GSI2SK`): `4 RCU / 4 WCU`
  - `GSI3` (`GSI3PK`, `GSI3SK`): `4 RCU / 4 WCU`
  - `TimeToLiveSpecification` habilitado en el atributo `ttl` (los adaptadores filtran `ttl <= now` en lectura para cubrir el retraso de hasta 48 h de AWS).
- **Direct-to-S3 Presigned PUT + CloudFront OAC + WebP thumbnails:**
  - El cliente solicita una URL prefirmada en `POST /api/v1/images/presign` y sube directo a `uploads/pending/` (con CORS restringido a `AllowedOrigin` y lifecycle de expiración de 1 día).
  - `MediaProcessorFunction` (`512 MB`, `15 s`, `DynamoDBCrudPolicy` + `S3CrudPolicy`) procesa `s3:ObjectCreated:*` en `uploads/pending/`, valida y genera miniaturas WebP bajo `media/`.
  - `MediaBucket` permanece privado (`BlockPublicPolicy: true`) y se sirve únicamente a través de `MediaDistribution` (`AWS::CloudFront::Distribution`, `PriceClass_100`, `CachingOptimized`, `redirect-to-https`) con `MediaOAC` (`sigv4`, `always`) y `MediaBucketPolicy` condicionada por `AWS:SourceArn`.
- **SQS async fallback (`AnalysisQueue` + `AnalysisDeadLetterQueue`):**
  - `OcrFallbackFunction` (`1024 MB`, `45 s`, handler `ocr_worker.sqs_handler.lambda_handler`) consume mensajes SQS con `BatchSize: 1` y `ReportBatchItemFailures`.
  - Si el análisis excede el presupuesto cloud, `ApiFunction` (`512 MB`, `15 s`, `CLOUDFRONT_DOMAIN`, `TRUST_X_FORWARDED_FOR=true`) responde `202` y encola en SQS.
- **Presupuestos de tiempo OCR:**
  - **Mobile on-device:** aborta a los `2.5 s` si no logra extraer texto suficiente y degrada al flujo cloud.
  - **Cloud fallback:** tope de `6.0 s` (`ANALYSIS_CLOUD_TIMEOUT_S=6.0`, `asyncio.wait_for`) antes de degradar a `202` + SQS.
- **Observabilidad y resguardo de costos:** `AWS::Logs::LogGroup` explícitos con `RetentionInDays: 14` para `ApiFunction`, `MediaProcessorFunction` y `OcrFallbackFunction`, además de `AWS::Budgets::Budget` con `AlertEmail` validado sin valor por defecto `example.com`.
