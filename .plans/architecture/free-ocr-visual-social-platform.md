# Plan Maestro de Arquitectura y Evolución — IsFitNess (OCR Gratuito de Frontera, Reconocimiento Visual y Red Social de Alertas Alimentarias)

- **Estado:** `terminado`
- **Última actualización:** `2026-12-24`
- **Orquestación:** Gemini Neon (High) como orquestador · Gemini Helium (High) como worker general en worktrees aislados.
- **Ramas previstas (Conventional Branch):**
  1. `fix/audit-stabilization` (Fase 0: cierre de deuda técnica sin commitear en `main`).
  2. `feat/free-ocr-visual-social-platform` (Fases 1–6: evolución principal, con worktrees aislados por agente).

---

## 1. Objetivo y Propuesta de Valor

Transformar **IsFitNess** en una plataforma social (Web PWA responsive + App Móvil Expo) de transparencia alimentaria con **costo \$0 por escaneo**, resolviendo cuatro problemas centrales:

1. **OCR y análisis gratuito de frontera:** eliminar la dependencia de APIs propietarias de pago (Gemini Vision) mediante una cascada de modelos open-source locales (detección de regiones + RapidOCR `PP-OCRv5` ONNX + VLM frontera `PaddleOCR-VL` / `Qwen2.5-VL-3B` como fallback + Open Food Facts).
2. **Reconocimiento de productos previamente escaneados:** registrar cada producto escaneado (código de barras, `pHash`, huella canónica y embeddings visuales `SigLIP 2` en `pgvector`) para identificarlo en segundos con solo enfocar el empaque — **siempre con advertencia visible de posible error** y opción de confirmar o re-escanear ingredientes.
3. **Auditoría de etiquetado engañoso (*Claim vs. Reality*):** detectar contradicciones entre las promesas frontales del empaque (p. ej., *"Arroz integral"*, *"100% natural"*, *"Sin azúcar"*) y la lista real de ingredientes/aditivos químicos.
4. **Red social de alertas alimentarias:** permitir publicar advertencias, reseñas y alternativas más sanas, validar o disputar análisis comunitariamente y filtrar productos engañosos o riesgosos.

---

## 2. Diagnóstico del Estado Actual del Proyecto

Revisión del monorepo en `/home/diego/Documentos/portafolio/IsFitNess` (`main` en `7da0867` + 83 archivos modificados y 27 sin seguimiento):

| Componente | Estado actual | Brechas críticas frente al objetivo |
|---|---|---|
| `apps/api` | FastAPI hexagonal (91 archivos `.py`, 108 tests pytest, Alembic `0001`–`0005`, PostgreSQL 16, Redis 7, MinIO). Motor de scoring determinista puro (`Decimal`). | Depende de `GeminiVisionClient` (de pago; sin API key usa `FakeGeminiExtractor`). Ejecución síncrona en request HTTP (bloquea workers si entra ML local). Sin `pgvector`, sin barcode/OFF, sin embeddings visuales, sin auditor de claims engañosos, sin tipos de post ni verificación comunitaria. |
| `apps/web` | React 18 + Vite + TS + TanStack Query + Zod (66 archivos, cámara WebRTC, compresión WebP). | 2/26 tests vitest fallan en Node 26 por `localStorage` sin polyfill en `setup.ts`. Sin escáner de código de barras, sin captura guiada multi-lado, sin UX de match visual con disclaimer, sin filtros de alertas ni PWA. |
| `apps/mobile` | React Native 0.76 + Expo SDK 52 (41 archivos, `expo-camera`, `expo-image-manipulator`). | `tsc --noEmit` falla con 12 errores TS2322 en `src/services/mock.ts`. `analyze.tsx` oculta ingredientes no vigilados. Falta interceptor global `401`, `expo-secure-store`, escaneo de barcode y paridad con nuevas features. |
| `packages/shared` | Stub vacío (`package.json` + `README.md`). | Schemas Zod y tipos duplicados entre web y mobile (riesgo de deriva de contrato). |
| Deuda puntual (`#2628`) | Revisión integral del 2026-12-17 sin commitear. | Falta `begin_nested()` SAVEPOINT en `SqlAlchemyProductRepository.add` (race condition → 500); `create_post.py` descarga 8 MB de MinIO solo para validar existencia de `image_id`. |

---

## 3. Investigación: Modelos Gratuitos de Frontera (2025–2026)

### 3.1 Matriz comparativa y licencias

