# ADR-0002: Arquitectura AWS Serverless Costo Cero (DynamoDB Single-Table, CloudFront OAC, SQS y OCR Time-Budgeted)

## Status
Accepted

## Date
2026-12-27

## Context
El stack local de desarrollo definido en `ADR-0001` (`PostgreSQL + pgvector`, `Redis`, `MinIO` y worker continuo) presenta tres fricciones estructurales al desplegar gratis en AWS con foco móvil y baja conectividad:

- **Costos fijos inevitables tras el trial:** RDS Postgres (~$15–20/mes tras 12 meses), ElastiCache Redis (~$12–15/mes sin Always Free) y cómputo 24/7 para OCR rompen la meta de operación en `$0/mes`.
- **Latencia y sobrecarga móvil:** servir imágenes a través de la API duplica egress/RAM; los contadores calculados con `COUNT(*) GROUP BY` e invalidación global del feed en cada like/comentario desploman el hit-rate; y esperar un OCR local sin cota en celulares lentos degrada la UX.
- **Integridad de despliegues serverless:** sin guardrails deterministas es fácil exceder los 25 RCU/WCU agregados de DynamoDB, olvidar `CloudFront + OAC` en buckets privados o dejar adaptadores sin cablear en DI.

## Decision
Adoptar un perfil de despliegue **100% AWS Always Free (`DB_BACKEND=dynamodb`)** coexistiendo con el modo local `postgres` mediante los puertos hexagonales existentes:

1. **DynamoDB Single-Table (`<= 25 RCU / 25 WCU` totales):**
   - Distribución exacta dentro del límite agregado Always Free (tabla base + GSIs): Base `10/10`, `GSI1` (`FEED#ALL`, `PROD#ALL`) `7/7`, `GSI2` (`FEED#<post_type>`) `4/4`, `GSI3` (`CAT#<category>`) `4/4`.
   - Contadores `likes_count` y `comments_count` desnormalizados en `POST#<id>/META` y actualizados atómicamente vía `TransactWriteItems`.
   - Búsqueda de productos O(1) sin `Scan` mediante índice invertido acotado (`<= 8` tokens significativos por producto escritos con `batch_write_items`).
   - Reemplazo de Redis en modo AWS mediante **DynamoDB TTL** para rate limits (1 operación atómica `if_not_exists` + `ADD`), `Idempotency-Key` (24 h), `AnalysisCache` (7 d) y `DynamoMediaRegistry`. Todas las lecturas filtran `ttl <= now` en código para cubrir el lag de borrado físico de hasta 48 h en AWS.
   - Catálogo de ingredientes de scoring empaquetado como JSON estático (`StaticIngredientRepository`, `0 ms`, `0 RCU`).
   - Diferir `pgvector`/SigLIP2 en v1 para priorizar simplicidad, velocidad y costo `$0`.

2. **Media Direct-to-S3 + CloudFront OAC + Thumbnails WebP:**
   - `POST /api/v1/images/presign` registra `MEDIA#<image_id>` (`pending`, `owner_id`, TTL 24 h) en DynamoDB y entrega URL firmada PUT hacia `uploads/pending/{user_id}/{image_id}`.
   - `MediaProcessorFunction` (`apps/media-processor/handler.py`) aplica `Image.MAX_IMAGE_PIXELS = 16_000_000` y límite `8 MB`, genera variantes WebP `thumb` (`400px`) y `full` (`1200px`) sin EXIF, elimina el temporal y actualiza `MEDIA#<id>` a `ready` (o `failed`).
   - `MediaBucket` privado expuesto únicamente vía `CloudFront + OAC` (1 TB/mes Always Free); Lifecycle Rule expira objetos huérfanos en `uploads/pending/` tras 1 día.

3. **Pipeline de Análisis Orientado a UX por Presupuesto de Tiempo:**
   - Código de barras en cliente (`< 400 ms`) o texto extraído on-device (`ocr_text` `< 5 KB` en `POST /api/v1/analysis`).
   - Presupuesto duro de `2.5 s` para OCR local móvil (abort inmediato + flag `slowOcrDevice` tras 2 timeouts) y compresión WebP adaptativa según RTT (`compressForNetwork`).
   - Extracción en nube no bloqueante (`asyncio.to_thread` en `FreeOcrPipeline`) con timeout estricto `6.0 s` (`asyncio.wait_for`); al excederlo, encola en **Amazon SQS** (+ DLQ) y responde `202 Accepted` con `job_id`.
   - `OcrFallbackFunction` expone `ocr_worker.sqs_handler.lambda_handler(event, context)` con `ReportBatchItemFailures`.

4. **Resiliencia en Clientes y Guardrails de Costo/Calidad:**
   - Clientes web y móvil con `AbortController` (`10 s` JSON / `20 s` upload), reintentos con backoff exponencial solo en fallos transitorios idempotentes e `Idempotency-Key` en creación de posts y comentarios.
   - `ApiFunction` en ARM64 con `512 MB` (evita cold starts de 2–4 s), `Timeout: 15 s`, `LogGroup` con retención de 14 días, CORS restringido a `AllowedOrigin` y `AWS::Budgets::Budget` con alertas en `$1` y `$5`.
   - Blindaje determinista obligatorio en `scripts/check_backend_standards.py` (14 reglas AST/YAML/Git), `.githooks/pre-commit`, `.agents/rules/backend-aws-guardrails.md` y `.agents/skills/backend-aws-craft-and-audit/SKILL.md`.

## Consequences

### Positivas
- Operación proyectada en **`$0/mes`** dentro de AWS Always Free desde lanzamiento (~10 usuarios) hasta miles de usuarios activos y picos de tráfico.
- Cero bloqueos de event loop, cero pools de conexión SQL en Lambda y reducción de consultas del feed a `1 Query GSI + 1 BatchGetItem`.
- Imposibilidad de cerrar planes con adaptadores sin cablear, excedentes de RCU/WCU o handlers Lambda rotos gracias al hook `pre-commit`.

### Tradeoffs
- En modo `dynamodb` v1 se desactiva reconocimiento visual por embeddings (`pgvector`/SigLIP2), apoyándose en barcode, fingerprint, `ocr_text` y fallback nube/SQS.
- Si el catálogo supera decenas de miles de productos y requiere búsqueda difusa avanzada, se proyecta conectar DynamoDB Streams a un motor de búsqueda dedicado sin modificar el dominio.
