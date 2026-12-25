# Motor de scoring — IsFitNess

Diseño del motor de salud **determinista**. Principio rector: **los modelos de visión/OCR (cascada gratuita de 5 etapas) SOLO extraen datos** del envase (nombre, marca, ingredientes, claims frontales, tabla nutricional); **las reglas locales puntúan**, estiman el grupo NOVA y auditan claims engañosos contra el catálogo de ingredientes. Ningún LLM participa en el score ni en las alertas.

---

## 1. Fórmula final explícita

```
score = clamp(50 + puntos_nutricionales − penalización_aditivos, 0, 100)
```

| Término | Rango | Definición |
|---|---|---|
| `50` | — | Base neutra (producto sin datos negativos ni positivos = 50) |
| `puntos_nutricionales` | −42 .. +25 | Suma de las 5 tablas de nutrientes + bonus de coherencia (§2) |
| `penalización_aditivos` | 0 .. 40 | Suma ponderada por `harm_score` de aditivos/riesgosos presentes, con tope del 40% del máximo (§3) |
| `score` | 0 .. 100 | Entero |

El máximo alcanzable es **75** (50 + 25 − 0): ser "saludable" es deliberadamente exigente, como la categoría A del Nutri-Score. El motor es **función pura**: entrada = datos extraídos + tabla de ingredientes; salida = `HealthScore`. Sin red, sin reloj, sin aleatoriedad, sin estado global.

**Aritmética:** todos los cálculos en `Decimal` (no float) con redondeo `ROUND_HALF_UP`. El score final se redondea a entero. Misma entrada → mismo score, siempre.

---

## 2. Componente (a) — Perfil nutricional por porción

Todos los valores son **por porción** (la extracción normaliza a porción; si el envase declara por 100 g, usa el tamaño de porción declarado). Umbral "azúcares" usa **azúcares añadidos** si el envase los distingue; si no los declara, usa azúcares totales (regla conservativa, sin ambigüedad). Valor ausente/null → 0 puntos y descalifica el bonus de coherencia.

### Tabla de puntos exacta

**Azúcares añadidos (g por porción):**

| Rango | Puntos |
|---|---|
| ≤ 5 | 0 |
| > 5 y ≤ 10 | −5 |
| > 10 y ≤ 20 | −10 |
| > 20 | −15 |

**Sodio (mg por porción):**

| Rango | Puntos |
|---|---|
| ≤ 120 | 0 |
| > 120 y ≤ 400 | −5 |
| > 400 y ≤ 600 | −10 |
| > 600 | −15 |

**Grasas saturadas (g por porción):**

| Rango | Puntos |
|---|---|
| ≤ 1.5 | 0 |
| > 1.5 y ≤ 3 | −4 |
| > 3 y ≤ 5 | −8 |
| > 5 | −12 |

**Fibra (g por porción):**

| Rango | Puntos |
|---|---|
| ≥ 3 | +10 |
| > 1.5 y < 3 | +5 |
| ≤ 1.5 | 0 |

**Proteína (g por porción):**

| Rango | Puntos |
|---|---|
| ≥ 8 | +10 |
| > 4 y < 8 | +5 |
| ≤ 4 | 0 |

### Bonus de coherencia

`+5` **solo si se cumplen las 4 condiciones** (si alguna falla o falta el dato → 0):

1. Azúcares añadidos ≤ 5 g, **y**
2. Sodio ≤ 120 mg, **y**
3. Grasas saturadas ≤ 1.5 g, **y**
4. Ningún ingrediente presente en el producto tiene `harm_score ≥ 50` (según matching de §5).

```
puntos_nutricionales = P_azúcares + P_sodio + P_grasas_sat + P_fibra + P_proteína + bonus_coherencia
```

Rango resultante: −42 (peor caso nutricional) .. +25 (fibra 10 + proteína 10 + bonus 5).

---

## 3. Componente (b) — Penalización por aditivos

Para cada ingrediente `i` de la lista extraída que exista en la tabla `ingredients` (matching §5) con `category ∈ {aditivo, riesgoso}`:

```
contribución_i = harm_score_i × 0.2          # harm 100 → 20 puntos
penalización_aditivos = min(40, Σ contribución_i)   # tope 40% del máximo (100)
```

