# Plan de Mejora Integral UI/UX Web — IsFitNess

- **Estado:** `terminado`
- **Última actualización:** `2026-12-26`
- **Rama prevista (Conventional Branch):** `feat/web-ui-ux-overhaul` (desde `HEAD` actual `e67e780`, con `git worktree` aislados por agente en fases paralelas).

---

## 1. Diagnóstico de la Revisión UI/UX

Auditoría estática completa de `apps/web/src/**` y validación en vivo con Playwright en desktop (`1280x800`) y móvil (`375x812`):

### Hallazgos priorizados

- **[P0] Navegación móvil truncada y `/profile` inaccesible (`< 640px`):**
  - `apps/web/src/styles/global.css:116-134` oculta `.app-nav__label` por debajo de `768px` y `.app-username` por debajo de `640px`.
  - En `375x812` desaparece por completo el acceso a `/profile` y el header superior deja 4 emojis sin etiqueta (`🏠`, `📷`, `✍️`, `🔎`) fuera de la *thumb zone*, con altura medida de `36px`.
- **[P1] `IngredientExplanationPanel` huérfano y sin estilos CSS:**
  - El backend ya expone `GET /api/v1/products/{product_id}/explanation` y `POST /api/v1/ingredients/explain` (base de conocimiento local de 270 ingredientes y alertas de alérgenos), y existe `apps/web/src/features/analyze/IngredientExplanationPanel.tsx` con pruebas unitarias en `apps/web/src/__tests__/ingredient-explanation.test.tsx`.
  - No está cableado en `apps/web/src/services/{backend,api,mock}.ts`, no se renderiza en `AnalyzePage.tsx` ni en `ProductDetailPage.tsx`, y sus clases (`.explanation-panel`, `.allergy-precautions-banner`, `.explanation-factors`, `.explanation-ingredients`, `.explanation-ingredient`) no existen en `apps/web/src/styles/global.css`.
- **[P1] Iconografía inconsistente basada en emojis del SO:**
  - 15+ emojis (`🥗`, `🏠`, `📷`, `✍️`, `🔎`, `📁`, `📸`, `📢`, `⚡`, `⚠️`, `🔍`, `💬`, `🤍`, `❤️`, `🗑️`) presentan bajo contraste (`🤍` sobre `#ffffff`), glifos ambiguos (`✍️` en Linux) y contraste estilístico frente a los trazos SVG de `apps/web/src/components/ui/ScoreIcon.tsx`.
- **[P1] Incumplimientos WCAG 2.1 AA (contraste y touch targets):**
  - Contraste `< 4.5:1` en `apps/web/src/styles/global.css:919-985`:
    - `.warning-list__item`: `--color-warn` (`#d97706`) sobre `#fef3c7` = `3.05:1`.
    - `.ingredient__badge--ok`: `--color-ok` (`#16a34a`) sobre `#e7f6ec` = `3.1:1`.
    - `.ingredient__badge--warn`: `--color-warn` (`#d97706`) sobre `#fef3c7` = `3.05:1`.
    - `.ingredient__badge--bad`: `--color-bad` (`#dc2626`) sobre `#fee2e2` = `4.0:1`.
    - Deben migrar a los tokens WCAG AA existentes `--color-ok-text` (`#166534`), `--color-warn-text` (`#92400e`) y `--color-bad-text` (`#991b1b`).
  - Touch targets `< 44x44px` medidos en Playwright:
    - `Salir`: `33px` de alto (`box=1111,12,56,33`).
    - `.app-nav__link`: `36px` de alto (`box=404,10,83,36`).
    - `.action-btn` (Like, Comentar, Eliminar): `35px` de alto (`box=123,563,60,35`).
    - `.filter-tab`: `38px` de alto.
    - `.product-chip__remove`: `24px`.
    - `@username`: `21px` de alto (`box=1046,17,57,21`).
