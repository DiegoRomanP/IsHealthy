# Contrato de API — IsFitNess (v2)

**OpenAPI-first:** este documento es la fuente de verdad del contrato `v2`. Los schemas Pydantic de `presentation/schemas/` y los schemas Zod de `packages/shared` deben coincidir exactamente con las shapes definidas aquí. Los campos v2 son aditivos y compatibles hacia atrás con clientes v1.

Base URL: `https://<host>/api/v1`. Todas las respuestas son `application/json; charset=utf-8`, salvo `204` (sin cuerpo), `POST /analysis` cuya petición es `multipart/form-data`, y `GET /images/{image_id}` que devuelve los bytes de la imagen con su `Content-Type` real.

---

## 1. Convenciones generales

- **Auth:** `Authorization: Bearer <token>` (JWT HS256, `sub` = user id, exp 7 días). Todos los endpoints requieren auth **excepto** `POST /auth/register`, `POST /auth/login` y `GET /images/{image_id}` (los clientes renderizan esa URL directamente como `<img src>`, sin header). Sin token o token inválido/expirado → `401 UNAUTHORIZED`.
- **Fechas:** ISO 8601 UTC con sufijo `Z`, ej: `"2026-12-17T02:00:00Z"`.
- **IDs:** strings tipo cuid2 (25 chars, ej: `"clv3k9x2mna4p7qwz8rst1b0y"`), generados por el servidor.
- **Paginación por cursor en TODAS las listas** (`GET /feed`, `GET /posts/{id}/comments`, `GET /products`): el cursor es opaco — `base64url("{\"created_at\":\"...\",\"id\":\"...\"}")` keyset `(created_at DESC, id DESC)`. Parámetro `limit` (1..50, default 20). Respuesta incluye `next_cursor: string | null`; `null` = no hay más páginas. Nunca se usa OFFSET.
- **Idempotencia:** `POST /posts/{id}/like` y `DELETE /posts/{id}/like` son idempotentes (like repetido → igual `201`; unlike repetido → igual `204`). En operaciones de escritura sujetas a reintentos móviles (`POST /posts`, `POST /posts/{id}/comments`, `POST /analysis`, `POST /images`, `POST /images/presign`), el cliente envía el header opcional `Idempotency-Key` para evitar duplicados ante cortes de red.
- **Validación de request:** campos desconocidos → `400 VALIDATION_ERROR` (Pydantic `extra="forbid"` server-side; Zod `.strict()` client-side).

## 2. Errores estándar

Cuerpo único para todo error (FastAPI exception handlers en `presentation/`):

```json
{ "detail": "Token inválido o expirado", "code": "UNAUTHORIZED" }
```

| HTTP | `code` | Cuándo |
|---|---|---|
| 400 | `VALIDATION_ERROR` | body/params inválidos (formato, longitud, regex) |
| 401 | `UNAUTHORIZED` | token ausente, inválido o expirado |
| 403 | `FORBIDDEN` | recurso de otro usuario (ej: borrar post ajeno) |
| 404 | `NOT_FOUND` | recurso inexistente (post, producto, comentario) |
| 404 | `IMAGE_NOT_FOUND` | `image_id` inexistente o con formato inválido (en `GET /images/{image_id}` y al crear un post con `image_id` desconocido) |
| 409 | `ALREADY_EXISTS` | email o username ya registrados |
| 413 | `PAYLOAD_TOO_LARGE` | imagen > 8 MB |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | tipo de imagen no soportado (solo jpeg/png/webp) |
| 422 | `EXTRACTION_FAILED` | Gemini no detecta un envase legible en la foto |
| 429 | `RATE_LIMITED` | límite de tasa excedido (análisis 10/h, auth 30/h, imágenes, posts y comentarios) |
| 500 | `INTERNAL_ERROR` | error no controlado |

## 3. Shapes compartidas

**User:**
```json
{
  "id": "clv3k9x2mna4p7qwz8rst1b0y",
  "email": "ana@ejemplo.com",
  "username": "ana_fit",
  "created_at": "2026-12-17T02:00:00Z"
}
```

