# IsFitNess

Red social de análisis de salud de productos. Los usuarios fotografían envases
de alimentos; Gemini extrae los ingredientes de la imagen; un motor
determinista los califica y la comunidad comparte, comenta y descubre
productos saludables.

## Stack

| Capa | Tecnología |
|---|---|
| Web | React + Vite + TypeScript |
| Móvil | React Native + Expo + TypeScript |
| API | Python FastAPI (arquitectura hexagonal) |
| Base de datos | PostgreSQL |
| Caché | Redis |
| Almacenamiento de objetos | MinIO |

## Estructura del monorepo

```
IsFitNess/
├── apps/
│   ├── web/        # Frontend React + Vite + TS
│   ├── mobile/     # App React Native + Expo + TS
│   └── api/        # API Python FastAPI (hexagonal)
│       └── load/   # Pruebas de carga (Locust)
├── packages/
│   └── shared/     # Tipos TS generados del OpenAPI
├── docker-compose.yml
├── pnpm-workspace.yaml
└── .env.example
```

## Setup

1. Levantar infraestructura (PostgreSQL, Redis, MinIO):

   ```bash
   docker compose up -d
   # mínimo para la API: docker compose up -d postgres redis
   ```

2. Copiar variables de entorno y revisarlas:

   ```bash
   cp .env.example .env
   ```

   > **Importante:** fuera de entorno `dev` la API falla al arrancar si
   > `JWT_SECRET` sigue siendo `change-me`. Define `JWT_SECRET` (y
   > `ENVIRONMENT`) en el `.env` antes de levantar producción/staging.

   > **Proxy inverso y rate limit:** por defecto la API usa la IP del socket
   > peer para limitar login/registro. Si la API está detrás de un proxy
   > confiable, activa `TRUST_X_FORWARDED_FOR=true` en su entorno; el proxy
   > debe fijar o limpiar `X-Forwarded-For` y añadir al final la IP del
   > cliente (la API solo confía en el salto más a la derecha, nunca en
   > valores aportados por el cliente). Ver `.env.example`.

3. Instalar la API y sus dependencias con `uv` (Python ≥ 3.11):

   ```bash
   cd apps/api
   uv sync --extra ocr
   uv run alembic upgrade head
   uv run uvicorn isfitness.main:app --port 8000
   ```

   La API queda en `http://localhost:8000` (base `/api/v1`; health en
   `GET /health`). Con `OCR_MODE=free` (por defecto), el extra `ocr`
   instala el motor local (`RapidOCR`/ONNX). Si no quieres instalar las
   dependencias de OCR en desarrollo, ejecuta `uv sync` y configura
   `OCR_MODE=fake` en `.env` (extractor sintético determinista, sin red) o
   define `GEMINI_API_KEY`.

   Para ejecutar el worker OCR (`apps/ocr-worker`) con `uv`:

   ```bash
   cd apps/ocr-worker
   uv sync --extra onnx
   PYTHONPATH=../api/src uv run python -m ocr_worker.worker
   ```

4. Frontends (en la raíz, con pnpm instalado):

   ```bash
   pnpm dev:web       # frontend web (Vite)
   pnpm dev:mobile    # app móvil (Expo)
   ```

   Ambos clientes tienen **modo mock** para desarrollar sin backend:
   `VITE_USE_MOCK=true` en `apps/web/.env` y
   `EXPO_PUBLIC_USE_MOCK=true` en `apps/mobile` (ver sus `.env.example`).

## Tests

```bash
PYTHONPATH=apps/api/src:apps/ocr-worker/src uv run --project apps/api pytest apps/api/tests apps/ocr-worker/tests -q
```

## Pruebas de carga

```bash
cd apps/api/load && uvx locust -H http://localhost:8000
```

## Endpoints destacados

- `POST /api/v1/images` (Bearer, multipart `image`, jpeg/png/webp ≤ 8 MB)
  → `201 {image_id, url}`; `GET /api/v1/images/{image_id}` es público y
  sirve los bytes — así se suben y muestran las fotos de los posts.
- `POST /api/v1/analysis` (foto del envase) · feed · posts · likes ·
  comments · products. Contrato completo en `.docs/backend/api.md`.
