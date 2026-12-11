# Superprompt para empezar de cero (11/12/2026)

Pega esto en una conversación nueva de Claude Code abierta en `C:\GIT\web-escritor`.

---

Contexto de la web (davidportodiaz.com, repo `davidpd89/web-escritor`). Responde siempre en español.

## Qué pasó el 10-11/12 (dos reversiones)
- El 10/12 por la noche Claude rediseñó por su cuenta la portada, el catálogo /recomendaciones/ y las fichas de libro. A David no le gustó («feísimo»).
- El 11/12 se revirtió todo en la PR **#2101** (rama `revert/diseno-10-12`), que deja la web como el 09/12.
- PR revertidas: #2072 (catálogo compacto D5 PR 1), #2074 (test de lectura en página propia, D5 PR 2), #2075 (portada de tres caminos, D4), #2079 (tarjeta de librería), #2082 (ficha: para quién, formatos, edición, serie), #2086 (título editorial y tarjetas a 4 columnas), #2089 (catálogo móvil con barra de compra fija), #2091 (contratos QA de la portada D4), #2093 (catálogo P0/P1 de GPT High), #2094 (QA Explorar, cabecera compacta), #2095 (lecturas afines como tarjetas), #2096 (formatos con precio primero), #2098 (segundo botón de compra), #2099 (filtros plegados a 6).
- En #2101 hay además tres commits propios:
  - `reading-catalogue.css` del atlas vuelve a `?v=68`;
  - se quita `reading-test-de-lectura` del registro y del mapa del sitio;
  - se cambia la huella de materializar para que la caché de generados no devuelva el registro viejo.
- Lección: el registro versionado no entra en la huella de `materializar_generados.py`. Si solo cambia él, la caché restaura el anterior.
- **Segunda reversión (11/12, tarde), PR #2103** (rama `revert/diseno-09-12`). David pidió volver a antes de #2011 para recuperar:
  - los 4 formatos en las tarjetas (tapa blanda, Kindle, Audible…), con el que falta marcado como no disponible;
  - la portada sin las 4 tarjetas «¿Qué buscas?».
- PR revertidas en #2103: #2011 (facetas en cajas, tramos de precio, tarjeta limpia, que ocultaba los formatos), #2014 (Serie en orden), #2015 (catálogo móvil D4), #2017 (ficha D2 «Sobre el autor»), #2021 (itinerario «Por dónde empezar» D6), #2023 (cajón móvil «Ver N»), #2026, #2027 y #2028 (emociones D5: faceta y páginas /recomendaciones/emociones/), #2030 (pregunta de emoción en el test), #2036 (portada «¿Qué buscas?») y #2068 (fecha tecleable, precio desde/hasta).
- Se conservaron: #1989, #1992, #2034, #2035, #2037, #2040, #2042, #2043, #2047, #2048, #2049, #2054, #2071, #2081, #2085 y #2092, y todo lo que no es diseño.
- Se quitó «Por emociones» del menú (`data/navigation.json`) y del registro. Assets en css 69 y js 68.
- Se mantienen `config/reading-moods.json` y `scripts/reading-mood-verdicts.py`, que ya no tienen páginas propias.
- #2100 cerrada sin fusionar.
- Carga nocturna del 11/12 (run 48693367783): bien. Su PR de datos, #2097, está fusionada.
- Se conservó todo lo que no es diseño: CI, carga, datos, monetización (documentos) y ADR.

## Reglas de David que siguen vigentes
- **Diseño solo a petición:** ningún cambio visual (portada, catálogo, fichas, menús) sin que David lo pida, y de uno en uno. Los pendientes de diseño (catálogo móvil, «Diseño PR 2», nueva página de inicio, menús) esperan a que los pida.
- Commits:
  - con identidad bot: `-c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com"`;
  - terminados en `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- PR:
  - con la plantilla del skill /pr;
  - `gh pr merge N --auto --squash`;
  - update-branch de una PR cada vez.
- No fusionar #1892, #1969, #2032, #1714 ni `revision/paquete-*` (#2088). No tocar #2087.
- GPT solo en Edge 9263, y cerrar siempre la pestaña propia.
- No tocar los procesos de los bucles de textos y fichas (`bucle.py`, `bucle_fichas.py`, `wt-textos-bucle`) ni los de Edge 9265.
- No usar heredoc ni sed con barras invertidas: escribe ficheros con Write más un .py.
- Nada de `git stash` en el repo vivo ni marcadores para saltar la CI.
- Nunca pedir tarjeta. Robots y Cloudflare los decide solo David.
- Trabajo por tareas, informe en `.ci/` y pendientes en `.ci/PENDIENTES.md`.

## Pendientes (detalle en `.ci/PENDIENTES.md`, rama `docs/informe-2026-12-02`)
- Cuota GPT medida en tokens: Instant para lo masivo, High para arquitectura. Medir calidad y consumo. `fichas-editorial` sigue en High.
- Bucle de Perplexity (textos) parado: cupo agotado y EPIPE.
- Arquitectura de CI:
  - coordinador único de Playwright;
  - un solo workflow de QA de navegador;
  - build único compartido entre jobs;
  - build incremental;
  - P0 GPT: errores tipificados y foto del raw;
  - cargas pequeñas y frecuentes;
  - un mes estable sin intervención.
- Backlog de #2005 (CodeRabbit Minor). Gancho pre-push de la puerta previa sin instalar.
- 100 % automatizado: alta → texto → foto → clasificación.
- Editoriales: aparcado hasta que libros y autores estén al 100 %.
- Hubs y enlazado, puerta de indexación, «libros parecidos», orden de sagas.
- GSC del 08/11 al 05/12: 7 149 clics, CTR 2 %, posición 8,5.
- Monetización, cosa a cosa: `.ci/monetizacion/README.md`.
- Afiliados: `.ci/estado-2026-12-04.md`.
- IDs de seguimiento de Amazon por ubicación: los crea David.
- Portada por bloques (`.ci/portada-v07/`): solo inspección.
- README y documentación pública.
- CodeRabbit no revisa `revision/paquete-*` porque el autor es un bot sin asiento.
- Vídeos de YouTube por zona.

## Enlaces
- Informe: `.ci/ci-cuello-2026-12-10.md` (rama `docs/informe-2026-12-02`, sección «11/12 mañana: vuelta al diseño anterior»).
- Pendientes: `.ci/PENDIENTES.md` en la misma rama.
- Memoria: `feedback-diseno-solo-a-peticion.md`.

Primero comprueba que #2101 y #2103 están fusionadas. En producción, las tarjetas de /recomendaciones/ deben mostrar los 4 formatos y la portada no debe tener «¿Qué buscas?». Después espera instrucciones de David.
