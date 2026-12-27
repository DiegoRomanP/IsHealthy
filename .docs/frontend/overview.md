# Frontend (Web y Móvil) — IsFitNess

Documentación del estado actual de los clientes en el monorepo (`apps/web`, `apps/mobile` y `packages/shared`).

---

## 1. Stack y Runtime

| Área | Tecnología | Características clave |
|---|---|---|
| **Web (`apps/web`)** | React 18 + Vite 6 + TypeScript 5.7 | PWA nativa (`manifest.webmanifest` + `sw.js`), React Router v6, TanStack Query v5, Zod v3, Vitest + Testing Library + JSDOM. |
| **Móvil (`apps/mobile`)** | React Native 0.76 + Expo SDK 52 + Expo Router v4 | `expo-camera` (con escaneo nativo `onBarcodeScanned`), `expo-image-picker`, `expo-image-manipulator`, `expo-image`, TanStack Query v5, Zod v3. |
| **Contratos (`packages/shared`)** | Workspace pnpm (`@isfitness/shared`) | Fuente única de verdad para schemas Zod v2, tipos TypeScript y `DEFAULT_RECOGNITION_DISCLAIMER`, consumida por `apps/web` y `apps/mobile`. |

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
├── components/ui/    # Primitivas compartidas (Button, Card, ScoreBadge, ScoreGauge, ScoreIcon, Spinner)
├── hooks/            # useAuth, useDebouncedValue
├── services/         # Cliente HTTP Bearer, validación Zod y backend mock
└── lib/              # Compresión WebP, utilidades de score y formateo nutricional
```

---

## 3. Flujos Principales Actuales

### Autenticación
- `POST /api/v1/auth/register` y `POST /api/v1/auth/login` devuelven `{ user, token }` (JWT Bearer, expiración 7 días).
- **Web:** persiste el token en `localStorage`; interceptor global limpia sesión ante `401`.
- **Móvil:** persiste el token vía `src/services/token.ts` con `tryEnableSecureStore()` (carga dinámica segura de `expo-secure-store` en runtime y fallback automático a `AsyncStorage`); interceptor global `401` integrado en `useAuth`.

### Análisis de Envase (v2)
1. El usuario elige foto desde galería/cámara o introduce/escanea el código de barras (`BarcodeScanner` con `BarcodeDetector` en web; `onBarcodeScanned` en `expo-camera` en móvil).
2. El cliente comprime a **WebP** (máx. 1600 px, calidad 80, límite 8 MB) y envía `multipart/form-data` (`image`, `barcode?`, `force_ocr?`) a `POST /api/v1/analysis`.
3. Ante coincidencias visuales o por código de barras, se muestra de forma obligatoria un **banner de advertencia de posible error** (`VisualMatchBanner` en web, `VisualDisclaimerBanner` en móvil) con nivel de confianza, selector de candidatos y acciones explícitas **"Sí, es este producto"** (`POST /analysis/jobs/{id}/confirm`) y **"No es este / Escanear ingredientes"** (`force_ocr: true`).
4. Muestra `ScoreGauge` (0–100) con icono SVG (`ScoreIcon`), veredicto conciso (`Sano` ≥70, `Ocasional` 40–69, `Evitar` <40) y barra de escala de 3 zonas, clasificación con icono, badge **NOVA 1–4**, estado de verificación comunitaria, `ClaimAlertsCard` (contradicciones entre promesas frontales e ingredientes), lista completa de ingredientes (vigilados y no vigilados), nutrición por porción y `warnings[]`, con acción directa **"Publicar alerta al feed"** que preselecciona `post_type` (`misleading_claim` / `warning` / `discovery`).

### Red Social de Alertas, Verificación y Alternativas
- **Feed (`FeedFilters` / chips móviles):** filtrado por `post_type` (`Todas`, `Alertas`, `Engañosos`, `Alternativas`, `Reseñas`), badge de tipo en `PostCard` y tarjeta embebida de alternativa más saludable (`alternative_product`).
- **Compose:** selector de `post_type` y selector opcional de alternativa más saludable.
- **Detalle de producto:** `ClaimAlertsCard`, badge NOVA, panel de verificación comunitaria (`POST /products/{id}/verify`: confirmar etiqueta, error de OCR, fórmula cambió, producto equivocado) y listado de alternativas saludables (`GET /products/{id}/alternatives`).

### PWA y Responsive (Web)
- `public/manifest.webmanifest`, `public/icon.svg` y `public/sw.js` (cache-first para estáticos, network-first para navegación, exclusión explícita de `/api/`).
- Navbar responsive compacto en móviles (`< 640px` oculta `@username` y usa `overflow-x: clip` en header), validado sin overflow horizontal en `375x812` tanto en `/` como en `/analyze`.

### Modo Mock
Ambos clientes soportan desarrollo desacoplado sin backend:
- Web: `VITE_USE_MOCK=true` en `apps/web/.env`.
- Móvil: `EXPO_PUBLIC_USE_MOCK=true` en `apps/mobile/.env`.

## Actualización UI/UX (`feat/web-ui-ux-overhaul`)

- **Sistema de iconos unificado:** `apps/web/src/components/ui/Icon.tsx` reemplaza los emojis de interfaz por trazos SVG consistentes.
- **Primitivas UI y movimiento:** `ConfirmDialog.tsx` (`<dialog>` nativo con `@starting-style`), `Skeleton.tsx` (`PostCardSkeleton`, `ProductRowSkeleton`, `DetailSkeleton`), toggle de contraseña en `Input.tsx` y hoja `apps/web/src/styles/motion.css` (`prefers-reduced-motion: reduce`).
- **Navegación responsive:** `AppLayout.tsx` combina topbar sticky translúcida (`>= 768px`) con *Bottom Tab Bar* fija móvil (`< 768px`) que incluye acceso directo a `/profile`.
- **Explicación de ingredientes (KB):** `IngredientExplanationPanel.tsx` está cableado a `GET /products/:id/explanation` y `POST /ingredients/explain` en `services/{backend,api,mock}.ts` y montado en `AnalyzePage.tsx` y `ProductDetailPage.tsx`.
- **Hojas modulares:** `styles/social.css` y `styles/analyze-products.css` se importan desde `apps/web/src/main.tsx`.
- **Skill de revisión:** `.agents/skills/ui-craft-and-audit/SKILL.md` documenta los criterios de calidad, accesibilidad y auditoría E2E del frontend.
- **Reglas deterministas de estilo:** `apps/web/scripts/check-ui-rules.mjs` (`pnpm --filter isfitness-web check:ui`), test `ui-rules.test.ts`, hook local `.githooks/pre-commit` (`core.hooksPath=.githooks`) y regla `.agents/rules/ui-style-guardrails.md` validan cero emojis, cero diálogos bloqueantes, tokens CSS definidos, cero `@keyframes` duplicados, cero hexadecimales fijos en CSS de features, `prefers-reduced-motion`, `.feed-grid` con `minmax(0, 1fr)` y uso de skeletons.
