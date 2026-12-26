# Plan de Corrección — Legibilidad Cross-Browser y Veredicto Visual del Score

- **Estado:** `terminado`
- **Última actualización:** `2026-12-25`
- **Rama prevista (Conventional Branch):** `fix/web-score-gauge-verdict-crossbrowser` (worktree aislado).

---

## 1. Problema y Alcance

En el frontend web (`apps/web`) se identificaron tres problemas en la presentación del puntaje de salud:

1. **Solapamiento de `/100` con el anillo SVG:** `.score-gauge__label` ocupa todo el alto (`inset: 0`) y `.score-gauge__denominator` usa `align-self: flex-end; margin-bottom: 12px`, empujando `/100` sobre el trazo inferior del `<circle>`. El `<svg>` carece de dimensiones explícitas (`width`, `height`, `display: block`).
2. **Tipografía inconsistente entre navegadores:** `--font` prioriza `system-ui`, que en algunos navegadores Linux resuelve a una fuente monoespaciada ancha y altera las proporciones de los textos.
3. **Bajo contraste y veredicto ambiguo:** las variantes `--warn` usan `#d97706` sobre `#fef3c7` (por debajo de WCAG AA) y `Moderado` junto a `69/100` no comunica de un vistazo si el producto es sano o no.

---

## 2. Métricas de Éxito

- **M1 (Cero solapamiento/recorte):** en Playwright (desktop `1280x800` y móvil `375x812`), el bounding box de `.score-gauge__label` queda estrictamente dentro del diámetro interior del anillo SVG (`r - strokeWidth/2`) con margen ≥ 6px y sin overflow horizontal.
- **M2 (Contraste y legibilidad cross-browser):** textos de veredicto, score y badges usan `--color-ok-text`, `--color-warn-text` y `--color-bad-text` (WCAG AA ≥ 4.5:1), stack tipográfico sans-serif determinista e iconos SVG inline propios.
- **M3 (Veredicto claro y conciso):** cada score comunica en ≤ 2 palabras + símbolo + color + barra de 3 zonas si el producto es `Sano`, `Ocasional` o `Evitar`.
- **M4 (Calidad y tests):** `pnpm --filter web lint`, `pnpm --filter web test` y `pnpm --filter web build` pasan al 100% con 0 errores.
- **M5 (Sin regresiones):** todos los tests existentes en `apps/web/src/__tests__/` siguen en verde.

---

## 3. Fases

| Fase | Tipo | Depende de |
|---|---|---|
| **Fase 0:** Rama, worktree y archivo de plan | Bloqueante | — |
| **Fase 1:** Modelo de veredicto (`score.ts`) e iconos SVG (`ScoreIcon.tsx`) | Bloqueante | Fase 0 |
| **Fase 2:** `ScoreGauge`, `ScoreBadge`, vistas, `global.css` y `score.test.tsx` | Bloqueante | Fase 1 |
| **Fase 3:** Verificación (`lint`, `test`, `build` y Playwright E2E) | Bloqueante | Fase 2 |
| **Fase 4:** Code review final, documentación, cierre de plan y Engram | Bloqueante | Fase 3 |

---

## 4. Archivos afectados

- `apps/web/src/lib/score.ts`
- `apps/web/src/components/ui/ScoreIcon.tsx`
- `apps/web/src/components/ui/index.ts`
- `apps/web/src/components/ui/ScoreGauge.tsx`
- `apps/web/src/components/ui/ScoreBadge.tsx`
- `apps/web/src/features/analyze/AnalyzePage.tsx`
- `apps/web/src/features/products/ProductDetailPage.tsx`
- `apps/web/src/styles/global.css`
- `apps/web/src/__tests__/score.test.tsx`
- `.docs/frontend/overview.md`
