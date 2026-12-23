# SEO D4, tareas 0 y 1: grupos de medición y auditoría de evidencia (23/12/2026)

Origen: `.ci/posicionamiento-d4-2026-12-23.md` (PR #2727). Rama `feat/seo-grupos-auditoria`. **No se retira ni se
regenera nada**: los procesos de fichas siguen desactivados y el HTML no cambia. La retirada es la tarea 2.

## Cambios

- `scripts/seo_grupos.py` (tarea 0): obra = `work_id` de `data/reading-works.json` (verificadas y probables) o, si la
  ficha no está en ninguna, la propia ficha. Cubo = SHA-256 de `seo-d4-2026-12:<obra>` mod 100. Control: cubos 0-19
  (20 %), nunca se trata. Fase N % (10, 25, 50, 100; vigente `FASE = 10`) trata el N % de los cubos 20-99; subir de
  fase solo añade obras. Informe: clics, impresiones, CTR y clics por 1.000 fichas, GSC clásico y `generativeAi`, por
  grupo, desde el JSON de `gsc_rendimiento.py --salida`.
- `scripts/gsc_rendimiento.py`: `todas_las_paginas(..., alcance=)`; el bloque `ia` guarda además
  `todas_las_paginas` de `generativeAi` (antes solo las 50 primeras, que no sirven para comparar grupos).
- `.github/workflows/gsc-sitemaps.yml` (lunes 05:17): paso nuevo que corre `seo_grupos.py` (resumen del job y
  `seo-grupos.md` en el artefacto `gsc-rendimiento`). Lee `data/reading-works.json` con `git show` (el checkout solo
  trae `scripts/`); sin catálogo, la columna «fichas publicadas» sale vacía.
- `scripts/reading_evidence.py` (tarea 1): `clasificar(bloque, ficha)` → keep / deterministic / regenerate /
  suppress con motivo. Reglas:
  - `que_formato_elegir` → suppress (el selector ya lo dice).
  - `esta_edicion` → keep solo si nombra un extra (traducción, prólogo, notas, edición anotada…) que también está en
    una fuente que cita: sinopsis editorial real, campo `edicion` o traducción. El título no cuenta.
  - Cita la sinopsis editorial **real** (`has_real_synopsis` del builder; la descripción de plantilla que
    `reading-texts.py` también llama `sinopsis_editorial` no cuenta) → keep, o regenerate si infiere del título,
    subtítulo, tapa, Kindle o páginas (regex `INFERENCIA`).
  - `lecturas_afines` con `afines_catalogo` → deterministic (enlace sin prosa); edad, avisos, saga o traducción →
    deterministic.
  - La ficha tiene sinopsis real y el bloque no la usa → regenerate. Lo demás → suppress.
- Contratos: `tests/test_seo_grupos.py` (mismo grupo en otro proceso con otro `PYTHONHASHSEED`, valores fijados,
  ediciones de una obra juntas en todas las fases, el control no cambia, las fases solo añaden, suma por grupo) y
  `tests/test_reading_evidence.py` (los tres ejemplos reales del informe D4 → suppress, con sus evidencias reales;
  `esta_edicion` con traducción y prólogo verificados → keep; plantilla ≠ sinopsis; cruce con GSC).

## Cifras medidas (corpus de origin/main del 23/12, 28.156 fichas publicadas con textos)

GSC local: `.local/seo-auditoria/gsc-rendimiento.json` (22/11-19/12/2026, 28 días; 10.981 clics, 594.712
impresiones; 18.948 páginas). Una ficha cuenta en cada módulo que tiene.

| Módulo | keep | deterministic | regenerate | suppress | Total | Clics de fichas con suppress |
|---|---|---|---|---|---|---|
| para_quien | 5.256 | 2 | 308 | 22.590 | 28.156 | 4.817 |
| lecturas_afines | 4.743 | 23.124 | 277 | 7 | 28.151 | 0 |
| que_formato_elegir | 0 | 0 | 0 | 27.945 | 27.945 | 8.894 |
| temas_y_enfoque | 1.568 | 0 | 21 | 1.400 | 2.989 | 340 |
| encaje_documentado | 2.168 | 0 | 113 | 48 | 2.329 | 8 |
| esta_edicion | 202 | 0 | 361 | 510 | 1.073 | 51 |
| como_se_utiliza | 224 | 0 | 4 | 335 | 563 | 14 |
| contenido_y_uso | 264 | 0 | 1 | 187 | 452 | 61 |
| edad_y_formato | 56 | 13 | 6 | 0 | 75 | 0 |
| edad_y_sensibilidad | 49 | 0 | 0 | 0 | 49 | 0 |
| **Total** | **14.530** | **23.139** | **1.091** | **53.022** | **91.782** | |

Por ficha, lo que quedaría al retirar los suppress (y sustituir los deterministic por plantilla o enlace):

| Fichas | N | Clics (28 d) | Impresiones |
|---|---|---|---|
| Con algún bloque keep | 5.540 | 4.127 | 196.965 |
| Sin keep, con algún regenerate | 25 | 6 | 216 |
| Solo plantillas (deterministic) | 22.581 | 4.817 | 138.681 |
| Sin ningún bloque | 10 | 0 | 10 |

Lectura: el 58 % de los bloques es suppress y 22.581 fichas (80 %) se quedarían sin prosa de IA; esas fichas suman
4.817 clics en 28 días (44 % de los clics del sitio). Por eso la retirada tiene que ir por fases con control. Los
keep de `para_quien` (5.256) cuadran con las ~5.581 fichas con sinopsis editorial.

Grupos (fase 10 %), mismo periodo:

| Grupo | Fichas | Clics clásicos | Impresiones | CTR | Clics/1.000 fichas | Clics IA* |
|---|---|---|---|---|---|---|
| tratamiento | 2.175 | 816 | 26.974 | 3,03 % | 375,2 | 10 |
| control | 5.590 | 1.719 | 56.812 | 3,03 % | 307,5 | 75 |
| resto | 20.391 | 6.462 | 253.559 | 2,55 % | 316,9 | 170 |

\* IA: el JSON local solo trae las 50 primeras páginas de `generativeAi`; desde el próximo lunes llegan todas.
La línea base ya difiere entre grupos (375 frente a 307 clics por 1.000 fichas): la tarea 2 debe comparar la
**variación** de cada grupo frente a su propia base (diferencia en diferencias), no el valor bruto.

Comprobación manual: muestra aleatoria de 8 bloques (keep de `para_quien` y `esta_edicion`, suppress de
`temas_y_enfoque`, regenerate de `para_quien`): los ocho bien clasificados.

## Verificaciones

- `pytest tests/test_seo_grupos.py tests/test_reading_evidence.py tests/test_gsc_rendimiento.py` + los cuatro rápidos
  de la norma: 76 passed.
- `puerta_previa.py --lista`: 156 contratos (más de 50): no se corre entera en local, la cubre Actions. Corridos en
  local, juntos, los 16 de workflows, scripts y git: pasaron de 15 min sin terminar en este disco (sin veredicto). Aparte
  pasan `test_workflow_policy`, `test_workflow_dependencias_python` y `test_workflow_claves_unicas` (19 passed). El
  resto lo cubre Actions: sin comprobar en local.
- Auditoría completa: 5 min 31 s leyendo `data/reading-texts` (28.256 ficheros).

## Pendiente

- Tarea 2 (sesión nueva): retirar del HTML los suppress del grupo tratamiento (`seo_grupos.grupo_libro`) con
  `reading_evidence.clasificar`, sin borrar datos; mismo filtro en metadescripción, tarjeta, JSON-LD y Pagefind;
  contrato `tests/test_modulos_con_evidencia.py`.
- `reading-texts.py` aún no usa `reading_evidence` (la generación está desactivada); el regex de extras de edición
  está duplicado a propósito para no importar el builder.
- Primer informe semanal completo de IA por grupo: el lunes 28/12 (gsc-sitemaps.yml), sin verificar todavía.
- Límite: si una ficha suelta entra después en una obra de `reading-works.json`, toma el grupo de la obra.