**Post (feed):**
```json
{
  "id": "clv3ka0bn3zq5r8wxa9sy2u1c",
  "user": { "id": "clv3k9x2mna4p7qwz8rst1b0y", "username": "ana_fit" },
  "content": "Mi colación de hoy 👀",
  "image_id": "clv3kb2cp4ar6s9xtb0uz3v2d",
  "product": {
    "id": "clv3kd9eq5bs7t2xvc1aw4y3e",
    "name": "Barrita de cereal Crunchy",
    "brand": "NutriBar",
    "score": 28,
    "classification": "no_saludable"
  },
  "post_type": "misleading_claim",
  "alternative_product": {
    "id": "clv3kz0eq5bs7t2xvc1aw9z9a",
    "name": "Barrita de avena y cacao",
    "brand": "PuroGrano",
    "score": 72,
    "classification": "saludable"
  },
  "comments_count": 2,
  "likes_count": 13,
  "liked_by_me": true,
  "created_at": "2026-12-17T02:05:00Z"
}
```
`content`: string|null, 0..2000 (`null` cuando no se envió). `image_id`, `product` y `alternative_product` son opcionales (`null` si no hay); `post_type` ∈ `warning | misleading_claim | review | alternative | discovery` (default `discovery`). Al crear, `content` es opcional si hay imagen o producto, y al menos uno de los tres debe existir.

**Comment:**
```json
{
  "id": "clv3kf4gr6ct8u3ywd2bx5z4f",
  "post_id": "clv3ka0bn3zq5r8wxa9sy2u1c",
  "user": { "id": "clv3kh6hs7du9v4zxe3cy6a5g", "username": "luis_run" },
  "content": "¿Qué score le dio?",
  "created_at": "2026-12-17T02:07:00Z"
}
```

---

## 4. Auth

### POST /api/v1/auth/register  *(público)*
Request:
```json
{ "email": "ana@ejemplo.com", "password": "S3creta!2026", "username": "ana_fit" }
```
Validación: `email` RFC 5322 máx 254; `password` 8..128; `username` regex `^[a-z0-9_]{3,20}$`.
Response `201`:
```json
{
  "user": { "id": "clv3k9x2mna4p7qwz8rst1b0y", "email": "ana@ejemplo.com", "username": "ana_fit", "created_at": "2026-12-17T02:00:00Z" },
  "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
}
```
Errores: `400 VALIDATION_ERROR` · `409 ALREADY_EXISTS` (email o username tomado, `detail` indica cuál).

### POST /api/v1/auth/login  *(público)*
Request:
```json
{ "email": "ana@ejemplo.com", "password": "S3creta!2026" }
```
Response `200`: `{ "user": {...}, "token": "eyJ..." }` — mismas shapes que register.
Errores: `400 VALIDATION_ERROR` · `401 UNAUTHORIZED` (credenciales incorrectas).

### GET /api/v1/auth/me
Response `200`:
```json
{ "user": { "id": "clv3k9x2mna4p7qwz8rst1b0y", "email": "ana@ejemplo.com", "username": "ana_fit", "created_at": "2026-12-17T02:00:00Z" } }
```
Errores: `401 UNAUTHORIZED`.

---

## 5. Feed

### GET /api/v1/feed?post_type=&cursor=&limit=20
Lista global cronológica (posts con y sin producto). `post_type` opcional (`warning | misleading_claim | review | alternative | discovery`) filtra por tipo de publicación; `cursor` opcional (primera página = omitir).
Response `200`:
```json
{
  "posts": [ { "id": "...", "user": {...}, "content": "...", "image_id": null,
              "product": {...}, "comments_count": 2, "likes_count": 13,
              "liked_by_me": true, "created_at": "2026-12-17T02:05:00Z" } ],
  "next_cursor": "eyJjcmVhdGVkX2F0IjoiMjAyNi0xMi0xN1QwMjowNTowMFoiLCJpZCI6ImNsdjNrYTBiMTIifQ"
}
```
`next_cursor` = `null` cuando no hay más páginas. Errores: `401`.

---

## 6. Posts

### POST /api/v1/posts
Request:
```json
{
  "product_id": "clv3kd9eq5bs7t2xvc1aw4y3e",
  "content": "Ojo con el claim integral de esta barrita",
  "image_id": "clv3kb2cp4ar6s9xtb0uz3v2d",
  "post_type": "misleading_claim",
  "alternative_product_id": "clv3kz0eq5bs7t2xvc1aw9z9a"
}
```
`product_id`, `image_id` y `alternative_product_id` opcionales; `post_type` opcional (`warning | misleading_claim | review | alternative | discovery`, default `discovery`); `content` 0..2000, opcional si hay imagen o producto; al menos uno de los tres. En la respuesta, `content` es `string|null` (`null` cuando no se envió).
Response `201`: `{ "post": {...shape completa de arriba...} }`.
Errores: `400 VALIDATION_ERROR` · `401` · `404 NOT_FOUND` (product_id o alternative_product_id no existe) · `404 IMAGE_NOT_FOUND` (image_id no existe).