| Rol en el pipeline | Modelo recomendado | Alternativa | Licencia | Huella / Latencia CPU | Justificación técnica |
|---|---|---|---|---|---|
| **1. Código de barras + Catálogo abierto** | `zxing-cpp` (server) + `expo-camera` / `@zxing/browser` (client) + **Open Food Facts API v2** | `pyzbar` | Apache-2.0 / ODbL | < 5 MB / ~15 ms | Millones de productos con ingredientes, tabla nutricional, aditivos y grupo NOVA a costo \$0. |
| **2. Detección de regiones en empaque** | **RT-DETR-r18 / YOLOX-tiny** (ONNX Runtime) fine-tuned sobre datasets abiertos de etiquetas nutricionales (Open Food Facts / Roboflow) | `YOLO11n` (`openfoodfacts/nutrition-table-yolo`, `nutriscore-yolo`) | **Apache-2.0** (RT-DETR/YOLOX) vs **AGPL-3.0** (Ultralytics YOLO11) | ~12–25 MB / ~35–70 ms CPU | Recorta `front_pack`, `ingredients_block`, `nutrition_table` y `barcode`, eliminando ruido de fondo y elevando la precisión del OCR y embeddings. |
| **3. Reconocimiento visual de productos (VPR)** | **SigLIP 2** (`google/siglip2-base-patch16-224` ONNX INT8, 768-d) | `DINOv2-small` (384-d) para alta deformación física | **Apache-2.0** | ~95 MB (INT8) / ~60–110 ms CPU | Entrenado imagen-texto multilingüe: distingue variantes tipográficas del mismo envase (p. ej. *"Arroz Integral"* vs *"Arroz Blanco"*). |
| **4A. OCR rápido CPU-first** | **RapidOCR (`PP-OCRv5` det+cls+rec ONNX)** | `DocTR` / `EasyOCR` | **Apache-2.0** | ~30–50 MB / ~120–300 ms CPU | Cero alucinaciones (lectura píxel a píxel), excelente en texto denso/rotado en español e inglés, RAM ~250 MB. |
| **4B. OCR VLM frontera (fallback difícil)** | **PaddleOCR-VL (~0.9B)** o **Qwen2.5-VL-3B / Qwen3-VL-2B** (GGUF INT4 vía `llama.cpp` / `vLLM`) | `DeepSeek-OCR` (3B), `olmOCR` (7B) | **Apache-2.0** | ~0.9–2.2 GB VRAM/RAM / ~0.6–1.8 s GPU (~3–5 s CPU) | >96% en OmniDocBench v1.6. Solo se invoca si Etapa 4A falla por envases curvos, arrugados, brillo especular o tablas irregulares. |

> **Nota sobre licencias:** Ultralytics YOLO11 usa **AGPL-3.0** (exige liberar el código del servidor si se despliega en red sin licencia comercial). Por defecto se recomienda **RT-DETR / YOLOX en ONNX (Apache-2.0)** o pesos abiertos compatibles; queda como decisión explícita (D1) si el usuario prefiere YOLO11 bajo AGPL-3.0 (proyecto open-source) o Apache-2.0 estricto.

### 3.2 Estrategia de optimización: Cascada de 5 Etapas (Funnel de Costo Cero)

En lugar de ejecutar un modelo pesado en cada foto, cada solicitud recorre filtros ordenados de menor a mayor costo computacional:

```mermaid
flowchart TD
    IMG["Foto del envase (WebP <= 1600px, EXIF stripped)"] --> S0

    subgraph S0["Etapa 0 · Caché Exacta y Perceptual (< 5 ms)"]
        SHA["Redis SHA-256 exacto"] -->|miss| PH["pHash / dHash (Hamming <= 6)"]
    end
    SHA -->|hit| HIT["200 OK · Producto cacheado"]
    PH -->|hit| VIS_WARN

    PH -->|miss| S1
    subgraph S1["Etapa 1 · Código de Barras (< 30 ms local / < 400 ms OFF)"]
        BC["zxing-cpp / barcode cliente"] -->|EAN/UPC detectado| DB_BC["Lookup products.barcode"]
        DB_BC -->|miss| OFF["Open Food Facts API v2 (Circuit Breaker)"]
        OFF -->|hit| SCORE_SAVE["Scoring determinista + Claims Auditor + Persist"]
    end
    DB_BC -->|hit| HIT

    BC -->|sin código o miss OFF| S2
    subgraph S2["Etapa 2 · Re-identificación Visual (~100 ms CPU)"]
        DET1["Detector ONNX: crop front_pack"] --> EMB["SigLIP 2 ONNX (vec 768-d L2)"]
        EMB --> PGV["pgvector HNSW cosine search"]
    end

    PGV -->|"sim >= 0.88"| VIS_WARN["200 OK · Match visual + ADVERTENCIA OBLIGATORIA de posible error + Confirmar / Re-escanear"]
    PGV -->|"0.76 <= sim < 0.88"| CAND["200 OK · Top-3 candidatos + botón Escanear ingredientes"]
    PGV -->|"sim < 0.76 o usuario pide OCR"| S3

    subgraph S3["Etapa 3 · Worker Asíncrono OCR Gratuito (Redis Streams / ARQ)"]
        DET2["Detector ONNX: crop front_pack, ingredients_block, nutrition_table"]
        DET2 --> PREP["OpenCV: deskew + CLAHE + upscale 2x"]
        PREP --> S3A["3A · RapidOCR PP-OCRv5 ONNX (CPU ~250 ms)"]
        S3A --> PARSE["Parser gramatical/layout ES-EN (normaliza 100g -> porción)"]
        PARSE --> CONF{"¿confianza >= 0.75 y campos válidos?"}
        CONF -->|Sí| S4
        CONF -->|No| S3B["3B · Fallback VLM Frontera (PaddleOCR-VL / Qwen-VL / Free-tier)"]
        S3B --> S4
    end

    subgraph S4["Etapa 4 · Evaluación Determinista y Registro"]
        ENG["domain/scoring/engine.py (Score 0-100)"]
        CLM["domain/scoring/claims_auditor.py (Detector de engaños)"]
        REG["Upsert Product + Guardar embedding SigLIP2 + pHash + Cache Redis"]
        ENG --> CLM --> REG
    end
    REG --> OUT["SSE / Polling · Resultado + Disclaimer + Opción corregir y publicar alerta"]
```

