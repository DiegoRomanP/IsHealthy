# Plan de Corrección — Contrato de Análisis, Manejo de Errores y Activación de OCR Local

- **Estado:** `terminado`
- **Última actualización:** `2026-12-25`
- **Rama prevista (Conventional Branch):** `fix/analysis-contract-errors-and-local-ocr` (worktree aislado por agente en tareas paralelas).

---

## 1. Problema y Alcance

Se identificaron tres fallos acoplados al usar el analizador de etiquetas en `http://localhost:5173/analyze`:

1. **Desajuste de contrato Zod vs Pydantic en `AnalysisResponse`:** FastAPI declara `job_id: str | None = None` y `status: str | None = None` en `apps/api/src/isfitness/presentation/schemas/analysis.py` y serializa ambos campos como `null` cuando no se crea un `AnalysisJob`. En `packages/shared/src/schemas.ts`, `analysisResponseSchema` usa `.optional()` en lugar de `.nullish()`, por lo que `schema.parse()` lanza `ZodError` y descarta la respuesta válida.
2. **Manejo de errores crudo en Web y Mobile:** `errorMessage()` en `apps/web/src/services/backend.ts` y `apps/mobile/src/services/backend.ts` devuelve directamente `error.message` para cualquier `Error`. Como `ZodError` hereda de `Error`, la UI renderiza el JSON crudo del array de issues en lugar de un mensaje comprensible.
3. **Activación silenciosamente rota de OCR local:** en `apps/api/src/isfitness/presentation/dependencies.py`, `_get_extractor_singleton()` exige `and settings.ocr_vlm_endpoint` incluso con `OCR_MODE=free`. Sin `GEMINI_API_KEY` ni `OCR_VLM_ENDPOINT`, la API cae silenciosamente a `FakeGeminiExtractor()`. Además, `apps/api/pyproject.toml` no declara un extra opcional para `isfitness-ocr-worker[onnx]`, y `FreeOcrProductExtractor` no distingue claramente cuándo falta instalar el motor ONNX/RapidOCR frente a una etiqueta ilegible.

---

## 2. Métricas de Éxito

- **M1 (Contrato Zod/Pydantic):** `analysisResponseSchema.parse()` acepta `job_id: null` y `status: null` (además de `undefined` y strings válidos); tests unitarios en `apps/web` y `packages/shared` pasan al 100%, y `tsc --noEmit` en `packages/shared`, `apps/web` y `apps/mobile` termina con `0` errores.
- **M2 (Mensajes de error legibles):** `errorMessage()` nunca renderiza JSON crudo de `ZodError` ni stack traces en la UI (Web y Mobile); cubre `ApiError`, `ZodError`, errores de red y errores genéricos con mensajes claros en español y pruebas unitarias específicas.
- **M3 (OCR local real en `OCR_MODE=free`):** con `OCR_MODE=free` y sin `GEMINI_API_KEY` ni `OCR_VLM_ENDPOINT`, `_get_extractor_singleton()` instancia `FreeOcrProductExtractor`; con `uv sync --extra ocr`, `POST /api/v1/analysis` con una foto real de etiqueta extrae ingredientes reales vía RapidOCR (sin caer en `FakeGeminiExtractor`); si faltan dependencias ONNX/RapidOCR, devuelve un error explícito y accionable (HTTP `503`/`422` con mensaje claro, nunca fake silencioso).
- **M4 (Cero regresiones):** `pytest apps/api/tests apps/ocr-worker/tests`, `pnpm --filter web test` (Vitest) y pruebas de tipo pasan al 100%.
- **M5 (Verificación E2E en navegador):** flujo en `http://localhost:5173/analyze` ejercitado con Playwright subiendo una imagen de etiqueta real, comprobando resultado renderizado (o mensaje de error claro si falla) y revisión de logs de `uvicorn`.

---

## 3. Fases, Dependencias y Paralelismo