### GET /api/v1/posts/{id}
Response `200`: `{ "post": {...} }` con `comments_count`, `likes_count`, `liked_by_me` incluidos.
Errores: `401` · `404 NOT_FOUND`.

### DELETE /api/v1/posts/{id}
Response `204` sin cuerpo. Solo el autor.
Errores: `401` · `403 FORBIDDEN` (no es el autor) · `404`.

---

## 7. Comments

### GET /api/v1/posts/{id}/comments?cursor=&limit=20
Response `200`:
```json
{
  "comments": [ { "id": "...", "post_id": "...", "user": {...}, "content": "¿Qué score le dio?", "created_at": "2026-12-17T02:07:00Z" } ],
  "next_cursor": "eyJjcmVhdGVkX2F0IjoiMjAyNi0xMi0xN1QwMjowNzowMFoiLCJpZCI6ImNsdjNrZjRnMTIifQ"
}
```
Errores: `401` · `404` (el post no existe).

### POST /api/v1/posts/{id}/comments
Request: `{ "content": "¿Qué score le dio?" }` — `content` 1..1000.
Response `201`: `{ "comment": {...} }`.
Errores: `400` · `401` · `404`.

---

## 8. Likes

### POST /api/v1/posts/{id}/like  → `201`
Idempotente: si ya existe el like, responde igual `201` con el estado resultante.
Response `201`:
```json
{ "post_id": "clv3ka0bn3zq5r8wxa9sy2u1c", "likes_count": 14, "liked_by_me": true }
```
### DELETE /api/v1/posts/{id}/like  → `204`
Idempotente: si el like no existía, responde igual `204` sin cuerpo.
Errores (ambos): `401` · `404` (el post no existe).

---

## 9. Analysis (v2)

### POST /api/v1/analysis
`multipart/form-data` con campo requerido `image` (jpeg/png/webp, máx 8 MB) y campos opcionales `barcode` (string), `force_ocr` (boolean, default `false`) y `ocr_text` (string, opcional). La foto ya llega comprimida a WebP por el cliente (ver `.docs/architecture/overview.md` §6).

- **Fast-path `ocr_text`:** cuando el cliente móvil completa OCR on-device dentro del presupuesto de `2.5 s`, envía el texto extraído en `ocr_text` para omitir OCR en servidor y puntuar de inmediato con el motor determinista (`200`). En cloud, el fallback tiene un límite de `6.0 s` antes de degradar a `202` + SQS.

Semántica del código de estado:
- **`200`** — resolución fast-path (cache SHA-256/pHash, código de barras/Open Food Facts o coincidencia visual `pgvector`). Devuelve `analysis`, `cached` y metadata v2 (`recognition_source`, `confidence`, `requires_confirmation`, `disclaimer`, `candidates[]`).
- **`202`** — trabajo OCR encolado en `ocr-worker`: devuelve `job_id` y `status: "queued"` (junto con `candidates[]` si existen sugerencias visuales). El cliente consulta `GET /api/v1/analysis/jobs/{job_id}` o abre SSE en `/stream`.