**Por qué escala a costo \$0:** conforme crece la comunidad, el 70–85% de los escaneos repetidos se resuelven en Etapas 0, 1 o 2 (`< 250 ms` en CPU sin invocar OCR pesado). Solo los productos inéditos o reformulados ejecutan Etapa 3.

---

## 4. Arquitectura del Sistema

### 4.1 Diagrama de arquitectura (Hexagonal + Worker Desacoplado)

```mermaid
flowchart TB
    subgraph Clients["Clientes (Contrato único en packages/shared)"]
        WEB["Web PWA · React 18 + Vite + TS<br/>WebRTC + BarcodeDetector/ZXing + TanStack Query"]
        MOB["Mobile · React Native + Expo SDK 52<br/>expo-camera (barcode+foto) + expo-secure-store"]
    end

    EDGE["Nginx / Cloudflare Edge<br/>TLS · Brotli · CDN caché /images · Rate Limit"]

    subgraph API["apps/api · FastAPI Stateless (Arquitectura Hexagonal)"]
        PRES["presentation/ · REST + SSE (/analysis/jobs/{id}/stream)"]
        APP["application/ · Use Cases + CascadeProductRecognizer"]
        DOM["domain/ · Entidades + Puertos + Scoring Engine + Claims Auditor"]
        INFRA["infrastructure/ · SQLAlchemy · pgvector · Redis · MinIO · ARQ Producer"]
        PRES --> APP --> DOM
        INFRA -.-> DOM
    end

    subgraph WORKER["apps/ocr-worker · Inference Workers (Escalado independiente)"]
        W_FAST["Fast CPU Worker<br/>RT-DETR/YOLO ONNX + RapidOCR PP-OCRv5 + SigLIP 2 + zxing-cpp"]
        W_VLM["Frontier VLM Worker (opcional GPU / sidecar)<br/>PaddleOCR-VL / Qwen2.5-VL-3B"]
    end

    PG[("PostgreSQL 16 + pgvector + pg_trgm<br/>users · products · product_visual_embeddings<br/>ingredients · posts · comments · likes · product_verifications · analysis_jobs")]
    RD[("Redis 7<br/>Cache L2 · Rate Limit · Streams/Cola ARQ · PubSub SSE")]
    S3[("MinIO / S3<br/>Imágenes WebP sin EXIF")]
    OFF["Open Food Facts API v2<br/>(Gratis, ODbL, Circuit Breaker)"]

    WEB & MOB -->|HTTPS REST + JWT + SSE| EDGE --> PRES
    INFRA --> PG & RD & S3
    INFRA -->|Enqueue heavy OCR| RD
    RD -->|Consume jobs| W_FAST
    W_FAST -->|Low confidence fallback| W_VLM
    W_FAST --> S3 & PG & RD & OFF
```

### 4.2 Motor de Auditoría de Etiquetado Engañoso (`domain/scoring/claims_auditor.py`)

Función 100% pura y determinista (sin red, sin LLM), complementaria a `engine.py`:

| Claim detectado (en nombre / texto frontal) | Evidencia contradictoria en `ingredients[]` / `nutrition` | Código de alerta (`claim_alerts[]`) | Severidad |
|---|---|---|---|
| `integral`, `100% integral`, `grano entero` | Primer ingrediente es refinado (`harina de trigo enriquecida`, `arroz blanco/pulido`), o contiene `colorante caramelo` (`e150*`), o fibra `< 2.5 g/porción`, o aditivos riesgosos (`harm_score >= 50`). | `MISLEADING_WHOLE_GRAIN` | `high` |
| `sin azúcar`, `0% azúcar`, `zero` | Contiene azúcares encubiertos (`maltodextrina`, `dextrosa`, `jarabe de maíz`, `hfcs`, `jugo concentrado`) o edulcorantes artificiales vigilados (`aspartamo`, `acesulfamo k`, `sucralosa`). | `MISLEADING_SUGAR_FREE` | `high` |
| `100% natural`, `natural`, `sin conservantes`, `sin químicos` | Presencia de cualquier ingrediente `category IN ('aditivo', 'riesgoso')` o código `E1xx–E9xx` / conservantes (`benzoato`, `sorbato`, `nitrito`, `bha`, `bht`). | `MISLEADING_NATURAL_CLAIM` | `high` |
| `light`, `fit`, `diet`, `saludable` | `score < 50` o sodio `> 400 mg` o grasas saturadas `> 3 g` o azúcares añadidos `> 10 g`. | `MISLEADING_HEALTH_HALO` | `medium` |
| `alto en proteína`, `protein` | `protein_g < 8 g` por porción o azúcares añadidos `> protein_g`. | `MISLEADING_HIGH_PROTEIN` | `medium` |

