# Arquitectura — IsFitNess

IsFitNess es una app social (web + mobile) donde los usuarios fotografían envases de productos; **Gemini Vision** extrae los ingredientes y la tabla nutricional; y un **motor determinista** con base de datos de ingredientes califica qué tan saludable es el producto (score 0-100 + ingredientes riesgosos), que luego puede compartirse en un feed social.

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

    PG[("PostgreSQL 16<br/>usuarios · posts · products · ingredients")]
    RD[("Redis 7<br/>cache feed + análisis + rate limit")]
    S3[("MinIO<br/>imágenes S3-compatible")]
    GEM["Gemini API (Vision)<br/>extracción con JSON mode"]

    WEB -->|HTTPS · REST + JWT| EDGE
    MOB -->|HTTPS · REST + JWT| EDGE
    EDGE --> PRES

    INFRA --> PG
    INFRA --> RD
    INFRA --> S3
    INFRA -->|HTTP| GEM
```

Regla de dependencias (hexagonal): `presentation → application → domain`, y `infrastructure` implementa los puertos que `domain` define. **Nada de `domain` importa FastAPI, SQLAlchemy, Redis ni ningún framework.** El motor de scoring vive en `domain` como función pura (ver `.docs/backend/scoring.md`).

**Monorepo (pnpm workspace):**

```
IsFitNess/
├── apps/
│   ├── api/        # Python 3.11 · FastAPI · SQLAlchemy 2 · Pydantic v2
│   ├── web/        # React 18 + TypeScript + Vite
│   └── mobile/     # React Native 0.76 + Expo SDK 52 + TypeScript
├── packages/
│   └── shared/     # contratos compartidos entre web y mobile (validación Zod, tipos)
├── docker-compose.yml   # postgres:16-alpine · redis:7-alpine · minio
└── .docs/         # architecture/ · backend/ · frontend/ · research/
```

Gemini no está en `docker-compose.yml`: es un servicio externo al que se accede por HTTP (`GeminiVisionClient`), y es el **único** componente no determinista del sistema; todo lo demás (scoring, matching, clasificación) es local y reproducible.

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
│   │   ├── product.py           # Product (con HealthScore embebido)
│   │   ├── ingredient.py        # Ingredient (BD de ingredientes)
│   │   └── health_score.py      # HealthScore (score 0-100, clasificación, warnings)
│   ├── ports/                   # Interfaces que el dominio define
│   │   ├── repositories.py      # UserRepository · PostRepository · CommentRepository
│   │   │                       #   LikeRepository · ProductRepository · IngredientRepository
│   │   ├── cache.py            # AnalysisCache · FeedCache
│   │   ├── storage.py           # ImageStorage (MinIO)
│   │   ├── vision.py           # VisionClient (extracción de datos del envase)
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

## 3. Flujo del análisis (foto → score)

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente web o mobile
    participant API as POST /api/v1/analysis
    participant S3 as MinioStorage
    participant G as GeminiVisionClient
    participant E as Motor determinista domain/scoring/engine.py
    participant R as Redis
    participant DB as PostgreSQL

    C->>API: multipart/form-data con imagen (jpeg/png/webp, comprimida a WebP en cliente, máx 8 MB)
    API->>S3: PUT imagen en bucket isfitness-media
    API->>G: prompt + imagen, response_mime_type = application/json
    G-->>API: JSON: product, ingredients, nutrition por porción
    API->>API: validar y normalizar ExtractedProductData (schemas Pydantic)
    API->>API: fingerprint = SHA-256 del JSON canónico extraído
    alt fingerprint en Redis
        API-->>C: 200 {analysis, cached: true} — sin re-puntuar
    else fingerprint nuevo
        API->>E: ExtractedProductData + IngredientRepository
        E->>E: matching de ingredientes contra la BD (reglas de .docs/backend/scoring.md)
        E->>E: score = clamp(50 + puntos_nutricionales − penalización_aditivos, 0, 100)
        E-->>API: HealthScore {score, classification, warnings}
        API->>DB: INSERT/SELECT Product por fingerprint (dedupe canónico)
        API->>R: SET analysis:{fingerprint} TTL 7 días
        API-->>C: 202 {analysis, cached: false}
    end
    opt Publicar al feed
        C->>API: POST /api/v1/posts {product_id, content}
        API->>DB: INSERT Post
        API-->>C: 201 {post}
    end
```

Puntos clave del flujo:

1. **La IA solo extrae datos.** Gemini Vision se invoca con *JSON mode* (`response_mime_type: application/json` + schema estricto: `product{name, brand}`, `ingredients[]`, `nutrition` por porción). Nunca decide el score.
2. **Huella de producto (`fingerprint`).** SHA-256 sobre el JSON canónico (nombre+marca normalizados, ingredientes ordenados, nutrición por porción redondeada a 1 decimal). Dos fotos distintas del mismo producto producen la misma huella → mismo `Product` en la BD y cache hit en Redis (`analysis:{fingerprint}`, TTL 7 días). Respuesta `200 cached: true` si es hit, `202 cached: false` si se acaba de analizar.
3. **Motor determinista.** `engine.py` es una función pura: entrada (`ExtractedProductData` + lista de `Ingredient`) → salida (`HealthScore`). Sin llamadas de red, sin aleatoriedad, aritmética `Decimal`. El caso de uso `ScoreProduct` solo carga la tabla `ingredients` y llama a la función. Diseño completo en `.docs/backend/scoring.md`.
4. **Publicación opcional.** El cliente recibe `analysis.product.id` y decide si crear un `Post` que lo referencie. El post usa el `Product` canónico deduplicado por huella, no una copia.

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