- **[P1] Bugs de layout y affordances contradictorias:**
  - `apps/web/src/styles/global.css:790` (`LoginPage.tsx`, `RegisterPage.tsx`): `.auth-page` usa `flex: 1` sin contenedor flex en `#root` ni `min-height: 100dvh`, dejando la tarjeta pegada al borde superior (`y = 24px`). Falta botón para mostrar/ocultar contraseña en `Input` (`type="password"`).
  - `apps/web/src/features/analyze/AnalyzePage.tsx:162`: `<label className="btn btn--secondary">` omite `btn--md`, dejando `"Subir foto"` sin padding y con el texto pegado al borde.
  - `apps/web/src/features/feed/PostCard.tsx:49-108`: `.post-card__product` hereda `a { color: var(--color-primary-strong) }`, pintando en verde saludable nombres de productos con score rojo (`31 Evitar`) y sin indicador visual de enlace (`chevron`). `.post-card__actions` carece de `margin-top: auto` (footers desalineados en grids de 2/3 columnas) y el botón eliminar queda a `7px` del enlace de comentarios usando `window.confirm()`.
  - `apps/web/src/features/feed/FeedFilters.tsx:11-17`: omite la pestaña `discovery` (`Descubrimientos`), pese a ser el `post_type` por defecto en `apps/web/src/features/compose/ComposePage.tsx:19-35`.
- **[P1] Ausencia de transiciones, micro-interacciones y skeletons:**
  - Cambios de ruta y estado en `0ms`, `PageSpinner` que produce *layout shift* en lugar de skeletons estructurales, ausencia de micro-animación al dar *Like* o al montar `ScoreGauge`, y confirmaciones bloqueantes con `window.confirm()` en vez de `<dialog>` nativo.
- **[P2] Fricción en flujos de `AnalyzePage` y `ComposePage`:**
  - `AnalyzePage.tsx` carece de zona *drag & drop*, muestra `"Escanear código"` habilitado aunque `BarcodeDetector` no esté soportado y lista todos los ingredientes sin filtro rápido (`Todos` / `A vigilar`).
  - `ComposePage.tsx` usa `<select>` nativos planos para `post_type` y para las 30 alternativas sin buscador de texto ni contador de caracteres (`0 / 2000`).

---

## 2. Especificación de Diseño y Componentes

### 2.1 Catálogo de Iconografía Vectorial (`apps/web/src/components/ui/Icon.tsx`)

Primitiva SVG inline (`width`/`height` parametrizables, `viewBox="0 0 24 24"`, `fill="none"`, `stroke="currentColor"`, `strokeWidth="1.85"`, `strokeLinecap="round"`, `strokeLinejoin="round"`, `aria-hidden="true"`, `focusable="false"`), consistente con `ScoreIcon.tsx`:

- **Navegación y marca:** `brand`, `home`, `scan`, `plus-square`, `search`, `user`, `logout`
- **Captura y análisis:** `upload`, `camera`, `barcode`, `bolt`
- **Interacción social y acciones:** `heart` (con variante rellena cuando `filled={true}`), `message`, `trash`, `check`, `x`
- **Alertas y semántica:** `alert-triangle`, `shield-alert`, `sparkles`
- **Dirección y controles:** `chevron-right`, `chevron-down`, `arrow-left`, `eye`, `eye-off`

### 2.2 Matriz Responsive por Breakpoint

| Breakpoint | Navegación | `.feed-grid` | `.nutrition-grid` | Reglas clave |
|---|---|---|---|---|
| `< 640px` (`320px`, `375px`) | Topbar compacta (marca + botón salir) + **Bottom Tab Bar fija** (`Feed`, `Analizar`, `Publicar`, `Productos`, `Perfil`, `min-height: 56px`, `padding-bottom: env(safe-area-inset-bottom)`) | `1` columna | `2` columnas | `padding-bottom` en `.app-main` para no tapar contenido; `0px` overflow horizontal; targets `>= 44x44px` |
| `640px – 767px` | Topbar compacta + Bottom Tab Bar fija | `1` columna | `2` columnas | `.barcode-scanner__row` en fila; `.verification-actions` en 2 columnas |
| `768px – 1023px` (`768px`) | **Topbar sticky translúcida** (`backdrop-filter: blur(10px)`) con icono SVG + etiqueta visible, `<Avatar />` + `@username` hacia `/profile` y botón `Salir` | `2` columnas | `4` columnas | Ocultar Bottom Tab Bar; `.analyze-result__header` en fila |
| `>= 1024px` (`1024px`, `1440px`) | Topbar sticky centrada (`max-width: 1100px`) | `3` columnas | `4` columnas | `.post-card__actions` alineado al fondo con `margin-top: auto` |