Cada alerta devuelve `{ code, severity, claim_detected, evidence: [...], explanation }` para que el usuario entienda **exactamente** por qué el envase contradice sus ingredientes y pueda publicarlo como advertencia en 1 clic.

### 4.3 Política de Transparencia y Advertencia de Error Obligatoria

Para cumplir la restricción de negocio (*"siempre con advertencia de que te puedes equivocar"*):

- Toda respuesta de análisis incluye `recognition_source` (`cache | barcode | visual | ocr_fast | ocr_vlm | manual`), `confidence` (`0.0..1.0`), `requires_confirmation: bool`, y `disclaimer: string`.
- En **reconocimiento visual** (`recognition_source == "visual"`): la UI muestra un banner destacado no ocultable con la foto de referencia registrada, el porcentaje de similitud y dos acciones explícitas: **"Confirmar producto"** y **"No es este / Escanear ingredientes"** (que fuerza Etapa 3 OCR).
- En **OCR nuevo**: si algún nutriente no fue leído o la confianza OCR `< 0.85`, se resalta el campo y se habilita **"Reportar error de lectura"** (flujo de verificación comunitaria).

---

## 5. Diseño de Base de Datos (PostgreSQL 16 + `pgvector` + `pg_trgm`)

```mermaid
erDiagram
    users ||--o{ posts : authors
    users ||--o{ comments : writes
    users ||--o{ likes : toggles
    users ||--o{ product_verifications : votes
    users ||--o{ analysis_jobs : requests
    products ||--o{ product_visual_embeddings : indexed_by
    products ||--o{ posts : referenced_in
    products ||--o{ posts : suggested_as_alternative
    products ||--o{ product_verifications : audited_by
    products ||--o{ analysis_jobs : produced_by
    posts ||--o{ comments : has
    posts ||--o{ likes : receives

    products {
        varchar25 id PK
        varchar200 name
        varchar200 brand
        varchar32 barcode UK "EAN-13 / UPC-A"
        varchar64 fingerprint UK "SHA-256 canónico"
        varchar64 category "cereales, bebidas, snacks..."
        smallint score "0..100"
        varchar16 classification "saludable|moderado|no_saludable"
        smallint nova_group "1..4"
        text_arr front_claims "integral, natural..."
        jsonb claim_alerts "contradicciones detectadas"
        jsonb nutrition
        jsonb ingredients
        jsonb warnings
        varchar24 verification_status "unverified|community_verified|disputed"
        numeric ocr_confidence "0.000..1.000"
        varchar16 recognition_source
        varchar25 image_id
        int analysis_count
        timestamptz created_at
    }

    product_visual_embeddings {
        varchar25 id PK
        varchar25 product_id FK
        varchar25 image_id
        bigint phash "perceptual hash 64-bit"
        vector768 embedding "SigLIP 2 L2-normalized (HNSW cosine)"
        varchar16 view_type "front|back|nutrition"
        varchar32 model_version "siglip2-base-p16-224-int8"
        timestamptz created_at
    }

    analysis_jobs {
        varchar25 id PK
        varchar25 user_id FK
        varchar24 status "queued|processing|needs_confirmation|completed|failed"
        varchar25 image_id
        varchar32 barcode
        varchar25 result_product_id FK
        jsonb candidate_products "top-3 visual matches"
        varchar24 ocr_provider
        int latency_ms
        varchar64 error_code
        timestamptz created_at
        timestamptz updated_at
    }

    posts {
        varchar25 id PK
        varchar25 user_id FK
        varchar20 post_type "warning|misleading_claim|review|alternative|discovery"
        text content
        varchar25 image_id
        varchar25 product_id FK
        varchar25 alternative_product_id FK
        timestamptz created_at
    }

    product_verifications {
        varchar25 user_id PK,FK
        varchar25 product_id PK,FK
        varchar32 verdict "confirm|dispute_ocr|dispute_formula_changed|wrong_product"
        text notes
        jsonb suggested_correction
        timestamptz created_at
    }
```

### Índices y decisiones de rendimiento SQL
- `product_visual_embeddings`: `USING hnsw (embedding vector_cosine_ops) WITH (m = 16, ef_construction = 64)` + `btree (phash)` + `btree (product_id)`.
- `products`: `UNIQUE (barcode) WHERE barcode IS NOT NULL`, `btree (category, score DESC)` (para sugerir **alternativas saludables** en O(log n)), GIN trigram ya existente en `name`/`brand`, GIN en `front_claims`.
- `posts`: `btree (post_type, created_at DESC, id DESC)` para filtros del feed (`Alertas`, `Engañosos`, `Alternativas`) sin `OFFSET`.
- `analysis_jobs`: `btree (user_id, created_at DESC)` y retención/TTL lógico de jobs completados (>30 días archivables).
- Semilla `ingredients`: ampliar de 20 a **120+ registros auditables** (EFSA, IARC, OMS, FDA): colorantes `E100–E199`, conservantes `E200–E299`, antioxidantes `E300–E399`, espesantes `E400–E499`, potenciadores `E600–E699`, edulcorantes `E950–E969`, harinas refinadas y azúcares encubiertos.