Response `200`:
```json
{
  "analysis": {
    "fingerprint": "sha256:9f3c1a...",
    "product": { "id": "clv3kd9eq5bs7t2xvc1aw4y3e", "name": "Barrita de cereal Crunchy", "brand": "NutriBar" },
    "ingredients": [
      { "name": "jarabe de maíz de alta fructosa", "matched": true, "harm_score": 85,
        "category": "riesgoso", "description": "Azúcar añadido ultraprocesado ligado a resistencia a la insulina." },
      { "name": "harina de trigo integral", "matched": false, "harm_score": null,
        "category": null, "description": null }
    ],
    "nutrition": {
      "serving_size": "40 g",
      "calories_kcal": 180,
      "sugars_g": 8.2,
      "added_sugars_g": 6.0,
      "sodium_mg": 210,
      "saturated_fat_g": 1.2,
      "fiber_g": 2.0,
      "protein_g": 3.5
    },
    "score": 28,
    "classification": "no_saludable",
    "warnings": [
      { "type": "ingredient", "code": "JARABE_MAIZ_ALTA_FRUCTOSA",
        "message": "Contiene jarabe de maíz de alta fructosa (riesgoso)." },
      { "type": "nutrient", "code": "ADDED_SUGARS",
        "message": "Azúcares añadidos elevados: 6.0 g por porción (umbral saludable: 5 g)." },
      { "type": "nutrient", "code": "SODIUM",
        "message": "Sodio elevado: 210 mg por porción (umbral saludable: 120 mg)." }
    ],
    "claim_alerts": [
      {
        "code": "MISLEADING_WHOLE_GRAIN",
        "severity": "high",
        "claim_detected": "100% integral",
        "evidence": ["harina de trigo enriquecida", "jarabe de maiz alta fructosa"],
        "explanation": "Declara ser integral pero el primer ingrediente es harina refinada o contiene azúcares añadidos ultraprocesados."
      }
    ],
    "nova_group": 4,
    "barcode": "7791234567890",
    "category": "barritas_cereal",
    "recognition_source": "visual",
    "confidence": 0.91,
    "requires_confirmation": true,
    "disclaimer": "El reconocimiento visual es aproximado y puede confundir envases similares o fórmulas modificadas. Verifica los ingredientes o fuerza un nuevo OCR.",
    "verification_status": "unverified"
  },
  "cached": true,
  "candidates": [
    {
      "product_id": "clv3kd9eq5bs7t2xvc1aw4y3e",
      "name": "Barrita de cereal Crunchy",
      "brand": "NutriBar",
      "score": 28,
      "classification": "no_saludable",
      "similarity": 0.91,
      "image_id": "clv3kb2cp4ar6s9xtb0uz3v2d"
    }
  ]
}
```
Response `202` (OCR encolado):
```json
{
  "job_id": "clv3kj8ab4cd5e6f7g8h9i0jk",
  "status": "queued",
  "cached": false,
  "candidates": []
}
```
Notas de shape:
- `recognition_source` ∈ `cache | barcode | visual | ocr_fast | ocr_vlm | manual | open_food_facts`.
- `verification_status` ∈ `unverified | community_verified | disputed`.
- `ingredients[]`: lista tal como aparece en el envase, en orden; `matched=true` si existe en la BD de 125 ingredientes (contribuye al score); `matched=false` no contribuye.
- `nutrition` es **por porción** (si el envase solo declara por 100 g, la extracción normaliza usando el tamaño de porción).
- `score` ∈ 0..100 (entero), `nova_group` ∈ 1..4|null, `classification` ∈ `saludable | moderado | no_saludable`, `warnings[]` y `claim_alerts[]` según `.docs/backend/scoring.md`.
- `product.id` es el id canónico deduplicado por huella — se usa en `POST /posts {product_id}` para publicarlo al feed (opcional).
Errores: `400 VALIDATION_ERROR` (falta campo image) · `401` · `413 PAYLOAD_TOO_LARGE` · `415 UNSUPPORTED_MEDIA_TYPE` · `422 EXTRACTION_FAILED` · `429 RATE_LIMITED` (10 análisis/hora por usuario).

### GET /api/v1/analysis/jobs/{job_id}
Consulta el estado de un análisis asíncrono (`queued | processing | needs_confirmation | completed | failed`).
Response `200`:
```json
{
  "id": "clv3kj8ab4cd5e6f7g8h9i0jk",
  "status": "needs_confirmation",
  "image_id": "clv3kb2cp4ar6s9xtb0uz3v2d",
  "barcode": null,
  "result_product_id": null,
  "candidates": [],
  "ocr_provider": "rapidocr_ppocrv5",
  "latency_ms": 1420,
  "error_code": null,
  "created_at": "2026-12-25T03:00:00Z",
  "updated_at": "2026-12-25T03:00:01Z"
}
```
Errores: `401` · `403 FORBIDDEN` (job de otro usuario) · `404 NOT_FOUND`.

### GET /api/v1/analysis/jobs/{job_id}/stream
Stream **Server-Sent Events** (`text/event-stream`) con actualizaciones en tiempo real del `job_id` hasta alcanzar un estado terminal (`completed`, `needs_confirmation` o `failed`). Emite eventos `data: <json AnalysisJob>` y cierra al finalizar.
Errores: `401` · `403 FORBIDDEN` · `404 NOT_FOUND`.