### 2.3 Contratos de Primitivas UI y Servicios

- **`ConfirmDialog.tsx`:** usa elemento nativo `<dialog>` con `showModal()`, cierre con `Escape` y click en backdrop (*light-dismiss*), devolución de foco al disparador y transición de entrada/salida con `@starting-style`. Props: `open`, `title`, `description`, `confirmLabel`, `cancelLabel`, `variant?: 'danger' | 'primary'`, `loading?: boolean`, `onConfirm`, `onCancel`.
- **`Skeleton.tsx`:** `PostCardSkeleton` (réplica geométrica de header + texto + chip + footer), `ProductRowSkeleton` y `DetailSkeleton`, anunciados con `role="status"` y `aria-busy="true"`.
- **Sistema de movimiento (`apps/web/src/styles/motion.css`):**
  - Entrada de vistas y resultados (`150–250ms`, `cubic-bezier(0.22, 1, 0.36, 1)`).
  - Micro-elevación en tarjetas clicables (`translateY(-2px)` + sombra + borde) y estado `:active` (`scale(0.98)`).
  - Animación táctil `like-pop` al alternar Like y barrido de `stroke-dashoffset` al montar `ScoreGauge`.
  - Acordeones `<details>` de `IngredientExplanationPanel` con rotación suave de `chevron-down`.
  - `@media (prefers-reduced-motion: reduce)`: suprime desplazamientos y animaciones continuas conservando cambios de estado de color, opacidad y foco.
- **Integración KB (`apps/web/src/services/{backend,api,mock}.ts`):**
  - Añadir a `ApiBackend`:
    - `getProductExplanation(productId: string): Promise<ProductExplanation>` → `GET /products/${encodeURIComponent(productId)}/explanation` validado con `productExplanationSchema`.
    - `explainIngredients(input: ExplainIngredientsRequest): Promise<ProductExplanation>` → `POST /ingredients/explain` validado con `explainIngredientsRequestSchema` y `productExplanationSchema`.
  - Implementar ambos métodos en `mockBackend` con respuesta determinista coherente con los productos semilla.

---

## 3. Métricas de Éxito

- **M1 (Accesibilidad y Contraste WCAG 2.1 AA):** 100% de badges, avisos e ingredientes con ratio de contraste `>= 4.5:1`; navegación completa por teclado (`Tab`, `ArrowLeft/Right` en tabs, `Escape` y restauración de foco en `<dialog>`); atributos `aria-label`, `aria-pressed` y `aria-current` válidos.
- **M2 (Responsive y Touch Targets):** `0px` de overflow horizontal (`document.documentElement.scrollWidth <= clientWidth`) en `320x568`, `375x812`, `768x1024` y `1440x900`; `/profile` accesible en móvil vía *Bottom Tab Bar*; controles interactivos principales con área táctil `>= 44x44px` (WCAG 2.5.8).
- **M3 (Iconografía Unificada):** `0` emojis de interfaz en navegación, botones, estados vacíos, acciones de tarjeta y avisos; 100% migrados a primitivas SVG vectoriales (`Icon.tsx` + `ScoreIcon.tsx`).
- **M4 (Transiciones, Interacciones y `prefers-reduced-motion`):** transiciones de vista/entrada (`150–250ms`), skeletons estructurales en cargas de feed/productos/detalle, micro-interacción en Like y `ScoreGauge`, `<dialog>` nativo animado en acciones destructivas y degradación limpia bajo `@media (prefers-reduced-motion: reduce)`.
- **M5 (Claridad de Revisión e Integración KB):** `IngredientExplanationPanel` conectado a `GET /products/{id}/explanation` y `POST /ingredients/explain` (más mock determinista), estilizado y operativo en `AnalyzePage` y `ProductDetailPage`, junto con filtro rápido de ingredientes (`Todos` / `A vigilar`).
- **M6 (Calidad Técnica y Cero Regresiones):** `catenary diagnostics` limpio, `pnpm --filter isfitness-web lint`, `pnpm --filter isfitness-web test` (100% de tests previos + nuevos) y `pnpm --filter isfitness-web build` con `0` errores, `0` errores de consola en Playwright y `0` comentarios añadidos al código.