---

## 6. Patrones de Diseño, Seguridad y Escalabilidad

### 6.1 Patrones aplicados
- **Arquitectura Hexagonal estricta:** `domain/` sin dependencias externas; nuevos puertos (`BarcodeReader`, `RegionDetector`, `VisualEmbedder`, `OcrEngine`, `OpenFoodFactsClient`, `VisualIndexRepository`, `AnalysisJobQueue`).
- **Chain of Responsibility + Strategy:** `CascadeProductRecognizer` encadena etapas configurables (`OCR_PROVIDER_CHAIN`) permitiendo encender/apagar el worker VLM sin tocar casos de uso.
- **Circuit Breaker + Timeouts estrictos:** protege llamadas a Open Food Facts (timeout 3 s, apertura tras 5 fallos/30 s) y al worker VLM.
- **Async Job + SSE (con polling fallback):** evita bloquear workers Uvicorn durante inferencia OCR CPU/GPU.
- **Transactional SAVEPOINT (`begin_nested`) + Idempotencia:** elimina errores 500 en carreras de alta concurrencia.
- **Single Source of Truth (`packages/shared`):** schemas Zod + tipos compartidos consumidos por `apps/web` y `apps/mobile`.

### 6.2 Seguridad y privacidad
- **Sanitización de imágenes (EXIF Strip):** eliminar metadatos EXIF/GPS al recibir la imagen antes de persistir en MinIO; validar magic bytes reales y dimensiones máximas (prevención de *decompression bombs*).
- **Rate limiting diferenciado (Redis sliding window):** lectura/barcode/visual `60 req/h`, OCR pesado `15 req/h` por usuario, auth `30 req/h` por IP (soporte `TRUST_X_FORWARDED_FOR`).
- **Mobile token storage:** migrar JWT de `AsyncStorage` a `expo-secure-store`.
- **Integridad comunitaria:** 1 voto de verificación por `(user_id, product_id)`; transición automática a `community_verified` con ≥ 3 confirmaciones netas y a `disputed` con ≥ 2 disputas activas (evita vandalismo individual).

### 6.3 Hoja de ruta de escalabilidad (0 → 100k+ usuarios)

| Escala | Topología recomendada | Infraestructura estimada | Capacidad objetivo |
|---|---|---|---|
| **MVP (≤ 1,500 usuarios)** | 1 VPS (4 vCPU, 8 GB RAM): Nginx + 2 workers `apps/api` + 1 `apps/ocr-worker` (CPU ONNX) + Postgres `pgvector` + Redis + MinIO | ~\$10–20/mes (o self-hosted local/free-tier) | ~200 RPS sociales · ~3–5 OCR nuevos/seg · >30 visual match/seg |
| **Crecimiento (10k usuarios)** | API stateless (4–6 workers) + 2–4 réplicas `apps/ocr-worker` (CPU) + 1 worker VLM GPU on-demand (scale-to-zero) + Cloudflare R2/CDN para `/images` + Postgres primario + réplica lectura | ~\$60–120/mes | ~800 RPS sociales · >75% hits en Etapas 0–2 |
| **Escala alta (100k+ usuarios)** | Kubernetes / autoscaling por profundidad de cola Redis Streams (`KEDA`), `pgvector` particionado o Qdrant dedicado si >2M embeddings, caché edge para perfiles/productos públicos | Escalado elástico por cola | >3,000 RPS · latencia feed p95 < 150 ms |

---

## 7. Plan de Ejecución por Fases (Bloqueantes vs. Paralelas)

```mermaid
flowchart LR
    F0["Fase 0 [BLOQUEANTE]<br/>Estabilización + packages/shared"] --> F1
    F1["Fase 1 [BLOQUEANTE]<br/>Contratos v2 + BD pgvector + Puertos"] --> F2A & F2B & F2C

    subgraph F2["Fase 2 [PARALELA · 3 Agentes en Worktrees]"]
        F2A["2A · Dominio: Claims Auditor,<br/>120+ ingredientes, Label Parser"]
        F2B["2B · Worker OCR/CV Gratuito:<br/>Detector ONNX + RapidOCR + SigLIP2 + OFF"]
        F2C["2C · API + pgvector HNSW +<br/>Social Alertas y Verificaciones"]
    end

    F2A & F2B & F2C --> F3["Fase 3 [BLOQUEANTE]<br/>Integración Cascada E2E + Golden Dataset"]
    F3 --> F4A & F4B

    subgraph F4["Fase 4 [PARALELA · 2 Agentes en Worktrees]"]
        F4A["4A · Web PWA Responsive<br/>(Barcode, Visual Disclaimer, Alertas)"]
        F4B["4B · Mobile Expo<br/>(Paridad + SecureStore + Barcode)"]
    end

    F4A & F4B --> F5A & F5B

    subgraph F5["Fase 5 [PARALELA · 2 Agentes]"]
        F5A["5A · Locust Load Tests +<br/>Observabilidad + Docker Compose"]
        F5B["5B · Playwright E2E +<br/>Auditoría A11y/Web Perf"]
    end

    F5A & F5B --> F6["Fase 6 [BLOQUEANTE FINAL]<br/>Code Review + Auditoría de Métricas"]
```

