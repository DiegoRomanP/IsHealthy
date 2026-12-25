# ADR-0001: Cascada gratuita de OCR, reconocimiento visual y detección de claims

## Status
Accepted

## Date
2026-12-25

## Context
En la arquitectura v1, el análisis de envases dependía únicamente de Gemini Vision API como proveedor externo de extracción. Esto introdujo tres limitaciones estructurales:
- **Cuello de botella de costo y cuota:** cada producto nuevo consumía tokens de visión pagos y quedaba sujeto a rate limits externos y latencia de red impredecible.
- **Ausencia de reconocimiento visual y por código de barras:** fotografiar un producto ya conocido obligaba a re-ejecutar extracción completa cuando no existía match exacto de bytes (`SHA-256`).
- **Sin auditoría de claims frontales ni verificación comunitaria:** el sistema calificaba la tabla nutricional y 20 ingredientes, pero no contrastaba mensajes comerciales del frente del envase ("integral", "sin azúcar", "natural", "alto en proteína") ni ofrecía un flujo para corregir errores de OCR o cambios de fórmula.

Los requisitos clave para v2 son:
- Costo variable de inferencia cercano a cero operando CPU-first con licencias permisivas (Apache-2.0 / MIT).
- Arquitectura desacoplada para aislar dependencias pesadas de visión (ONNX, OpenCV, OCR) fuera del proceso HTTP de FastAPI.
- Transparencia explícita ante posibles errores de reconocimiento visual mediante confirmación de usuario y disclaimer obligatorio.
- Mantener el principio rector de v1: ningún modelo de ML o LLM decide el score ni las alertas de engaño.

## Decision
Adoptar una **cascada de 5 etapas** para `POST /api/v1/analysis` y delegar la inferencia pesada a un worker independiente (`apps/ocr-worker`) comunicado vía Redis Streams / ARQ:

1. **Etapa 1 — Caché exacto (`SHA-256`) y hash perceptual (`pHash`):**
   Hit de bytes idénticos en Redis o coincidencia exacta/cercana de `pHash` en PostgreSQL resuelve en `< 30 ms` con `recognition_source = "cache"`.
2. **Etapa 2 — Código de barras + Open Food Facts:**
   Lectura local de código de barras (o campo opcional `barcode` enviado por el cliente) con lookup en PostgreSQL (`ix_products_barcode`) y fallback HTTP a Open Food Facts (`open_food_facts`). Si existe, se valida y puntúa con el motor determinista local.
3. **Etapa 3 — Reconocimiento visual (`SigLIP 2 ONNX` + `pgvector` HNSW):**
   Embeddings visuales de 768 dimensiones normalizados con índice HNSW (`vector_cosine_ops`, `m = 16`, `ef_construction = 64`). Un match visual devuelve `candidates[]`, `confidence`, `requires_confirmation: true` cuando está en zona ambigua, y un **disclaimer obligatorio** advirtiendo que la coincidencia visual puede fallar por envases similares o reformulaciones, permitiendo confirmar o ejecutar `force_ocr=true`.
4. **Etapa 4 — Detección de regiones + OCR rápido CPU-first:**
   Detector de layout `RT-DETR` o `YOLOX` (Apache-2.0) en ONNX para recortar tabla nutricional, lista de ingredientes y claims frontales, seguido de `RapidOCR` (`PP-OCRv5`, Apache-2.0) en CPU. Produce texto estructurado con `ocr_confidence` (`recognition_source = "ocr_fast"`).
5. **Etapa 5 — Fallback VLM conectable (`PaddleOCR-VL` / `Qwen2.5-VL-3B`):**
   Se invoca únicamente cuando `ocr_confidence` cae por debajo del umbral configurado o fallan las validaciones de completitud (`recognition_source = "ocr_vlm"`). Al estar encapsulado detrás de un puerto hexagonal, puede ejecutarse en GPU/endpoint autoalojado o deshabilitarse sin romper el flujo.

El scoring de salud (`0..100`), la clasificación NOVA heurística (`1..4`) y el Claims Auditor siguen siendo funciones puras y deterministas en `apps/api/src/isfitness/domain/`.

## Alternatives Considered

