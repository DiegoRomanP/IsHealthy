# Investigación Técnica: Modelos Gratuitos de OCR, Detección y Reconocimiento Visual (2025–2026)

Referencia técnica que respalda el plan de evolución en `.plans/architecture/free-ocr-visual-social-platform.md`.

---

## 1. Objetivo

Eliminar el costo variable por escaneo (APIs propietarias como Gemini Vision) alcanzando precisión de frontera en etiquetas alimentarias reales (texto curvo, denso, multilingüe ES/EN, tablas nutricionales) y re-identificación visual de empaques ya escaneados.

---

## 2. Evaluación de Modelos Open-Source

### 2.1 Detección de regiones en empaques (Cropping)
Recortar `front_pack`, `ingredients_block`, `nutrition_table` y `barcode` antes del OCR reduce ruido de fondo y mejora la tasa de lectura:

| Modelo | Licencia | Pros | Contras / Consideraciones |
|---|---|---|---|
| **RT-DETR / YOLOX** (ONNX Runtime) | **Apache-2.0** | Comercialmente permisivo, ~35–70 ms en CPU, fácil fine-tuning con datasets de etiquetas nutricionales. | Requiere exportar pesos o entrenar sobre dataset abierto (Open Food Facts / Roboflow). |
| **YOLO11n** (`openfoodfacts/nutrition-table-yolo`, `nutriscore-yolo`) | **AGPL-3.0** (Ultralytics) | Pesos ya entrenados en empaques reales por Open Food Facts en Hugging Face. | AGPL-3.0 obliga a liberar el código del servidor en red salvo licencia comercial. |

### 2.2 OCR CPU-First vs. VLM de Frontera

| Categoría | Modelo | Licencia | Tamaño / RAM | Latencia estimada | Fortalezas en empaques |
|---|---|---|---|---|---|
| **OCR clásico optimizado** | **RapidOCR (`PP-OCRv5` ONNX)** | Apache-2.0 | ~30–50 MB / ~250 MB RAM | 120–300 ms (CPU) | Cero alucinaciones (lectura píxel a píxel), gran manejo de texto rotado y denso ES/EN, ideal para CPU sin GPU. |
| **VLM OCR frontera compacto** | **PaddleOCR-VL (~0.9B)** | Apache-2.0 | ~1.2 GB VRAM/RAM | 0.6–1.5 s (GPU) / 3–5 s (CPU) | >96% en OmniDocBench v1.6; excelente conversión de tablas complejas y etiquetas deformadas a Markdown/JSON. |
| **VLM general compacto** | **Qwen2.5-VL-3B / Qwen3-VL-2B** (INT4) | Apache-2.0 | ~2 GB VRAM/RAM | 0.8–2.0 s (GPU) | Comprensión semántica directa a JSON en envases muy arrugados o mal iluminados; mayor riesgo de alucinación si se usa sin validación. |
| **VLM alta densidad** | **DeepSeek-OCR (3B)** / **olmOCR (7B)** | MIT / Apache-2.0 | 3–7B params | Requiere GPU | Diseñados para documentos largos/PDFs; sobredimensionados frente a `PaddleOCR-VL` para etiquetas cortas. |

### 2.3 Re-identificación Visual de Empaques (VPR)

| Encoder | Licencia | Dimensión | Comportamiento en empaques |
|---|---|---|---|
| **SigLIP 2** (`google/siglip2-base-patch16-224` ONNX INT8) | Apache-2.0 | 768 | Entrenado imagen-texto multilingüe: distingue variantes tipográficas en envases idénticos (p. ej., *"Arroz Integral"* vs. *"Arroz Blanco"*). |
| **DINOv2-small** | Apache-2.0 | 384 | Autodirigido puramente visual: muy robusto a deformaciones físicas y ángulos extremos, menos sensible a diferencias solo de texto. |

**Índice vectorial recomendado:** PostgreSQL 16 + **`pgvector`** con índice **HNSW** (`vector_cosine_ops`, `m = 16, ef_construction = 64`, `hnsw.ef_search = 40`):
- Similitud coseno `≥ 0.88`: match de alta confianza (**siempre con banner de advertencia de posible error** + confirmación/re-escaneo).
- `0.76 ≤ sim < 0.88`: devolver top-3 candidatos para selección del usuario o fallback a OCR.
- `< 0.76`: ejecutar OCR completo y registrar nuevo producto + vector.

### 2.4 Código de Barras y Open Food Facts API v2
- **Decodificación:** `expo-camera` (móvil), `BarcodeDetector` / `@zxing/browser` (web) y `zxing-cpp` (servidor).
- **Catálogo abierto:** `GET https://world.openfoodfacts.org/api/v2/product/{barcode}.json` (gratis, ODbL). Entrega ingredientes, `nutriments` por 100 g / porción, aditivos `E-numbers`, grupo **NOVA** y **Nutri-Score**, evitando ejecutar OCR en millones de productos existentes.

---

## 3. Conclusión de Diseño

Ningún modelo único optimiza simultáneamente costo \$0, baja latencia en CPU y precisión en etiquetas deformadas. La solución óptima es una **cascada de 5 etapas** (`SHA-256/pHash` → `Barcode + Open Food Facts` → `SigLIP 2 + pgvector HNSW` → `Detector ONNX + RapidOCR PP-OCRv5` → fallback `PaddleOCR-VL / Qwen-VL`), ejecutando los pasos pesados en un worker asíncrono desacoplado (`apps/ocr-worker`).