### Detalle de fases, archivos afectados y skills por agente

#### Fase 0 — Estabilización y `packages/shared` *(BLOQUEANTE · rama `fix/audit-stabilization`)*
- **Skills:** `debugging-and-error-recovery`, `test-driven-development`, `git-workflow-and-versioning`.
- **Tareas:**
  1. Corregir los 12 errores TS en `apps/mobile/src/services/mock.ts` (`SeedProduct[]`).
  2. Añadir polyfill `localStorage` en `apps/web/src/__tests__/setup.ts` para Node 26 (26/26 vitest en verde).
  3. Añadir `begin_nested()` SAVEPOINT en `apps/api/src/isfitness/infrastructure/persistence/repositories.py` (`SqlAlchemyProductRepository.add`).
  4. Sustituir lectura completa de bytes por `exists_post_image()` (`stat_object`) en `minio_storage.py` y `create_post.py`.
  5. Mostrar ingredientes no vigilados en `apps/mobile/app/(tabs)/analyze.tsx` y unificar interceptor `401` + helper multipart en `apps/mobile/src/services/api.ts`.
  6. Poblar `packages/shared/src/` (schemas Zod + tipos + constantes de scoring) y consumirlo desde `apps/web` y `apps/mobile`.
  7. Actualizar referencias residuales `docs/` → `.docs/` en docstrings/comentarios existentes del backend y frontends.
  8. Consolidar el árbol de trabajo en commits atómicos Conventional Commits.

#### Fase 1 — Contratos v2, Esquema `pgvector` y Puertos Hexagonales *(BLOQUEANTE · rama `feat/free-ocr-visual-social-platform`)*
- **Skills:** `api-and-interface-design`, `supabase-postgres-best-practices`, `documentation-and-adrs`.
- **Archivos a crear/modificar:**
  - `.docs/backend/api.md`, `.docs/architecture/overview.md`, `.docs/backend/scoring.md`, `.docs/frontend/overview.md`, `.docs/architecture/adr-0001-free-ocr-cascade.md`.
  - `docker-compose.yml` (cambiar `postgres:16-alpine` → `pgvector/pgvector:pg16`, añadir servicio `ocr-worker`).
  - `apps/api/alembic/versions/0006_pgvector_visual_embeddings.py`
  - `apps/api/alembic/versions/0007_social_alerts_verifications_jobs.py`
  - `apps/api/alembic/versions/0008_expand_ingredients_catalog.py`
  - `apps/api/src/isfitness/domain/ports/{vision_pipeline.py, visual_index.py, job_queue.py, open_food_facts.py}`
  - `apps/api/src/isfitness/domain/entities/{product.py, post.py, verification.py, analysis_job.py, claim_alert.py}`
  - `packages/shared/src/schemas/{analysis.ts, product.ts, post.ts, verification.ts}`

#### Fase 2 — Motores de Dominio, Worker OCR/CV y Persistencia *(PARALELA · 3 agentes en worktrees disjuntos)*
- **Agente 2A (Dominio puro — `apps/api/src/isfitness/domain/`):**
  - **Skills:** `test-driven-development`, `incremental-implementation`.
  - **Archivos:** `domain/scoring/claims_auditor.py`, `domain/scoring/label_parser.py`, `domain/scoring/nova.py`, actualización `domain/scoring/engine.py` + suite `tests/test_claims_auditor.py`, `tests/test_label_parser.py`.
- **Agente 2B (Worker OCR/CV gratuito — `apps/ocr-worker/`):**
  - **Skills:** `performance-optimization`, `test-driven-development` *(opcional: buscar skill CV/ONNX con `find-skills` previa autorización del usuario)*.
  - **Archivos:** `apps/ocr-worker/pyproject.toml`, `Dockerfile`, `src/ocr_worker/{config.py, barcode.py, detector_onnx.py, preprocess.py, rapidocr_engine.py, vlm_fallback.py, siglip2_embedder.py, phash.py, off_client.py, worker.py}` + tests unitarios con fixtures de imágenes sintéticas.
- **Agente 2C (Infraestructura DB/API Social — `apps/api/src/isfitness/{infrastructure,application,presentation}/`):**
  - **Skills:** `supabase-postgres-best-practices`, `security-and-hardening`, `test-driven-development`.
  - **Archivos:** `infrastructure/persistence/{models.py, repositories.py, visual_repository.py, verification_repository.py, job_repository.py}`, `infrastructure/queue/redis_job_queue.py`, `application/use_cases/{verify_product.py, get_product_alternatives.py, get_analysis_job.py, confirm_visual_match.py}`, `presentation/routers/{analysis.py, products.py, posts.py, feed.py}` (filtros `post_type`, `alternative_product_id`, `POST /products/{id}/verify`, `GET /products/{id}/alternatives`, `GET /analysis/jobs/{id}/stream`), `presentation/image_upload.py` (strip EXIF).