### POST /api/v1/analysis/jobs/{job_id}/confirm
Resuelve un job en `needs_confirmation`.
Request (una de dos variantes):
```json
{ "action": "confirm", "product_id": "clv3kd9eq5bs7t2xvc1aw4y3e" }
```
```json
{ "action": "force_ocr" }
```
Response `200` (confirmado) o `202` (re-encolado con `force_ocr=true`): mismo contrato de estado que `GET /analysis/jobs/{job_id}` o `analysisResponse`.
Errores: `400 VALIDATION_ERROR` · `401` · `403 FORBIDDEN` · `404 NOT_FOUND`.

---

## 10. Products

### GET /api/v1/products/{id}
Response `200`:
```json
{
  "product": {
    "id": "clv3kd9eq5bs7t2xvc1aw4y3e",
    "name": "Barrita de cereal Crunchy",
    "brand": "NutriBar",
    "fingerprint": "sha256:9f3c1a...",
    "score": 28,
    "classification": "no_saludable",
    "nutrition": { "serving_size": "40 g", "calories_kcal": 180, "sugars_g": 8.2, "added_sugars_g": 6.0, "sodium_mg": 210, "saturated_fat_g": 1.2, "fiber_g": 2.0, "protein_g": 3.5 },
    "warnings": [ { "type": "ingredient", "code": "JARABE_MAIZ_ALTA_FRUCTOSA", "message": "Contiene jarabe de maíz de alta fructosa (riesgoso)." }, { "type": "nutrient", "code": "ADDED_SUGARS", "message": "Azúcares añadidos elevados: 6.0 g por porción (umbral saludable: 5 g)." }, { "type": "nutrient", "code": "SODIUM", "message": "Sodio elevado: 210 mg por porción (umbral saludable: 120 mg)." } ],
    "analysis_count": 3,
    "created_at": "2026-12-17T02:10:00Z"
  }
}
```
Errores: `401` · `404 NOT_FOUND`.

### GET /api/v1/products?q=barrita&cursor=&limit=20
Búsqueda por nombre/marca (case-insensitive, prefijo o substring). `q` opcional (vacío = lista reciente).
Response `200`:
```json
{
  "products": [ { "id": "...", "name": "Barrita de cereal Crunchy", "brand": "NutriBar", "score": 28, "classification": "no_saludable" } ],
  "next_cursor": null
}
```
Errores: `401` · `400 VALIDATION_ERROR` (limit fuera de 1..50).

### POST /api/v1/products/{id}/verify
Registra o actualiza (upsert por `user_id` + `product_id`) el veredicto de verificación comunitaria del producto.
Request:
```json
{
  "verdict": "dispute_formula_changed",
  "notes": "Ahora usa jarabe de glucosa en lugar de azúcar",
  "suggested_correction": { "ingredients": ["harina integral", "jarabe de glucosa"] }
}
```
`verdict` ∈ `confirm | dispute_ocr | dispute_formula_changed | wrong_product`; `notes` y `suggested_correction` opcionales.
Response `200`:
```json
{
  "status": "disputed",
  "confirms_count": 3,
  "disputes_count": 2,
  "user_verdict": "dispute_formula_changed"
}
```
Errores: `400 VALIDATION_ERROR` · `401` · `404 NOT_FOUND`.

### GET /api/v1/products/{id}/alternatives
Lista alternativas más saludables dentro de la misma `category` (mayor score, excluyendo el producto actual).
Response `200`:
```json
{
  "alternatives": [
    { "id": "clv3kz0eq5bs7t2xvc1aw9z9a", "name": "Barrita de avena y cacao", "brand": "PuroGrano", "score": 72, "classification": "saludable" }
  ]
}
```
Errores: `401` · `404 NOT_FOUND`.

---

## 11. Imágenes

### POST /api/v1/images/presign
Genera una URL prefirmada de subida directa a S3 (`uploads/pending/`) para evitar que el tráfico binario pase por Lambda/API Gateway en despliegues `DB_BACKEND=dynamodb`. La imagen procesada por `MediaProcessorFunction` se sirve vía CloudFront OAC.

Request:
```json
{ "content_type": "image/webp", "content_length": 245120 }
```
Response `200`:
```json
{
  "image_id": "clv3kb2cp4ar6s9xtb0uz3v2d",
  "upload_url": "https://<bucket>.s3.amazonaws.com/uploads/pending/...",
  "url": "https://<cloudfront-domain>/media/clv3kb2cp4ar6s9xtb0uz3v2d.webp"
}
```
Errores: `400 VALIDATION_ERROR` · `401 UNAUTHORIZED` · `413 PAYLOAD_TOO_LARGE` (> 8 MB) · `415 UNSUPPORTED_MEDIA_TYPE` (no jpeg/png/webp) · `429 RATE_LIMITED`.

