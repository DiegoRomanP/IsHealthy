# Frontend (Web y Móvil) — IsFitNess

Documentación del estado actual de los clientes en el monorepo (`apps/web`, `apps/mobile` y `packages/shared`).

---

## 1. Stack y Runtime

| Área | Tecnología | Características clave |
|---|---|---|
| **Web (`apps/web`)** | React 18 + Vite 6 + TypeScript 5.7 | React Router v6, TanStack Query v5, Zod v3, Vitest + Testing Library + JSDOM. |
| **Móvil (`apps/mobile`)** | React Native 0.76 + Expo SDK 52 + Expo Router v4 | `expo-camera`, `expo-image-picker`, `expo-image-manipulator`, `expo-image`, TanStack Query v5, Zod v3. |
| **Contratos (`packages/shared`)** | Workspace pnpm (`@isfitness/shared`) | Pendiente de unificar los schemas Zod hoy duplicados en `apps/web/src/services/schemas.ts` y `apps/mobile/src/services/schemas.ts`. |

---

## 2. Arquitectura por Features

Ambos clientes siguen una organización vertical por feature:

```text
src/
├── features/
│   ├── auth/         # Login, registro, guards de sesión
│   ├── feed/         # Feed cronológico con cursor pagination y optimistic likes
│   ├── compose/      # Publicación de posts con texto, imagen y/o producto analizado
│   ├── analyze/      # Captura de envase, compresión WebP, POST /analysis y resultado
│   ├── post-detail/  # Detalle de post y lista/creación de comentarios
│   ├── products/     # Búsqueda y ficha de detalle de productos
│   └── profile/      # Perfil del usuario autenticado (web)
├── components/ui/    # Primitivas compartidas (Button, Card, ScoreBadge, ScoreGauge, Spinner)
├── hooks/            # useAuth, useDebouncedValue
├── services/         # Cliente HTTP Bearer, validación Zod y backend mock
└── lib/              # Compresión WebP, utilidades de score y formateo nutricional
```

---

## 3. Flujos Principales Actuales

### Autenticación
- `POST /api/v1/auth/register` y `POST /api/v1/auth/login` devuelven `{ user, token }` (JWT Bearer, expiración 7 días).
- **Web:** persiste el token en `localStorage`; interceptor global limpia sesión ante `401`.
- **Móvil:** persiste el token vía `AsyncStorage` a través de `src/services/token.ts` (planificada migración a `expo-secure-store`).

### Análisis de Envase
1. El usuario elige foto desde galería o cámara (`CameraCapture` con WebRTC en web; `CameraView` de `expo-camera` en móvil).
2. El cliente comprime y redimensiona a **WebP** (máx. 1600 px, calidad 80, límite 8 MB) antes de subir.
3. Envía `multipart/form-data` (`image`) a `POST /api/v1/analysis`.
4. Muestra `ScoreGauge` (0–100), clasificación (`saludable`, `moderado`, `no_saludable`), lista de ingredientes, tabla nutricional por porción y `warnings[]`, con acción directa **"Publicar al feed"** hacia `/compose`.

### Modo Mock
Ambos clientes soportan desarrollo desacoplado sin backend:
- Web: `VITE_USE_MOCK=true` en `apps/web/.env`.
- Móvil: `EXPO_PUBLIC_USE_MOCK=true` en `apps/mobile/.env`.
