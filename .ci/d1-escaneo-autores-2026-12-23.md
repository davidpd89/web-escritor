# D1: posicionamiento por escaneo de autores y editoriales (piloto, 23/12/2026)

Tarea p102 (fila D1 de `.ci/PENDIENTES.md`). Rama `d1-escaneo-autores`. Plan de base: `.ci/posicionamiento-d4-2026-12-23.md` (#2727).

## Qué se reutiliza

- Driver de Edge: p96 (reseñas con Edge y GPT) sigue **pendiente** en la cola y no dejó nada. Uso el `Lector` CDP de
  `scripts/amazon_edge.py` (lanzador minimizado, pestaña de fondo, cierre por perfil) con otro puerto y otro perfil.
- GPT: `scripts/gpt-consulta.mjs` (Edge 9263, `GPT_MODO=instant`; abre su pestaña y la cierra tras cada consulta).
- Validador de inferencias de #2733 (`reading-texts.py`: `inferencia`, `OPINION`, `META`, `AI_TELLS`, `INTERCAMBIABLE`) y
  `reading_evidence.INFERENCIA`. Normas 5, 8 y 9 del plan D4 (calco, fuentes mínimas y forma).

## Cambios

- `scripts/escaneo_posicionamiento.py` (nuevo): `candidatos`, `escanear`, `escribir`, `validar [--publicar]`, `piloto
  [--minutos N]` (pasadas reanudables; la lista del piloto queda fija en `.local/escaneo/piloto.json`).
  - Escaneo: Edge propio en un puerto libre desde 9300 (nunca los reservados: 9222-9224, 9227, 9229, 9237, 9239, 9240,
    9261-9263, 9265, 9266, 9270, 9275, 9280), perfil temporal en `%TEMP%`, `--disable-extensions`, sin imágenes. Busca
    en Google `"<nombre>" escritor|editorial` (dos páginas de resultados; si sale captcha, DuckDuckGo HTML), sigue los
    `/goto?url=` de Google y guarda hasta 10 webs que nombran al autor en `.local/escaneo/<tipo>/<slug>.paginas.json`.
    Al salir mata todos los msedge del perfil y lo borra, también si el arranque falla.
  - Filtro: fuera Amazon, tiendas, librerías y papelerías (por host), buscadores, redes con muro y **nuestra propia
    web** (davidportodiaz.com).
  - Escritura: prompt fijo `scripts/templates/escaneo-posicionamiento-prompt.md` (v1): solo las páginas dadas, de 2 a 4
    frases, ≤ 850 caracteres, sin juicios; evidencias con dato, URL y **cita literal** de esa página. Hasta 2 correcciones
    en el mismo chat.
  - Validación: forma + #2733 + `reading_evidence.clasificar_escaneo` (nuevo): la URL es del escaneo y no es tienda, la
    cita está en esa página, al menos dos webs, ninguna cifra ni nombre propio fuera de las páginas, sin calco (ni 5
    palabras seguidas ni más del 30 % de tríos). Lo que no pasa no se copia a `data/`.
- `data/posicionamiento-escaneo/{autores,editoriales}/<slug>.json`: 9 textos validados (la cita no se publica, solo dato y URL).
  El builder **no** los lee aún (lo vigila el test).
- `tests/test_escaneo_posicionamiento.py`: validador con casos sintéticos (cada clase de fallo), filtro de webs, puertos,
  prompt, corrección en el mismo chat y contrato del formato de `data/posicionamiento-escaneo/`.

## Resultado del piloto (10 autores y 5 editoriales con ficha y sin texto propio, por número de libros)

| Slug | Webs | Resultado |
|---|---:|---|
| simon-spurrier | 10 | publicado (12 evidencias, 5 webs) |
| fiodor-m-dostoievski | 10 | publicado |
| astrid-lindgren | 7 | publicado |
| cees-nooteboom | 10 | publicado |
| rafael-marin-trechera | 5 | publicado |
| eduardo-vaquerizo-rodriguez | 8 | publicado |
| planeta-comic | 8 | publicado |
| booket | 7 | publicado |
| montena | 3 | publicado |
| gema-aguilar | 5 | GPT devolvió vacío (no la identifica con seguridad) |
| nexus-edition | 3 | GPT devolvió vacío (no es una persona) |
| jose-maria-garcia-paez | 0 | sin webs que no sean tiendas o la nuestra |
| antonio-madrid-vicente | 0 | ídem |
| penguin-bolsillo | 1 | ídem (solo librerías) |
| norma-editorial | 6 | sin texto: el Edge 9263 dejó de responder o falló el selector de modelo en 3 intentos |

Chats: Spurrier <https://chatgpt.com/c/6b2c14fd-6108-83eb-a025-8170fc176614>, Lindgren
<https://chatgpt.com/c/6b2c096e-cba4-83eb-8b82-f9e6b27bdf59>, Montena <https://chatgpt.com/c/6b2c23e1-b8a4-83eb-b6f9-46603f958da6>
(el resto, en `.local/escaneo/*/*.texto.json`).

## Verificaciones

- Leídos a mano los 13 textos que pasaron la primera vez. **Fallo encontrado**: 4 se apoyaban en librerías
  (Penguin Bolsillo: «6483 resultados para Editorial…») o en nuestra propia web. Endurecí el filtro, la validación
  rechaza ya evidencias de tiendas y retiré esos 4 de `data/`; al reescanear, 3 se quedan sin webs válidas.
- Revisadas las citas de Spurrier, Lindgren y Montena contra su página: literales y del dato que dicen.
- `tests/test_escaneo_posicionamiento.py` + `tests/test_reading_evidence.py`: 20 passed. Los 4 tests previos al push: 63 passed.
- Cada pasada terminó con 0 procesos msedge del perfil de escaneo. Un arranque fallido dejó 5 una vez: los cerré y
  `EdgeEscaneo` ya cierra también en ese caso.
- `puerta_previa.py`: 156 contratos (importan el builder, que importa `reading_evidence`). Según la norma no la corro
  entera; la subtanda de 30 que recorre `scripts/templates/` agotó el tiempo sin veredicto. **La cubre Actions.**

## Fallos e incidencias

- Bash corta hacia los 5 min: las pasadas se lanzaron desde PowerShell con `--minutos`.
- El Edge 9263 estaba apagado. Lo arranqué con su perfil (`C:\Users\pblac\.edge-gpt-9263`) y, al final, iba a ratos.
  **Sigue abierto** porque es el servicio de GPT de Claude.
- `gpt-consulta.mjs`: el clic del selector de modelo falla a veces (timeout de 15-30 s). Reintentar funciona.
- Las tareas Windows de textos siguen desactivadas: no las he tocado.

## Pendiente

1. Norma Editorial: `python scripts/escaneo_posicionamiento.py piloto` con el 9263 sano (el escaneo ya está guardado).
2. Pintar estos textos en la ficha (autor/editorial) con sus fuentes visibles: decisión de diseño de David y tarea del builder.
3. Extender por lotes (`--autores N --editoriales M`) si el piloto convence. Mirar antes la cuota de Google: ninguna
   búsqueda dio captcha en 15 autores.
4. Autores con ficha que solo aparecen en tiendas (García Páez, Madrid Vicente): no tendrán texto por escaneo.