---

## 4. Fases, Dependencias, Paralelismo y Skills

| Fase | Ejecución | Depende de | Skills del agente |
|---|---|---|---|
| **Fase 0:** Aprobación y preparación Git (`feat/web-ui-ux-overhaul`) | Bloqueante | Aprobación del usuario | `git-workflow-and-versioning`, `using-git-worktrees` |
| **Fase 1:** Design system, iconografía SVG, primitivas UI y shell responsive | Bloqueante | Fase 0 | `modern-web-guidance`, `frontend-ui-engineering`, `impeccable`, `test-driven-development` |
| **Fase 2A:** Auth, Feed, PostDetail, Compose y Profile (`wt-web-social`) | Paralela | Fase 1 | `frontend-ui-engineering`, `modern-web-guidance`, `impeccable`, `test-driven-development` |
| **Fase 2B:** Analyze, KB Explicación, Products y Verification (`wt-web-products`) | Paralela | Fase 1 | `frontend-ui-engineering`, `modern-web-guidance`, `impeccable`, `test-driven-development` |
| **Fase 3:** Integración de worktrees, diagnósticos, tests y Playwright E2E | Bloqueante | Fase 2A y Fase 2B | `verification-before-completion`, `a11y-debugging` |
| **Fase 4:** Code review final (M1–M6), `.docs/frontend/overview.md` y Engram | Bloqueante | Fase 3 | `code-review-and-quality`, `impeccable`, `documentation-and-adrs`, `engram-memory` |

### Estrategia de ejecución y commits (Conventional Commits en inglés)

1. **Fase 0 (Bloqueante):** al recibir confirmación, pasar este plan a `aprobado`, crear la rama `feat/web-ui-ux-overhaul` desde `HEAD` (`e67e780`) preservando los archivos locales sin commitear (`.env.example`, `docker-compose.yml`, `uv.lock`).
2. **Fase 1 (Bloqueante):** implementar base común con commits atómicos (`feat(web): add unified SVG Icon system`, `feat(web): add ConfirmDialog, Skeleton primitives and motion styles`, `feat(web): upgrade AppLayout with responsive mobile bottom navigation`).
3. **Fase 2 (Paralela en 2 `git worktree` aislados sobre directorios y hojas CSS disjuntas):**
   - **2A (`wt-web-social`):** `LoginPage`, `RegisterPage`, `FeedPage`, `FeedFilters`, `PostCard`, `PostDetailPage`, `ComposePage`, `ProfilePage`, `styles/social.css` y sus tests. Commits atómicos por bloque funcional (`feat(web): polish auth pages and feed filters with SVG icons`, `feat(web): refine PostCard, PostDetailPage and ComposePage interactions`).
   - **2B (`wt-web-products`):** `services/{backend,api,mock}.ts`, `AnalyzePage`, `BarcodeScanner`, `CameraCapture`, `ClaimAlertsCard`, `IngredientExplanationPanel`, `VisualMatchBanner`, `ProductsPage`, `ProductDetailPage`, `AlternativesList`, `VerificationPanel`, `styles/analyze-products.css` y sus tests. Commits atómicos (`feat(web): wire IngredientExplanationPanel to explanation endpoints and mock`, `feat(web): upgrade AnalyzePage and Products views with dropzone, filters and skeletons`).
4. **Fase 3 (Bloqueante):** merge de `wt-web-social` y `wt-web-products` en `feat/web-ui-ux-overhaul`, importación de `motion.css`, `social.css` y `analyze-products.css` en `main.tsx`, limpieza de worktrees, `catenary diagnostics`, `lint`, `test`, `build` y prueba interactiva en Playwright MCP en `320x568`, `375x812`, `768x1024`, `1440x900` y `prefers-reduced-motion: reduce`.
5. **Fase 4 (Bloqueante):** auditoría E2E estricta de sistema completo mediante subagente `Gemini Neon (XHigh)` (publicación, extracción de ingredientes/KB, flujos sociales, catálogo, responsive y métricas M1–M6), remediación de hallazgos, actualización de `.docs/frontend/overview.md`, cierre del plan (`Estado: terminado`) y registro en Engram (`mem_save` + `mem_session_summary`).

---

## 5. Archivos Afectados

