# Plan de Arquitectura AWS Serverless Costo Cero — IsFitNess

- **Estado:** `terminado`
- **Última actualización:** `2026-12-27`
- **Rama prevista (Conventional Branch):** `feat/aws-serverless-dynamodb-zero-cost`

---

## 1. Objetivo y Alcance

Migrar **IsFitNess** a una arquitectura **100% AWS Always Free** (`$0/mes` estimado para 10–5,000 usuarios, preparada para picos sin reescritura), priorizando velocidad en móvil, baja conectividad, mantenibilidad y seguridad para red social:

- **Frontend Web:** AWS Amplify Hosting (o S3 + CloudFront, 1 TB/mes Always Free).
- **API:** API Gateway HTTP API + AWS Lambda (`FastAPI` + `Mangum`, 1M req/mes Always Free).
- **Persistencia + Estado:** 1 tabla **DynamoDB Single-Table** (25 GB / 25 RCU-WCU Always Free) con **TTL** para rate limits, `Idempotency-Key`, caché de análisis y expiración de jobs.
- **Media:** Direct-to-S3 con **Presigned URLs** + **CloudFront** + Lambda `S3:ObjectCreated` para thumbnails WebP (`400px` feed / `1200px` detalle) + S3 Lifecycle Rule (borrado de huérfanos a las 24 h).
- **Cola asíncrona:** **Amazon SQS** (1M msg/mes Always Free) solo para el fallback lento de OCR.
- **Análisis orientado a UX (Time-Budgeted):** barcode `< 400 ms`, OCR local móvil abortado a `≤ 2.5 s`, fallback nube síncrono `≤ 6.0 s` o degradación `202 Accepted` vía SQS.
- **Simplificación v1:** retirar `pgvector`/SigLIP2 y Redis obligatorios. El catálogo de 270 ingredientes se empaqueta como JSON estático en Lambda (`0 ms`, `0 RCU`).

---

## 2. Métricas de Éxito (Evaluación en Code Review Final)

| Categoría | Métrica | Umbral objetivo |
|---|---|---|
| **Rendimiento API** | `GET /api/v1/feed` p95 | `< 150 ms` (vs `1500–5200 ms` baseline) |
| **Consultas Feed** | Operaciones DB por miss | Máx. `1 Query GSI + 1 BatchGetItem` (cero `COUNT(*)`, cero invalidación global por like/comentario) |
| **Análisis (Time-Budgeted)** | Barcode / OCR local / Fallback nube | Barcode `< 400 ms`; OCR móvil abortado `≤ 2.5 s`; fallback nube `≤ 6.0 s` o `202 Accepted` vía SQS; cero bloqueo de event loop |
| **Móvil y Baja Señal (Slow 3G)** | Peso de payloads e imágenes | JSON on-device `< 5 KB`; foto fallback 3G `≤ 150 KB` WebP; thumbnail feed `≤ 40 KB` desde CloudFront |
| **Integridad Social** | Huérfanos y duplicados | 0 imágenes huérfanas >24 h; `Idempotency-Key` bloquea duplicados en reintentos |
| **Seguridad** | Rate limits y propiedad | Rate limit en `POST /images`, `POST /posts`, `POST /comments`, `POST /analysis`, `/auth/*`; ownership de `image_id`; borrado S3 en `DELETE /posts/{id}` |
| **Costo** | Servicios con cargo fijo | `$0/mes` (sin RDS ni ElastiCache); `AWS Budgets` (`$1` / `$5`) + throttling API Gateway |
| **Calidad** | Tests y tipado | 100% tests backend/web/mobile en verde, `tsc --noEmit` sin errores, `.docs/` actualizada |

---

## 3. Fases, Dependencias y Paralelismo

```mermaid
flowchart TD
    F0["Fase 0 (Bloqueante)<br/>Contratos, dominio e ingredientes estáticos"]
    F1["Fase 1 (Bloqueante)<br/>DynamoDB Single-Table + TTL"]
    F2A["Fase 2A (Paralela)<br/>S3 Presigned + CloudFront + Thumbnails"]
    F2B["Fase 2B (Paralela)<br/>Análisis Time-Budgeted + SQS + Lambda"]
    F2C["Fase 2C (Paralela)<br/>Clientes Móvil y Web (3G + Fallback UX)"]
    F3["Fase 3 (Bloqueante)<br/>IaC AWS SAM + Amplify + Docs"]
    F4["Fase 4 (Bloqueante)<br/>Verificación integral y carga"]
    F5["Fase 5 (Bloqueante)<br/>Code Review Final"]

    F0 --> F1
    F1 --> F2A
    F1 --> F2B
    F1 --> F2C
    F2A --> F3
    F2B --> F3
    F2C --> F3
    F3 --> F4
    F4 --> F5
```

- **Fase 0 — Contratos, dominio y dataset estático (Bloqueante)**
  - Crear rama `feat/aws-serverless-dynamodb-zero-cost`.
  - Añadir `likes_count` y `comments_count` a `Post`, soporte `Idempotency-Key` en `POST /posts` y `POST /comments`, contrato `POST /api/v1/images/presign` y entrada opcional `ocr_text` en análisis.
  - Exportar los 270 ingredientes a JSON embebido e implementar `StaticIngredientRepository`.
  - **Skills:** `api-and-interface-design`, `test-driven-development`.