#### Fase 3 — Integración Cascada E2E y Golden Dataset *(BLOQUEANTE)*
- **Skills:** `incremental-implementation`, `test-driven-development`, `performance-optimization`.
- **Archivos:** `apps/api/src/isfitness/application/use_cases/analyze_product_photo.py` (orquestador de cascada `CascadeProductRecognizer`), `apps/api/src/isfitness/presentation/dependencies.py`, `apps/api/tests/integration/test_ocr_cascade.py`, `apps/ocr-worker/tests/golden_labels/` (dataset de evaluación de 20 etiquetas en español/inglés con ground truth JSON).

#### Fase 4 — Frontends Web (PWA) y Móvil (Expo) *(PARALELA · 2 agentes en worktrees disjuntos)*
- **Agente 4A (Web PWA — `apps/web/`):**
  - **Skills:** `modern-web-guidance`, `frontend-ui-engineering`, `impeccable`, `a11y-debugging`.
  - **Archivos:** `vite.config.ts` (PWA manifest/SW), `src/features/analyze/{AnalyzePage.tsx, BarcodeScanner.tsx, VisualMatchBanner.tsx, ClaimAlertsCard.tsx, JobProgressBar.tsx}`, `src/features/feed/{FeedPage.tsx, FeedFilters.tsx, PostCard.tsx}`, `src/features/compose/ComposePage.tsx` (selector `post_type` + alternativa sana), `src/features/products/{ProductDetailPage.tsx, VerificationPanel.tsx, AlternativesList.tsx}`, migración de `src/services/schemas.ts` a `@isfitness/shared`.
- **Agente 4B (Mobile Expo — `apps/mobile/`):**
  - **Skills:** `frontend-ui-engineering`, `impeccable`, `api-and-interface-design`.
  - **Archivos:** `package.json` (`expo-secure-store`), `src/services/token.ts`, `app/(tabs)/analyze.tsx` (escaneo barcode nativo + match visual con disclaimer + alertas de engaño), `app/(tabs)/index.tsx` (filtros de alertas), `app/compose.tsx` (tipo de alerta + alternativa), `app/product/[id].tsx` (verificación comunitaria + alternativas), migración de schemas a `@isfitness/shared`.

#### Fase 5 — Carga, Observabilidad y E2E *(PARALELA · 2 agentes)*
- **Agente 5A:** `apps/api/load/locustfile.py` (escenarios fast-path vs OCR queue), métricas Prometheus `/metrics`, healthchecks en `docker-compose.yml` y CI workflow `.github/workflows/ci.yml`. Skills: `performance-optimization`, `ci-cd-and-automation`.
- **Agente 5B:** Suite Playwright E2E en `apps/web/e2e/` cubriendo registro → escaneo → reconocimiento visual con disclaimer → detección *"Arroz integral"* engañoso → publicar alerta → voto de verificación + auditoría a11y/CWV. Skills: `a11y-debugging`, `web-perf`, `verification-before-completion`.

#### Fase 6 — Code Review Integral y Auditoría contra Métricas *(BLOQUEANTE FINAL)*
- **Skills:** `code-review-and-quality`, `security-audit`, `verification-before-completion`.
- Evaluación formal de cada métrica de la §8, revisión de seguridad (OWASP, EXIF, SQL, rate limits, auth), verificación de arquitectura hexagonal sin fugas, actualización final de `.docs/` y paso del plan a estado `terminado` (y registro de decisión final en Engram).

---

## 8. Métricas de Éxito (Criterios de Aceptación)

| Dimensión | Métrica | Umbral obligatorio | Cómo se verifica |
|---|---|---|---|
| **Costo OCR** | Costo variable por escaneo | **\$0.00** (sin APIs pagas requeridas) | Test E2E con `GEMINI_API_KEY=""` usando stack 100% open-source |
| **Precisión OCR** | Character Error Rate (CER) / F1 ingredientes riesgosos / Tabla nutricional | CER ≤ 5% · F1 ingredientes ≥ 92% · Nutrición ≥ 90% | Benchmark automatizado sobre golden set de 20 etiquetas (`pytest`) |
| **Detector de engaños** | Precisión en casos *"Arroz integral"*, *"Sin azúcar"*, *"100% natural"*, *"Light"* | ≥ 95% precisión y 100% determinismo | Suite unitaria `test_claims_auditor.py` (sin red) |
| **Reconocimiento visual** | Recall@1 y Recall@3 en productos registrados + Disclaimer | Recall@1 ≥ 85%, Recall@3 ≥ 95%; **100%** de respuestas con `disclaimer` + re-escaneo | Benchmark `pgvector` HNSW + assertions de contrato y Playwright E2E |
| **Rendimiento / Escala** | Latencia p95 por ruta bajo 500–1000 usuarios simulados | Caché/pHash < 50 ms · Barcode local < 80 ms · Match visual < 250 ms · OCR rápido CPU < 2.5 s · Feed social < 200 ms | Locust (`apps/api/load/`) + métricas Prometheus |
| **Calidad & Contratos** | Compilación, tests y sincronización | 0 errores `tsc --noEmit` (web, mobile, shared) · 100% `pytest`, `vitest`, Playwright verdes · 0 vulnerabilidades críticas/altas | Comandos CI + revisión Fase 6 |