- **Fase 1 (Base y Shell):**
  - `apps/web/src/components/ui/Icon.tsx` *(nuevo)*
  - `apps/web/src/components/ui/Skeleton.tsx` *(nuevo)*
  - `apps/web/src/components/ui/ConfirmDialog.tsx` *(nuevo)*
  - `apps/web/src/components/ui/index.ts`
  - `apps/web/src/components/ui/Input.tsx`
  - `apps/web/src/components/ui/EmptyState.tsx`
  - `apps/web/src/components/ui/ScoreGauge.tsx`
  - `apps/web/src/components/AppLayout.tsx`
  - `apps/web/src/styles/global.css`
  - `apps/web/src/styles/motion.css` *(nuevo)*
- **Fase 2A (Social / Auth):**
  - `apps/web/src/features/auth/LoginPage.tsx`
  - `apps/web/src/features/auth/RegisterPage.tsx`
  - `apps/web/src/features/feed/FeedPage.tsx`
  - `apps/web/src/features/feed/FeedFilters.tsx`
  - `apps/web/src/features/feed/PostCard.tsx`
  - `apps/web/src/features/post-detail/PostDetailPage.tsx`
  - `apps/web/src/features/compose/ComposePage.tsx`
  - `apps/web/src/features/profile/ProfilePage.tsx`
  - `apps/web/src/styles/social.css` *(nuevo)*
  - `apps/web/src/__tests__/feed-filters.test.tsx`
  - `apps/web/src/__tests__/like-toggle.test.tsx`
  - `apps/web/src/__tests__/post-detail-page.test.tsx`
  - `apps/web/src/__tests__/compose-page.test.tsx`
- **Fase 2B (Análisis / Catálogo / KB):**
  - `apps/web/src/services/backend.ts`
  - `apps/web/src/services/api.ts`
  - `apps/web/src/services/mock.ts`
  - `apps/web/src/features/analyze/AnalyzePage.tsx`
  - `apps/web/src/features/analyze/BarcodeScanner.tsx`
  - `apps/web/src/features/analyze/CameraCapture.tsx`
  - `apps/web/src/features/analyze/ClaimAlertsCard.tsx`
  - `apps/web/src/features/analyze/IngredientExplanationPanel.tsx`
  - `apps/web/src/features/analyze/VisualMatchBanner.tsx`
  - `apps/web/src/features/products/ProductsPage.tsx`
  - `apps/web/src/features/products/ProductDetailPage.tsx`
  - `apps/web/src/features/products/AlternativesList.tsx`
  - `apps/web/src/features/products/VerificationPanel.tsx`
  - `apps/web/src/styles/analyze-products.css` *(nuevo)*
  - `apps/web/src/__tests__/analyze-page.test.tsx`
  - `apps/web/src/__tests__/product-detail-page.test.tsx`
  - `apps/web/src/__tests__/ingredient-explanation.test.tsx`
- **Fase 3 y 4 (Integración y Documentación):**
  - `apps/web/src/main.tsx`
  - `.docs/frontend/overview.md`
  - `.plans/frontend/web-ui-ux-overhaul.md`

---

## 6. Resultado de Verificación y Auditoría Estricta (`Gemini Neon (XHigh)`)

- **Build & Tests:** `tsc --noEmit` (`0` errores), `vitest run` (`11/11` archivos, `51/51` tests) y `vite build` (`dist/` generado en `749ms`) tras remediar los hallazgos P0/P1.
- **Hallazgos remediados tras la auditoría (`b08fd13`):**
  - **[P0]** `mockBackend` sincroniza `liked_by_me` con `likedByMe` en `getFeed`, `getPost`, `likePost` y `unlikePost` para evitar reversión tras `onSettled`.
  - **[P1]** `.btn--primary` migrado a `--color-primary-strong` (`>= 4.5:1` WCAG AA).
  - **[P1]** `.feed-grid` usa `minmax(0, 1fr)` (elimina `+1px` overflow en `320x568`).
  - **[P1]** Header en `768px–920px` compacta gaps/padding y oculta `@username__text` para evitar el recorte de `Salir`.
  - **[P1]** `ProductsPage` añade `padding-right: 48px` y oculta `::-webkit-search-cancel-button` nativo.
  - **[P1]** `<VerificationPanel key={product.id} />` evita fuga de estado entre productos cacheados.
  - **[P1]** `.post-card__product` usa `flex-wrap: nowrap` con `.post-card__product-chevron` alineado a la derecha.
  - **[P1]** Eliminados emojis `⚠️` residuales en `ErrorBoundary.tsx` y `guards.tsx`.
  - **[P1]** `.verify-btn` y `.field__select` elevados a `min-height: 44px`.
  - **[P2]** Corregido `var(--color-bad-text)` en `.compose-counter.is-limit`, eliminado `@keyframes like-pop` duplicado en `social.css`, actualizado selector `.alternative-row` en `motion.css` y eliminado `aria-label` contradictorio en `ComposePage`.
