# Contrato de API — IsFitNess (v1)

**OpenAPI-first:** este documento es la fuente de verdad del contrato `v1`. Los schemas Pydantic de `presentation/schemas/` y los schemas Zod de `packages/shared` deben coincidir exactamente con las shapes definidas aquí. Cambios de contrato = nueva versión del documento (y solo después, código).

Base URL: `https://<host>/api/v1`. Todas las respuestas son `application/json; charset=utf-8`, salvo `204` (sin cuerpo), `POST /analysis` cuya petición es `multipart/form-data`, y `GET /images/{image_id}` que devuelve los bytes de la imagen con su `Content-Type` real.

---

## 1. Convenciones generales

- **Auth:** `Authorization: Bearer <token>` (JWT HS256, `sub` = user id, exp 7 días). Todos los endpoints requieren auth **excepto** `POST /auth/register`, `POST /auth/login` y `GET /images/{image_id}` (los clientes renderizan esa URL directamente como `<img src>`, sin header). Sin token o token inválido/expirado → `401 UNAUTHORIZED`.
- **Fechas:** ISO 8601 UTC con sufijo `Z`, ej: `"2026-12-17T02:00:00Z"`.
- **IDs:** strings tipo cuid2 (25 chars, ej: `"clv3k9x2mna4p7qwz8rst1b0y"`), generados por el servidor.
- **Paginación por cursor en TODAS las listas** (`GET /feed`, `GET /posts/{id}/comments`, `GET /products`): el cursor es opaco — `base64url("{\"created_at\":\"...\",\"id\":\"...\"}")` keyset `(created_at DESC, id DESC)`. Parámetro `limit` (1..50, default 20). Respuesta incluye `next_cursor: string | null`; `null` = no hay más páginas. Nunca se usa OFFSET.
- **Idempotencia:** `POST /posts/{id}/like` y `DELETE /posts/{id}/like` son idempotentes (like repetido → igual `201`; unlike repetido → igual `204`).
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
| 429 | `RATE_LIMITED` | límite de tasa excedido (análisis 10/h, auth 30/h) |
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
  "comments_count": 2,
  "likes_count": 13,
  "liked_by_me": true,
  "created_at": "2026-12-17T02:05:00Z"
}
```
`content`: string|null, 0..2000 (`null` cuando no se envió). `image_id` y `product` son opcionales (`null` si no hay); al crear, `content` es opcional si hay imagen o producto, y al menos uno de los tres debe existir.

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

### GET /api/v1/feed?cursor=&limit=20
Lista global cronológica (posts con y sin producto). `cursor` opcional (primera página = omitir).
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
{ "product_id": "clv3kd9eq5bs7t2xvc1aw4y3e", "content": "Mi colación de hoy 👀", "image_id": "clv3kb2cp4ar6s9xtb0uz3v2d" }
```
`product_id` y `image_id` opcionales; `content` 0..2000, opcional si hay imagen o producto; al menos uno de los tres. En la respuesta, `content` es `string|null` (`null` cuando no se envió).
Response `201`: `{ "post": {...shape completa de arriba...} }`.
Errores: `400 VALIDATION_ERROR` · `401` · `404 NOT_FOUND` (product_id no existe) · `404 IMAGE_NOT_FOUND` (image_id no existe).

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

## 9. Analysis

### POST /api/v1/analysis
`multipart/form-data` con campo requerido `image` (jpeg/png/webp, máx 8 MB). La foto ya llega comprimida a WebP por el cliente (ver `.docs/architecture/overview.md` §6).
Semántica del código de estado (la respuesta SIEMPRE incluye el análisis):
- **`202`** — huella de producto nueva: se ejecutó extracción + scoring ahora (`"cached": false`).
- **`200`** — cache hit por huella de producto en Redis (`"cached": true`), sin re-puntuar.

Response `202`/`200`:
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
    ]
  },
  "cached": false
}
```
Notas de shape:
- `ingredients[]`: lista tal como aparece en el envase, en orden; `matched=true` si existe en la BD de ingredientes (contribuye al score); `matched=false` no contribuye.
- `nutrition` es **por porción** (si el envase solo declara por 100 g, la extracción normaliza usando el tamaño de porción).
- `score` ∈ 0..100 (entero), `classification` ∈ `saludable | moderado | no_saludable`, `warnings[]` reglas de `.docs/backend/scoring.md` §6.
- `product.id` es el id canónico deduplicado por huella — se usa en `POST /posts {product_id}` para publicarlo al feed (opcional).
Errores: `400 VALIDATION_ERROR` (falta campo image) · `401` · `413 PAYLOAD_TOO_LARGE` · `415 UNSUPPORTED_MEDIA_TYPE` · `422 EXTRACTION_FAILED` · `429 RATE_LIMITED` (10 análisis/hora por usuario).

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

---

## 11. Imágenes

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
| GET | `/feed?cursor&limit` | Bearer | 200 | 401 |
| POST | `/posts` | Bearer | 201 | 400, 404 |
| GET | `/posts/{id}` | Bearer | 200 | 404 |
| DELETE | `/posts/{id}` | Bearer | 204 | 403, 404 |
| GET | `/posts/{id}/comments?cursor` | Bearer | 200 | 404 |
| POST | `/posts/{id}/comments` | Bearer | 201 | 400, 404 |
| POST | `/posts/{id}/like` | Bearer | 201 | 404 |
| DELETE | `/posts/{id}/like` | Bearer | 204 | 404 |
| POST | `/analysis` (multipart) | Bearer | 202/200 | 400, 413, 415, 422, 429 |
| GET | `/products/{id}` | Bearer | 200 | 404 |
| GET | `/products?q=` | Bearer | 200 | 400 |
| POST | `/images` (multipart) | Bearer | 201 | 400, 401, 413, 415 |
| GET | `/images/{image_id}` | público | 200 (bytes) | 404 |