### Mantener Gemini Vision como único extractor
- **Pros:** menor complejidad operativa inicial, un solo adaptador HTTP.
- **Cons:** costo recurrente por imagen, dependencia de un tercero propietario, sin control de privacidad ni ejecución offline, sin soporte nativo para catálogo visual local.
- **Rejected:** no cumple la meta de operación gratuita ni escalabilidad sostenible.

### Ultralytics YOLOv8/YOLOv11 para detección de regiones
- **Pros:** ecosistema amplio y buena precisión en detección de objetos.
- **Cons:** licencia AGPL-3.0 que impone obligaciones de copyleft en despliegues de red o requiere compra de licencia comercial.
- **Rejected:** se eligen `RT-DETR` / `YOLOX` bajo licencia Apache-2.0.

### Ejecutar OCR y ONNX directamente dentro de FastAPI
- **Pros:** menos servicios en `docker-compose.yml`.
- **Cons:** bloquea el event loop de FastAPI, infla la imagen Docker base de la API con dependencias de visión pesadas y mezcla escalado de I/O HTTP con carga de CPU intensiva.
- **Rejected:** se aísla en `apps/ocr-worker` con cola Redis Streams / ARQ y streaming de progreso por SSE.

### Reconocimiento visual sin disclaimer ni confirmación
- **Pros:** un paso menos de UX en matches visuales.
- **Cons:** alto riesgo de falsos positivos entre variantes de la misma marca (ej. versión "light" vs original, o envase con fórmula nueva), lo que induce scores incorrectos silenciosos.
- **Rejected:** todo match visual exige `disclaimer` y, bajo el umbral de alta certeza, `requires_confirmation: true` más `POST /api/v1/analysis/jobs/{job_id}/confirm`.

## Consequences

### Positivas
- **Costo y latencia:** cache exacto, código de barras y matches visuales evitan ejecutar OCR; en casos nuevos, el camino CPU-first elimina el costo por API de terceros.
- **Licencias limpias:** toda la cadena primaria (`SigLIP 2`, `RT-DETR`/`YOLOX`, `RapidOCR PP-OCRv5`, `pgvector`) opera bajo Apache-2.0 / MIT / PostgreSQL License, evitando la contaminación AGPL-3.0.
- **Resiliencia y UX:** `POST /api/v1/analysis` responde `200` en fast-path o `202` con `job_id` cuando encola OCR asíncrono, con actualizaciones por SSE (`GET /api/v1/analysis/jobs/{job_id}/stream`) o polling.
- **Autocorrección comunitaria:** `product_verifications` permite marcar confirmaciones, errores de OCR, cambios de fórmula o producto equivocado.

### Tradeoffs y riesgos
- **Mayor complejidad operativa:** se incorporan `pgvector/pgvector:pg16`, Redis Streams/ARQ y el servicio opcional `ocr-worker` (`profiles: ["worker"]`).
- **Latencia de cola en CPU:** fotos nuevas con `ocr_fast` tardan más que un cache hit (orden de segundos en CPU, mitigado con `202` + SSE).
- **Calidad variable en fotos difíciles:** envases curvados o con poca luz pueden requerir fallback `ocr_vlm` o disputa comunitaria (`dispute_ocr`).
- **Consistencia del índice visual:** cambios de `model_version` de `SigLIP 2` exigen re-indexar `product_visual_embeddings` manteniendo el campo `model_version` para convivir o migrar por lotes.

## Compliance & Licenses

| Componente | Uso | Licencia | Notas |
|---|---|---|---|
| `pgvector` | Índice HNSW en PostgreSQL | PostgreSQL License | Compatible con uso comercial |
| `SigLIP 2` (ONNX) | Embeddings visuales 768-d | Apache-2.0 | Sin copyleft |
| `RT-DETR` / `YOLOX` (ONNX) | Detección de regiones | Apache-2.0 | Reemplaza YOLO Ultralytics (AGPL-3.0) |
| `RapidOCR` (`PP-OCRv5`) | OCR CPU-first | Apache-2.0 | Sin copyleft |
| `PaddleOCR-VL` / `Qwen2.5-VL-3B` | Fallback VLM opcional | Apache-2.0 | Conectable vía puerto hexagonal |
| Open Food Facts | Consulta de código de barras | ODbL (datos) | Atribución requerida si se redistribuyen datos |
| Ultralytics YOLOv8/v11 | **Excluido** | AGPL-3.0 | Evitado por riesgo de copyleft en SaaS |
