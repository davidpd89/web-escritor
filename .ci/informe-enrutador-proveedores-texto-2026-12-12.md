# Informe de continuidad — 12/12/2026: limpieza de worktrees, enrutador de proveedores gratuitos de texto, perfiles Edge

## 1. Limpieza de worktrees (hecho y comprobado)
- Retirados: `C:/GIT/wt-amazon-audit/.local/reading-amazon-audit/main`, `C:/GIT/wt-amazon-audit` (carpeta residual con `node_modules` borrada) y `C:/GIT/wt-textos-unicos`.
- Nada sin guardar que valga: `wt-amazon-audit` estaba limpio y su HEAD ya está en `origin/main`; el anidado tenía 6.313 cambios, todos salida regenerable (pagefind, `recomendaciones/*`, portadas) de un checkout del 18/11; `wt-textos-unicos` limpio y su commit `469ae0c6f7a` está en `origin/plan/textos-unicos` (PR 2150 ya fusionada). No hizo falta rama de respaldo.
- Intactos: wt-textos-meta, wt-textos-bucle, ia-pulido, ia-audit, meta-paralelo-20261212. (`git worktree list` lo confirma.)

## 2. Enrutador de proveedores (prototipo en esta PR)
Ficheros: `scripts/texto_proveedores.py` (enrutador + cola SQLite `.local/texto-proveedores/cola.sqlite3`), `scripts/texto_proveedores_prueba.py` (prueba con fichas reales y el validador del bucle), `tests/test_texto_proveedores.py` (6 pasan).
Diseño: proveedores por orden groq → gemini → cloudflare → openrouter → ollama; solo los que tienen clave. Un 429 aparca ese proveedor hasta su `Retry-After` (o el «try again in…» del cuerpo) y el trabajo pasa al siguiente; si todos están aparcados espera, o corta la pasada si la espera supera `espera_max` (la cola persiste). Un error que no es 429 no se reintenta en ese proveedor. Sin cupos propios. No imprime claves.

### Qué hay y qué no (comprobado)
| Proveedor | Estado | Límite real medido |
|---|---|---|
| Groq `openai/gpt-oss-120b` | funciona (hace falta `User-Agent`; sin él Cloudflare devuelve 403/1010) | cabeceras: **1000 peticiones/día y 8000 tokens/minuto**. Los 429 llegan por tokens/min (espera 30 s). El tope diario de tokens (~200k según su doc) NO medido. |
| Gemini API | `gemini-2.5-flash` ya no está para cuentas nuevas; funciona **`gemini-3.5-flash-lite`**. Ya no da el 429 largo | **15 peticiones/min por modelo** (`GenerateRequestsPerMinutePerProjectPerModel-FreeTier`), Retry-After de segundos. El tope diario NO se alcanzó con ~150 peticiones hoy; sigue sin medirse. Hay 503 ocasionales («high demand»): se rota. |
| Cloudflare Workers AI | **sin usar**: solo hay `CLOUDFLARE_ACCOUNT_ID`, falta `CLOUDFLARE_API_TOKEN` | — |
| OpenRouter `:free` | **sin usar**: no hay clave | — |
| Ollama + Qwen3 | **no instalado, no medido**. Equipo: i7-10750H 6c/12t, 15,8 GB, sin GPU útil. Estimación (no medida): ~6–10 tok/s con 4B Q4 → 5–8 M tokens serían 8–15 días seguidos. Solo como respaldo marginal. | — |

### Prueba real con el validador del bucle (`reading-texts.py`: cifras y nombres con respaldo, sin copiar 8 palabras, sin valoraciones/muletillas)
- 12 fichas / 6 lotes de 2: 12/12 fichas válidas, 38 bloques.
- 60 fichas / 20 lotes de 3, Groq+Gemini rotando, 153 s: **53 de 57 fichas con respuesta válida (93 %)**, 151 bloques válidos (~2,8/ficha); 1 JSON truncado, 3 fallos 503 de Gemini rotados, 5 × 429 de Groq absorbidos. Rechazos del validador: faltan módulos (25), evidencias inexistentes (11), «ideal para» (6), nombrar «categorías» (4): los frena el validador, no llegan a guardarse. Los rechazados se reencolan con `corregir` como ya hace el bucle (no probado aquí).
- Similitud: contra la sinopsis editorial (Jaccard k=3 con el detector de la PR 2150) máx. 0,196, media 0,031; entre bloques (k=4, ≥0,3): 0 parejas. No se comparó con textos de Amazon (no hay copia local de ellos; el validador ya exige <8 palabras seguidas de la sinopsis).
- Calidad en español: correcta y concreta en la muestra leída (8 bloques); algún bloque `lecturas_afines` es largo y encadenado, y uno afirma «no disponer de versión digital» a partir de que no figura Kindle en `formatos_disponibles` (inferencia floja que el validador no detecta). Revisar a mano una muestra antes de publicar masivamente.