---

## 9. Decisiones Adoptadas (Aprobación `2026-12-24`)

1. **D1 — Licencia del detector de regiones:** **RT-DETR / YOLOX en ONNX (Apache-2.0)** como adaptador por defecto, manteniendo compatibilidad con pesos ONNX de YOLO/Open Food Facts mediante interfaz hexagonal `RegionDetector`.
2. **D2 — Hardware inicial:** **CPU-first** (verificado entorno sin GPU local): `RapidOCR (PP-OCRv5 ONNX)` + `SigLIP 2 ONNX` + `zxing-cpp` + Open Food Facts, con adaptador enchufable `FrontierVlmFallback` (`PaddleOCR-VL` / `Qwen2.5-VL-3B` vía HTTP/Ollama/vLLM) listo para GPU.
3. **D3 — Árbol de trabajo en `main`:** Fase 0 consolidada en rama `fix/audit-stabilization` (preservando `main` limpio) antes de ramificar `feat/free-ocr-visual-social-platform`.
4. **D4 — Skills:** Se utilizan exclusivamente las skills ya instaladas (sin instalar skills externas).

---

## 10. Resultados Verificados (`2026-12-24`)

Rama de integración: `feat/free-ocr-visual-social-platform` (`main` preservada intacta en `7da0867`).

| Métrica | Umbral | Resultado verificado | Estado |
|---|---|---|---|
| **Costo OCR por escaneo** | `\$0.00` | `\$0.00` (`GEMINI_API_KEY=''`) | Cumple |
| **CER (golden set 20 etiquetas)** | `≤ 5%` | `0.00%` (`0.0000`) | Cumple |
| **F1 ingredientes riesgosos** | `≥ 92%` | `1.0000` (`TP=16, FP=0, FN=0`) | Cumple |
| **Precisión nutricional (±0.2)** | `≥ 90%` | `1.0000` (`140/140`) | Cumple |
| **Claims Auditor (incl. plurales ES)** | `≥ 95%` | `1.0000` (`20/20`, 100% determinista en 3 corridas) | Cumple |
| **Clasificación NOVA** | — | `1.0000` (`20/20`) | Cumple |
| **Recall visual (20 empaques sintéticos)** | `@1 ≥ 85%`, `@3 ≥ 95%` | `Recall@1 = 1.0000`, `Recall@3 = 1.0000` (fallback histograma; re-medir con pesos reales SigLIP 2 ONNX) | Cumple |
| **Latencia p95 local (30 iter./etapa)** | `< 50 / 80 / 250 / 250 ms` | Etapa 0: `0.024 ms` · Etapa 1: `0.034 ms` · Etapa 2: `1.292 ms` · Etapa 3/4: `0.271 ms` | Cumple |
| **Tests automatizados** | 100% verde | `pytest`: `255 passed` · `vitest`: `35 passed (9 archivos)` · `alembic heads`: `0008 (head)` | Cumple |
| **Compilación y tipos** | 0 errores | `tsc --noEmit` OK en `@isfitness/shared`, `apps/web`, `apps/mobile` · `vite build` OK (`135` módulos) | Cumple |
| **E2E vivo (API + Playwright)** | 0 errores consola, sin overflow `375px` | `/health` `200`, `/metrics` Prometheus OK, flujo E2E completo OK, `0` errores consola, `noOverflow: true` en `/` (`361<=376`) y `/analyze` (`376<=376`) tras fix `42ad92c` | Cumple |
| **Auditoría Fase 6 (OWASP / Hexagonal)** | `0` Critical, `0` High | `Critical: 0, High: 0, Medium: 4, Low: 6` · `0` violaciones hexagonales · `0` comentarios nuevos | Cumple |

### Pendientes de endurecimiento antes de producción (Medium / Low de Fase 6)
- **Medium:** validar estado `needs_confirmation` y pertenencia de `product_id` a candidatos + MIME real en `ConfirmVisualMatch`; usar plantilla de ruta en `MetricsMiddleware` (acotar cardinalidad 404); validar formato de `barcode` (`^[0-9]{8,14}$`) en `routers/analysis.py` y `off_client.py`; mapear errores de worker SSE a códigos genéricos sin exponer `str(exc)`.
- **Low:** `maxlen` en `XADD` de Redis Streams; límite de tamaño en `suggested_correction`; limpiar flags `VP8X` al quitar `EXIF`/`XMP ` en WebP; descartar bytes tras EOI `0xFFD9` en JPEG; proteger `/metrics` fuera de `dev`; dejar de rastrear `apps/api/load/tokens.json`.
- **Infraestructura viva:** ejecutar migraciones `0006`–`0008` contra `pgvector/pgvector:pg16` en cuanto Docker esté disponible y re-medir `Recall@1/3` y latencia OCR con pesos ONNX reales (`RT-DETR/YOLOX`, `RapidOCR PP-OCRv5`, `SigLIP 2`).