- **Fase 1 — Adaptadores DynamoDB Single-Table + TTL (Bloqueante)**
  - Implementar repositorios DynamoDB (users con items centinela de email/username, posts con GSIs por feed/tipo, comments, likes atómicos, products con GSIs barcode/fingerprint/category+score e índice invertido `TOKEN#<prefijo>` para búsqueda, verifications, jobs).
  - Implementar `DynamoRateLimitStore` y `DynamoIdempotencyStore` con TTL nativo.
  - Actualizar `config.py` y `dependencies.py` retirando la dependencia obligatoria de Redis/`pgvector`.
  - **Skills:** `performance-optimization`, `security-and-hardening`, `test-driven-development`.

- **Fase 2 — Ejecución en paralelo (3 agentes en worktrees aislados)**
  - **Agente 2A (Media S3 Presigned + CloudFront + Thumbnails):** `s3_presigned_storage.py`, verificación de propiedad de `image_id`, borrado de objeto S3 en `DeletePost`, Lambda `apps/media-processor/` (Pillow WebP `thumb` 400px + `full` 1200px + limpieza EXIF).
    - **Skills:** `performance-optimization`, `security-and-hardening`.
  - **Agente 2B (Análisis Time-Budgeted + SQS + Lambda Handler):** `sqs_job_queue.py`, actualizar `analyze_product_photo.py` (fast-path `ocr_text`/barcode + timeout `6.0 s` + fallback SQS `202`), `lambda_handler.py` (`Mangum`) y `sqs_handler.py` en `apps/ocr-worker`.
    - **Skills:** `performance-optimization`, `incremental-implementation`.
  - **Agente 2C (Clientes Móvil y Web — Baja Conectividad y UX Fallback):** timeouts `AbortController`, backoff exponencial, `Idempotency-Key`, Presigned PUT directo a S3 en `api.ts` (web y mobile); compresión adaptativa 3G/Wi-Fi, abort estricto OCR local a `2.5 s`, flag de dispositivo lento y UI progresiva en móvil.
    - **Skills:** `frontend-ui-engineering`, `performance-optimization`.

- **Fase 3 — IaC AWS + Documentación (Bloqueante)**
  - Crear `infra/aws/template.yaml` (AWS SAM: DynamoDB, S3 + Lifecycle 24 h, CloudFront, HTTP API + throttling, Lambdas API/media/SQS, SQS, AWS Budgets `$1`/`$5`) y `amplify.yml`.
  - Actualizar `.docs/architecture/overview.md` y `.docs/backend/api.md`.
  - **Skills:** `ci-cd-and-automation`, `documentation-and-adrs`.

- **Fase 4 — Verificación integral (Bloqueante)**
  - `pytest` contra DynamoDB Local / `moto`.
  - `vitest` y Playwright en perfil Slow 3G (web).
  - `tsc --noEmit` en `apps/web` y `apps/mobile`.
  - Prueba de carga Locust comparada con el baseline (`etapa6_run1_500_stats.csv`).
  - **Skills:** `verification-before-completion`, `performance-optimization`.

- **Fase 5 — Code Review Final (Bloqueante)**
  - Auditoría multi-eje contra cada métrica de la Sección 2 antes de cambiar el estado del plan a `terminado`.
  - **Skills:** `code-review-and-quality`, `security-and-hardening`.

---

## 4. Archivos a Crear / Modificar

| Componente | Archivos | Acción |
|---|---|---|
| Dominio / Aplicación | `apps/api/src/isfitness/domain/entities/post.py`, `apps/api/src/isfitness/application/use_cases/{create_post,delete_post,get_feed,like_post,create_comment,analyze_product_photo}.py` | Modificar |
| Ingredientes estáticos | `apps/api/src/isfitness/infrastructure/knowledge/static_ingredients.json`, `apps/api/src/isfitness/infrastructure/persistence/static_ingredient_repository.py` | Crear |
| DynamoDB + TTL | `apps/api/src/isfitness/infrastructure/persistence/dynamodb/*.py`, `apps/api/src/isfitness/infrastructure/rate_limit.py`, `apps/api/src/isfitness/infrastructure/config.py`, `apps/api/src/isfitness/presentation/dependencies.py` | Crear / Modificar |
| Media S3 + Thumbnails | `apps/api/src/isfitness/infrastructure/storage/s3_presigned_storage.py`, `apps/api/src/isfitness/presentation/routers/images.py`, `apps/media-processor/handler.py` | Crear / Modificar |
| Lambda + SQS + OCR | `apps/api/src/isfitness/infrastructure/queue/sqs_job_queue.py`, `apps/api/src/isfitness/lambda_handler.py`, `apps/ocr-worker/src/ocr_worker/sqs_handler.py` | Crear |
| Clientes | `apps/mobile/src/services/api.ts`, `apps/mobile/src/lib/image.ts`, `apps/mobile/app/(tabs)/analyze.tsx`, `apps/web/src/services/api.ts` | Modificar |
| Infra y Docs | `infra/aws/template.yaml`, `amplify.yml`, `.docs/architecture/overview.md`, `.docs/backend/api.md` | Crear / Modificar |