### Cifras (fichas/día) — honestas
- Ritmo medido de la rotación: ~0,35 fichas/s ≈ **1.250 fichas/hora** mientras haya cupo (Gemini aporta unas 45 fichas/min a 15 pet/min × 3 fichas; Groq ~15 fichas/min por el tope de 8000 tokens/min).
- Cupo diario: Groq 1000 peticiones (≈3.000 fichas si el tope de tokens/día no lo corta; con 200k tokens/día serían solo ≈130–400 fichas/día: **hay que medirlo**). Gemini: sin 429 diario visto; si el free tier fuera ~1000 pet/día serían ≈3.000 fichas/día. Con 22.000 fichas: de 4 a 20 días según el tope diario real. El enrutador lo resolverá solo (Retry-After largo → cierra la pasada, la cola persiste y se reanuda).
- Siguiente medición útil: una pasada larga (p. ej. 600 fichas) con la cola persistente y anotar la hora del primer 429 diario de cada proveedor.

## 3. Perfil Edge con Vinted/Meta/ChatGPT/Gemini (hallazgo)
- Según `Perfiles Edge.json` y `Abrir Edge por puerto.bat`: Vinted está en **9229 «Reventa de libros y compras»** (perfil `C:\Temp\rrss-davidporto-edge-9229`; Wallapop, eBay, Milanuncios) y el .bat menciona una copia minimizada de ese perfil en 9239 (reventa de libros). **Hoy escuchan solo 9224, 9240, 9261, 9263 y 9265**: el 9229 está libre. No abrí ni toqué ningún perfil. Intenté leer la lista de cookies para ver qué sesiones tiene y el sistema lo denegó; no lo rodeé, así que **no está comprobado** qué cuentas están logueadas ahí.
- Meta AI: perfil propio **9265** (`%USERPROFILE%\.edge-meta-9265`, sin extensiones), escuchando; la norma prohíbe tocarlo, no lo usé. No he medido si sirve para textos sin gastar cuota (hay worktrees de meta de otros trabajadores con ese trabajo).
- Gemini web: **ningún perfil del lanzador lo lista** (solo `aistudio.google.com/apikey` en 9280, donde se sacó la clave API). No hay evidencia de un Gemini web logueado; la ruta gratuita fiable es la API (arriba), no el navegador.
- ChatGPT: 9263 (consultas), 9261, 9262, 9240, 9230/9331, 9270. El 9263 sigue activo; no lo usé.

## Procesos y limpieza
No abrí navegador ni dejé procesos; archivos temporales en `%LOCALAPPDATA%\Temp\texto-prueba1|2` (cola SQLite + resultados, sin secretos). Sin secretos en este informe.

## Pendiente
- Medir topes diarios reales de Groq y Gemini; pedir `CLOUDFLARE_API_TOKEN` y clave OpenRouter si se quieren esos dos.
- Conectar el enrutador al bucle (`reading-texts.py` consulta hoy a ChatGPT web) detrás de un flag; esta PR NO cambia el bucle.
- Instalar Ollama y medir tok/s solo si hace falta respaldo.

## Prompt para continuar
Lee `.ci/informe-enrutador-proveedores-texto-2026-12-12.md`; ejecuta una pasada larga (`scripts/texto_proveedores_prueba.py --libros 600 --lote 3`) con Groq+Gemini anotando el primer 429 diario de cada uno, y propón conectar el enrutador a `reading-texts.py` con un flag `--proveedor`.