| Fase | Tipo | Depende de | Agente / Skills |
|---|---|---|---|
| **Fase 0:** Setup de rama/worktree | Bloqueante | — | Coordinador |
| **Fase 1:** Contrato Zod + Manejo de errores (Frontend/Shared) | Paralela con Fase 2 | Fase 0 | Agente Frontend/Shared (`api-and-interface-design`, `test-driven-development`, `frontend-ui-engineering`) |
| **Fase 2:** Activación OCR local real + Docs (Backend/OCR) | Paralela con Fase 1 | Fase 0 | Agente Backend/OCR (`debugging-and-error-recovery`, `test-driven-development`) |
| **Fase 3:** Integración y verificación E2E | Bloqueante | Fases 1 y 2 | Coordinador (`verification-before-completion`) |
| **Fase 4:** Code Review final y cierre | Bloqueante | Fase 3 | Coordinador (`code-review-and-quality`) |

### Fase 0 — Setup de rama y worktree (Bloqueante)
- Crear la rama `fix/analysis-contract-errors-and-local-ocr` desde el estado actual (definir al aprobar si incluir o separar los cambios previos de `docker-compose.yml` y `.env.example`).
- Preparar worktrees aislados para ejecutar Fase 1 y Fase 2 en paralelo.

### Fase 1 — Contrato Zod y mensajes de error (Paralela con Fase 2)
- `packages/shared/src/schemas.ts`: cambiar `job_id` a `z.string().nullish()` y `status` a `analysisJobStatusSchema.nullish()`.
- `apps/web/src/features/analyze/AnalyzePage.tsx`: ajustar comprobaciones para `jobId != null` y `status === 'completed' || status == null`.
- `apps/web/src/services/backend.ts` y `apps/mobile/src/services/backend.ts`: normalizar `ZodError` y errores técnicos en `errorMessage()` con logging en consola en desarrollo y mensaje humano en UI.
- `apps/web/src/__tests__/schemas.test.ts`, `apps/web/src/__tests__/analyze-page.test.tsx` y nuevo test unitario para `errorMessage()`.

### Fase 2 — Activación de OCR local real y documentación (Paralela con Fase 1)
- `apps/api/src/isfitness/presentation/dependencies.py`: en `OCR_MODE=free` instanciar `FreeOcrProductExtractor` sin exigir `ocr_vlm_endpoint`; mantener `OCR_MODE=fake` explícito para pruebas sin OCR y `GEMINI_API_KEY` con prioridad si está configurada.
- `apps/api/src/isfitness/infrastructure/vision/free_ocr_adapter.py`: validar disponibilidad de `ocr_worker` y del motor `RapidOcrEngine` antes de ejecutar; si faltan, lanzar un error explícito y accionable en lugar de devolver lista vacía engañosa.
- `apps/api/pyproject.toml`: añadir extra opcional `ocr` apuntando a `isfitness-ocr-worker[onnx]` vía `[tool.uv.sources]` para habilitar OCR local en `apps/api` con `uv sync --extra ocr`.
- `apps/api/tests/test_extractor_wiring.py`: cubrir `OCR_MODE=fake`, `OCR_MODE=free` sin VLM, prioridad de `GEMINI_API_KEY` y error explícito cuando faltan dependencias OCR.
- `README.md`: actualizar la sección de Setup documentando `uv sync --extra ocr` y `OCR_MODE=free|fake`.

### Fase 3 — Integración y verificación E2E (Bloqueante)
- Ejecutar `pytest apps/api/tests apps/ocr-worker/tests`, `pnpm --filter web test` y `tsc --noEmit` en `packages/shared`, `apps/web` y `apps/mobile`.
- Levantar `uvicorn` y `vite`, ejercitar `/analyze` con Playwright subiendo una foto real de etiqueta y revisar los logs del backend.

### Fase 4 — Code Review final y cierre (Bloqueante)
- Revisar el diff completo contra las métricas **M1–M5**: contratos, manejo de errores, seguridad, ausencia de comentarios innecesarios y documentación al día.
- Actualizar el estado de este plan a `terminado` y registrar la decisión en Engram.