### POST /api/v1/images
Sube la imagen de un post. Petición `multipart/form-data` con un único campo `image` (archivo). Formatos: JPEG, PNG o WebP; máx 8 MB.

```
POST /api/v1/images
Content-Type: multipart/form-data; boundary=...
Authorization: Bearer <token>

--...
Content-Disposition: form-data; name="image"; filename="colacion.jpg"
Content-Type: image/jpeg

<bytes>
--...--
```

Response `201`:
```json
{ "image_id": "clv3kb2cp4ar6s9xtb0uz3v2d", "url": "/api/v1/images/clv3kb2cp4ar6s9xtb0uz3v2d" }
```
`url` es relativa al host (`/api/v1/images/{image_id}`); `image_id` sirve para `POST /posts`.

Errores: `400 VALIDATION_ERROR` (imagen vacía) · `401 UNAUTHORIZED` · `413 PAYLOAD_TOO_LARGE` (> 8 MB) · `415 UNSUPPORTED_MEDIA_TYPE` (no jpeg/png/webp).

### GET /api/v1/images/{image_id}  *(público)*
Devuelve los **bytes** de la imagen con su `Content-Type` real (`image/jpeg` | `image/png` | `image/webp`) — no JSON. Los clientes la usan directamente como `<img src>` / `<Image source>`, sin `Authorization`.

Response `200`: cuerpo binario, `Content-Type: image/jpeg` (o png/webp).
Errores: `404 IMAGE_NOT_FOUND` (id inexistente o con formato inválido).

---

## 12. Resumen de endpoints

| Método | Ruta | Auth | Éxito | Errores propios |
|---|---|---|---|---|
| POST | `/auth/register` | público | 201 | 400, 409 |
| POST | `/auth/login` | público | 200 | 400, 401 |
| GET | `/auth/me` | Bearer | 200 | 401 |
| GET | `/feed?post_type&cursor&limit` | Bearer | 200 | 401 |
| POST | `/posts` | Bearer | 201 | 400, 404, 429 |
| GET | `/posts/{id}` | Bearer | 200 | 404 |
| DELETE | `/posts/{id}` | Bearer | 204 | 403, 404 |
| GET | `/posts/{id}/comments?cursor` | Bearer | 200 | 404 |
| POST | `/posts/{id}/comments` | Bearer | 201 | 400, 404, 429 |
| POST | `/posts/{id}/like` | Bearer | 201 | 404 |
| DELETE | `/posts/{id}/like` | Bearer | 204 | 404 |
| POST | `/analysis` (multipart) | Bearer | 200/202 | 400, 413, 415, 422, 429 |
| GET | `/analysis/jobs/{job_id}` | Bearer | 200 | 403, 404 |
| GET | `/analysis/jobs/{job_id}/stream` | Bearer | 200 (SSE) | 403, 404 |
| POST | `/analysis/jobs/{job_id}/confirm` | Bearer | 200/202 | 400, 403, 404 |
| GET | `/products/{id}` | Bearer | 200 | 404 |
| GET | `/products?q=` | Bearer | 200 | 400 |
| POST | `/products/{id}/verify` | Bearer | 200 | 400, 404 |
| GET | `/products/{id}/alternatives` | Bearer | 200 | 404 |
| POST | `/images/presign` | Bearer | 200 | 400, 401, 413, 415, 429 |
| POST | `/images` (multipart) | Bearer | 201 | 400, 401, 413, 415, 429 |
| GET | `/images/{image_id}` | público | 200 (bytes) | 404 |
| GET | `/products/{id}/explanation` | Bearer | 200 | 401, 404 |
| POST | `/ingredients/explain` | Bearer | 200 | 400, 401 |

### Explicación de ingredientes sin IA de pago (`$0.00`)
- `GET /api/v1/products/{product_id}/explanation`: genera el veredicto (`nutritivo | moderado | poco_nutritivo`), resumen en español, factores positivos/negativos, `allergen_alerts[]` con precauciones y `ingredient_explanations[]` a partir de la base local curada (`270` entradas en `domain/knowledge/ingredients_kb.json`) y fallback por clase química (`E1xx–E95x` / `SIN` / `INS`).
- `POST /api/v1/ingredients/explain`: explica ad-hoc `{ product_name, ingredients[], nutrition? }` sin persistencia ni llamadas LLM.