- Ingredientes con `category = nutriente` **no** contribuyen (su exceso ya se penaliza en §2; así se evita doble conteo de sal/azúcar).
- Ingredientes no encontrados en la BD (`matched=false`) no contribuyen.
- Repeticiones del mismo ingrediente en la lista se cuentan **una sola vez** (dedupe por id de la tabla).

Ejemplos: 1 aditivo con harm 30 → 6 puntos; 2 riesgosos con harm 85 y 70 → 31 puntos; 4 riesgosos con harm ≥ 85 → suma ≥ 68 → tope 40.

---

## 4. Clasificación y colores

| `score` | `classification` | Color | Hex |
|---|---|---|---|
| ≥ 70 | `saludable` | verde | `#22c55e` |
| 40 .. 69 | `moderado` | ámbar | `#f59e0b` |
| < 40 | `no_saludable` | rojo | `#ef4444` |

---

## 5. Tabla `ingredients` y matching

### Esquema

```sql
CREATE TABLE ingredients (
    id          TEXT PRIMARY KEY,                    -- cuid2
    name        TEXT NOT NULL UNIQUE,                -- nombre canónico, normalizado (minúsculas, sin acentos)
    aliases     TEXT[] NOT NULL DEFAULT '{}',        -- nombres alternativos, normalizados igual que name
    category    TEXT NOT NULL CHECK (category IN ('nutriente', 'aditivo', 'riesgoso')),
    harm_score  INT  NOT NULL CHECK (harm_score BETWEEN 0 AND 100),
    description TEXT NOT NULL DEFAULT '',
    source      TEXT NOT NULL DEFAULT '',            -- autoridad: EFSA, OMS/IARC, FDA, Nutri-Score
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

`harm_score` 0..100: 0 = inocuo documentado; 30..49 = controvertido/cantidad-dependiente; 50..69 = vigilado por autoridades; ≥70 = riesgo documentado (OME/IARC). Los `nutriente` llevan `harm_score = 0` fijo y se listan solo para referencia del matching (p. ej. "sal", "azúcar").

### Algoritmo de matching (determinista)

1. **Normalización** de cada texto: NFKC → minúsculas → eliminar diacríticos (NFD y quitar combining marks) → todo carácter no alfanumérico a espacio → colapsar espacios → trim. Ej: `"Jarabe de Maíz HFCS!"` → `"jarabe de maiz hfcs"`.
2. **Nivel 1 (exacto):** el texto normalizado del ingrediente es igual a `name` o a algún `alias` de una fila → match.
3. **Nivel 2 (por tokens):** si no hay match exacto, match si **todos** los tokens de una fila (`name` o `alias`) aparecen como tokens contiguos del texto del ingrediente. Ej: `"jarabe de maiz alta fructosa liquido"` contiene el alias `"jarabe de maiz alta fructosa"` → match.
4. **Desempate:** si varias filas matchean un mismo ingrediente, gana la de mayor `harm_score`; empate → `name` alfabéticamente menor. Sin desempates dependientes del orden de la lista.
5. Sin match → `matched=false`, sin penalización, sin warning.

### Seed mínimo (20 filas)

| name (canónico) | aliases (ejemplos clave) | category | harm | Motivo / fuente |
|---|---|---|---|---|
| `grasa trans` | `grasas trans`, `grasa vegetal parcialmente hidrogenada` | riesgoso | 95 | OMS: las grasas trans industriales deben eliminarse; riesgo cardiovascular |
| `aceite parcialmente hidrogenado` | `aceite hidrogenado`, `shortening` | riesgoso | 90 | Fuente de grasas trans industriales (OMS) |
| `jarabe de maiz alta fructosa` | `hfcs`, `jarabe de maíz de alta fructosa`, `isoglucosa` | riesgoso | 85 | Azúcar añadido ultraprocesado; ligado a resistencia a la insulina en meta-análisis |
| `nitrito de sodio` | `e250`, `nitrito sódico` | riesgoso | 70 | Precursor de nitrosaminas; IARC clasifica la carne procesada grupo 1 |
| `bha` | `e320`, `butilhidroxianisol` | riesgoso | 65 | Antioxidante sintético; IARC 2B |
| `dioxido de titanio` | `e171`, `titanium dioxide` | riesgoso | 60 | EFSA 2021: no se puede considerar seguro como aditivo alimentario |
| `jarabe de maiz` | `corn syrup`, `sirope de maiz` | aditivo | 60 | Azúcar añadido ultraprocesado |
| `aceite de palma` | `palm oil`, `oleo de palma` | riesgoso | 55 | Alto aporte de grasas saturadas (doble vía con §2, se documenta) |
| `aspartamo` | `e951`, `nutrasweet` | aditivo | 55 | IARC 2023: "posiblemente carcinógeno" (2B); JECFA mantiene ADI |
| `nitrato de sodio` | `e251` | aditivo | 55 | Conservante; puede convertirse en nitrito |
| `bht` | `e321`, `butilhidroxitolueno` | aditivo | 55 | Antioxidante sintético; EFSA revaluó ADI a la baja |
| `tartrazina` | `e102`, `yellow 5`, `amarillo 5` | aditivo | 50 | Colorante azoico; EFSA 2023 bajó ADI por hiperactividad infantil |
| `benzoato de sodio` | `e211` | aditivo | 50 | Puede formar benceno en presencia de ácido ascórbico |
| `rojo allura` | `e129`, `red 40`, `colorante rojo 40` | aditivo | 45 | Colorante azoico, mismo grupo de preocupación que tartrazina |
| `maltodextrina` | `maltilosa` | aditivo | 45 | Índice glucémico muy alto; azúcar añadido encubierto |
| `glutamato monosodico` | `msg`, `e621` | aditivo | 40 | Potenciador de sabor; ADI dentro de rangos normales |
| `carragenano` | `e407`, `carragenina` | aditivo | 35 | Controvertido: inflamación intestinal en modelos animales |
| `potasio sorbato` | `e202`, `sorbato de potasio` | aditivo | 30 | Conservante de bajo riesgo documentado |
| `sal` | `sal de mesa`, `cloruro de sodio` | nutriente | 0 | El exceso se penaliza vía §2 (sodio), no aquí |
| `azucar anadida` | `azúcar`, `sucrosa`, `sacarosa` | nutriente | 0 | El exceso se penaliza vía §2 (azúcares), no aquí |

La tabla es un dataset versionado y auditable: cada fila cita su `source`. Ampliarla solo agrega filas (nunca cambia la fórmula), y no rompe el determinismo de productos ya puntuados porque el score se persiste en `Product`.

### Catálogo expandido v2 (125 ingredientes)

La migración `0008_expand_ingredients_catalog.py` amplía el catálogo desde las 20 filas iniciales (`ing_01`..`ing_20`) hasta **125 ingredientes** (`ing_01`..`ing_125`), agregando 105 ingredientes reales con `name` normalizado único, `aliases` (ES, EN y códigos E), `category`, `harm_score`, `description` en español y `source` (`EFSA`, `IARC`, `OMS`, `FDA`, `JECFA`):
- **Colorantes:** `e110`, `e122`, `e124`, `e127`, `e133`, `e150c`, `e150d`, entre otros.
- **Conservantes:** `e200`, `e212`, `e220`, `e223`, `e252`, `e282`.
- **Antioxidantes:** `e310`, `e319` (TBHQ), `e338`, `e385`.
- **Emulsionantes y espesantes:** `e433`, `e450`, `e452`, `e466`, `e471`, `e472e`, `almidon modificado`.
- **Potenciadores de sabor y edulcorantes:** `e627`, `e631`, `e635`, `e950` (acesulfamo K), `e952`, `e954`, `e955` (sucralosa), `e961`.
- **Azúcares encubiertos, grasas y harinas refinadas:** `dextrosa`, `jarabe de glucosa`, `azucar invertido`, `fructosa cristalina`, `polidextrosa`, `harina de trigo enriquecida`, `harina refinada`, `arroz blanco pulido`, `manteca vegetal`, `saborizante artificial`, `colorante artificial`, entre otros.

Nota: el alias engañoso `fructosa` fue eliminado de `ing_03` (`jarabe de maiz alta fructosa`) en la migración `0005`.

---

## 6. Ingredientes a vigilar (`warnings[]`)

Lista determinista, ordenada y sin duplicados. Reglas:

1. **Regla de ingrediente:** todo ingrediente presente con `harm_score ≥ 50` (matched) se lista SIEMPRE. Orden: `harm_score` DESC, luego `name` ASC.
   Shape: `{ "type": "ingredient", "code": "<NAME_CANONICO_EN_MAYUSCULAS_CON_GUIONES_BAJOS>", "message": "Contiene <name> (<category>)." }`
2. **Regla de nutriente:** todo nutriente con puntos < 0 (banda negativa de §2) se lista con su valor exacto. Orden fijo: azúcares añadidos → sodio → grasas saturadas.
   Shape: `{ "type": "nutrient", "code": "ADDED_SUGARS" | "SODIUM" | "SATURATED_FAT", "message": "<nutriente> elevado: <valor> <unidad> por porción (umbral saludable: <umbral de banda 0>)." }`

Los warnings de ingrediente van primero, luego los de nutriente. Un producto puede no tener warnings (`warnings: []`).

---

## 7. Determinismo y pruebas

- **Función pura:** `engine.score(extracted: ExtractedProductData, ingredients: list[Ingredient]) -> HealthScore`. La tabla `ingredients` se pasa como argumento (el caso de uso `ScoreProduct` la carga del repositorio). Cero llamadas de red o disco dentro de la fórmula.
- **Aritmética Decimal + ROUND_HALF_UP** (nunca `round()` de Python, que usa banker's rounding). Ejemplo: suma 27.5 → 28.
- **Tests pytest (sin red):**
  - *Casos dorados:* productos sintéticos con entrada y score esperado fijado (ej: azúcares 6.0g, sodio 210mg, sat 1.2g, fibra 2.0g, proteína 3.5g, HFCS presente → `score = 28`, `classification = "no_saludable"` — idéntico al ejemplo de `.docs/backend/api.md` §9).
  - *Bordes:* exactamente 5g, 10g, 20g de azúcares; 120/400/600mg de sodio; 1.5/3/5g de grasas sat; fibra exactamente 3g; proteína exactamente 8g; boundary de bonus (sodio 121mg rompe bonus).
  - *Tope:* 4+ riesgosos con harm ≥ 85 → penalización = 40 exacto.
  - *Clamp:* peor caso nutricional + tope aditivos → score 0; mejor caso → 75.
  - *Idempotencia:* `score(x) == score(x)` en N invocaciones; `fingerprint` idéntico → score idéntico.
  - *Matching:* aliases con acentos/mayúsculas/puntuación; tokens contiguos; desempate por mayor harm_score; no-match sin efecto.

---

## 8. Ejemplos completos (verificables a mano)

**Ejemplo 1 — Barrita con HFCS** (mismo que `.docs/backend/api.md` §9): azúcares añ. 6.0g → −5; sodio 210mg → −5; sat 1.2g → 0; fibra 2.0g → +5; proteína 3.5g → 0; bonus no (azúcares > 5 y sodio > 120); HFCS harm 85 → contribución 17. `score = clamp(50 + (−5 −5 +0 +5 +0 +0) − 17, 0, 100) = 28` → `no_saludable` (rojo). Warnings: HFCS (harm ≥ 50) + azúcares + sodio.

**Ejemplo 2 — Lenteja enlatada baja en sal:** azúcares 1.0g → 0; sodio 115mg → 0; sat 0.3g → 0; fibra 7.0g → +10; proteína 9.0g → +10; sin riesgosos, único aditivo `potasio sorbato` harm 30 → contribución 6. Bonus: azúcares ≤ 5 ✓, sodio ≤ 120 ✓, sat ≤ 1.5 ✓, pero hay un matched con harm ≥ 50? No (30 < 50) → bonus ✓ +5. `score = clamp(50 + 25 − 6, 0, 100) = 69` → `moderado` (ámbar, a 1 punto de verde). Warnings: ninguno por ingrediente (30 < 50); ningún nutriente en banda negativa → `warnings: []`.

**Ejemplo 3 — Yogur azucarado con colorante:** azúcares 18g → −10; sodio 80mg → 0; sat 2.5g → −4; fibra 0g → 0; proteína 7g → +5; bonus no; `rojo allura` harm 45 → contribución 9. `score = clamp(50 + (−10 +0 −4 +0 +5 +0) − 9, 0, 100) = 32` → `no_saludable`. Warnings: azúcares y grasas saturadas (nutrientes); rojo allura NO se lista (45 < 50).

El ejemplo 1 es exactamente el JSON de `.docs/backend/api.md` §9 (misma barrita, mismo score 28, mismos warnings) — los tests dorados del engine fijan este caso para garantizar que contrato y motor nunca diverjan.

---

## 9. Auditor determinista de claims (`claim_alerts[]`) y grupo NOVA

### Claims Auditor

Reglas deterministas que contrastan `front_claims[]` extraídos del frente del envase contra `ingredients[]`, `nutrition` y `warnings[]`:

| Código | Severidad | Disparo (resumen) |
|---|---|---|
| `MISLEADING_WHOLE_GRAIN` | `high` | Claim de integral/grano entero cuando el primer ingrediente es harina refinada/enriquecida o predominan azúcares añadidos ultraprocesados. |
| `MISLEADING_SUGAR_FREE` | `high` | Claim "sin azúcar"/"0% azúcar" con azúcares añadidos > 0.5 g o azúcares encubiertos (dextrosa, maltodextrina, jarabe de glucosa, HFCS, azúcar invertido, fructosa cristalina). |
| `MISLEADING_NATURAL_CLAIM` | `medium` | Claim "natural"/"artesanal" acompañado de aditivos sintéticos (colorantes artificiales, saborizantes artificiales, conservantes o edulcorantes con `harm_score >= 40`). |
| `MISLEADING_HEALTH_HALO` | `medium` | Claim "fit"/"light"/"ligero"/"saludable"/"keto" en productos con `score < 50`, `nova_group = 4` o múltiples advertencias nutricionales. |
| `MISLEADING_HIGH_PROTEIN` | `medium` | Claim "alto en proteína" cuando `protein_g` por porción es insuficiente o la relación azúcar/sodio/calorías desborda el perfil esperado. |

Cada alerta devuelve `{ "code", "severity", "claim_detected", "evidence": [...], "explanation" }`.

### Heurística de grupo NOVA (`nova_group` ∈ 1..4)

| Grupo | Criterio heurístico determinista |
|---|---|
| `1` | Sin aditivos ni ingredientes riesgosos (`category ∈ {aditivo, riesgoso}`), sin azúcares añadidos, grasas refinadas ni saborizantes. |
| `2` | Ingredientes culinarios procesados simples (aceites, sal, azúcar, miel) sin aditivos industriales ni marcadores de ultraprocesamiento. |
| `3` | Alimentos procesados con pocos ingredientes y conservantes básicos (`harm_score < 40`), sin marcadores cosméticos ni potenciadores. |
| `4` | Presencia de al menos un marcador ultraprocesado (colorantes/saborizantes artificiales, emulsionantes industriales, edulcorantes no calóricos, jarabes/maltodextrina, grasas hidrogenadas, potenciadores de sabor o `harm_score >= 50`). |

---

## 10. Ubicación en el código

- `domain/scoring/engine.py` — la función pura (esta especificación §§1–6).
- `domain/entities/health_score.py` — `HealthScore {score, classification, warnings}`.
- `domain/entities/claim_alert.py` — `ClaimAlert {code, severity, claim_detected, evidence, explanation}`.
- `application/use_cases/score_product.py` — carga `IngredientRepository` y llama al engine.
- `application/use_cases/analyze_product_photo.py` — orquesta cascada de reconocimiento → normalización → `ScoreProduct` → dedupe/persist `Product` → cache Redis por huella.
- `apps/api/tests/test_scoring_engine.py` — pytest sin red (§7).

## 10. Normalización LATAM (`SIN`/`INS`), Aliases (`0009`) y Base de Explicaciones (`$0.00`)

- **Códigos Codex `SIN`/`INS`:** `matching.py` y `domain/knowledge/explainer.py` normalizan prefijos `SIN`/`INS` (incl. sufijos romanos como `SIN 322(i)`, `SIN 339(ii)`, `SIN 407`) a su equivalente `E-number` (`e322`, `e339`, `e407`).
- **Migración `0009`:** agrega aliases LATAM detectados en pruebas reales de supermercado (`jarabe de alta fructosa`, `tartracina`, `tartrazine`, `caramelo clase iv`, `harina de trigo fortificada`, `lecitina de soya`, `fosfato disodico`, `sin 407/322/339`).
- **Base de conocimiento (`ingredients_kb.json`):** `270` entradas curadas en español (alimentos, ingredientes culinarios/refinados, aditivos `E100–E969` y alérgenos con precauciones) + recolector gratuito de taxonomías ODbL de Open Food Facts (`infrastructure/knowledge/off_taxonomy_importer.py`).