- **Pendientes futuros documentados por el auditor:**
  - Navegación con flechas / roving `tabIndex` en `role="radiogroup"` de `ComposePage`.
  - Reemplazo de tokens fallback en `analyze-products.css` por variables `--color-*` y ocultamiento de etiquetas internas (`curated_oms_fao`).
  - Selector buscable de producto principal en `ComposePage`, toast de feedback, lightbox de imágenes y análisis por código de barras sin foto.
  - Endpoint de resumen de verificación (`confirms_count`, `disputes_count`, `user_verdict`) en `GET /products/:id`.
  - Suite E2E automatizada con Playwright + ESLint (`jsx-a11y`) + Stylelint.
- **Skill local creada:** `.agents/skills/ui-craft-and-audit/SKILL.md` consolida la metodología, antipatrones, métricas M1–M6 y bucle de auditoría estricta.

---

## 7. Segunda Pasada (`ui-craft-and-audit`) y Re-auditoría `Gemini Neon (XHigh)`

- **Mejoras aplicadas (`7ddec89`, `6c83c70`, `ab432fb`):**
  - `skip-link` accesible (`Tab` → `#main-content`), `mobile-web-app-capable` y `theme-color: #12803c`.
  - `ComposePage`: navegación con flechas/Home/End + roving `tabIndex` en `role="radiogroup"`, selector buscable de producto principal, contador de coincidencias / `"Sin coincidencias"` en filtros y toast `"Publicación creada"` en `FeedPage`.
  - `ProfilePage`: listado de publicaciones propias (`Mis publicaciones`).
  - `analyze-products.css`: migrado a tokens `--color-*` reales y estilos de skeleton/error de explicación.
  - `IngredientExplanationPanel`: formateo legible de origen KB (`OMS / FAO`, `EFSA / Codex`, `Base nutricional`).
  - `AnalyzePage`: búsqueda solo por código de barras sin foto, skeleton/reintento de explicación y eliminación del `"JPG, PNG o WebP"` duplicado.
  - `VerificationPanel`: ocultamiento de `"0 confirmaciones · 0 reportes"` antes de votar.
  - `ProductsPage`: anuncio `aria-live="polite"` del conteo de resultados.
- **Scorecard Pass 2 (`Gemini Neon (XHigh)`):**
  - **M3 (Iconografía):** `PASS` (`0` emojis en todo `apps/web/src`).
  - **M6 (Calidad técnica):** `PASS` (`tsc --noEmit` 0 errores, `11/11` archivos / `53/53` tests, `vite build` en `987ms`, `0` console errors / `pageerror`s, `0` comentarios añadidos).
  - **0 P0s.** Hallazgos P1/P2 detectados en Pass 2 remediados inmediatamente en el commit final:
    - Restaurado `.feed-grid` de 2/3 columnas en `768px`/`1024px` (`minmax(0, 1fr)`).
    - `VerificationPanel` ya no reinicia `hasVoted` al cambiar `initialStatus` tras refetch.
    - Invalidación de `['profile-posts']` en Like, Delete y CreatePost.
    - `.app-nav__link.active` migrado a `--color-ok-text` (`6.38:1` WCAG AA).
    - `.app-username` (`min-width: 44px`) y `.post-card__product` (`min-height: 44px`).
    - `aria-label` del enlace de perfil incluye `@${user.username}` (WCAG 2.5.3).
    - Eliminado doble `like-pop` (solo `.action-btn--liked .ui-icon` a `220ms`) y variables indefinidas en `social.css`.
