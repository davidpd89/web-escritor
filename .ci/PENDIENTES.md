# Pendientes (lista viva) — actualizada 15/12 08:10

## ACTIONS: registro problema → solución permanente (jefe, desde 17/12; mantener vivo)
Regla de David (17/12): cada problema detectado se apunta aquí con cifras, causa y **arreglo permanente** (contrato, test, workflow o método automático), no con un parche. Una fila se marca `[x]` solo cuando ese arreglo está **en main** y se ha **verificado** en una ejecución real. Los parches temporales se anotan como tales, junto a la tarea que los sustituye. Cada informe en `.ci/` con un hallazgo de CI añade o actualiza su fila.
Síntoma global: un cambio mínimo tarda unas 3 h en fusionar. Objetivos (SLO, revisión GPT del 17/12):
- De lista a todo lo requerido en verde: p50 ≤25 min y p90 ≤45 min.
- Del verde a la fusión: p50 ≤5 min y p90 ≤15 min.
Análisis completo en `.ci/actions-gpt-revision-2026-12-17.md`.
- [ ] P1 **Validación sobre una base vieja.** Una PR se valida contra un main que ya ha cambiado. Ejemplo: #2396, un test de repo completo que pasaba en la fusión congelada y fallaba con el main actual.
  - Arreglo permanente (ADR 0008): controlador de fusión en serie en modo real y, después, strict en el ruleset.
  - Tareas: c2 (arreglar el controlador), después controlador en modo real y después la PR de strict. Las dos últimas aún sin tarea; crearlas al fusionarse c2.
  - Verificación: 0 PR fusionadas con rojo en main en 7 días.
- [ ] P1 **El controlador aparta PR en rojo por una base vieja.** `decidir_pr()` mira el rojo antes que `behind`. Ejemplo: #2410 el 17/12 (1 commit por detrás, test_salida_qa_js ya arreglado en main).
  - Arreglo: si está en rojo y por detrás, hace update-branch; si está en rojo y al día, la aparta. Con test.
  - Tarea: c2, en espera de #2366.
  - Parche temporal: el jefe hace update-branch a mano.
- [ ] P1 **El controlador lee rulesets desactivados.** `leer_ruleset()` los recorre todos.
  - Arreglo: leer `rules/branches/main`, con test. Tarea: c2.
- [ ] P1 **«Contratos en main tras fusionar» se cancela solo.** Tiene `cancel-in-progress: true`; el 17/12 hubo 6 validaciones de main canceladas seguidas.
  - Arreglo: `cancel-in-progress: false` (ADR 0009, punto 2). Tarea: c2.
- [ ] P1 **Carrera entre push y `gh pr ready`.** La ejecución del push (payload con draft=true) cancela la de ready y la puerta falla con la PR ya lista. Un rerun no sirve porque reutiliza el payload. Ejemplo: #2412 el 17/12; se perdieron 25 min.
  - Arreglo: la puerta consulta el estado vivo de la PR por la API, con un contrato que lo exige. Tarea: c3.
  - Parche temporal: norma de los trabajadores de esperar 60 s entre el último push y ready.
  - Efecto secundario: devolver la PR a borrador quita el auto-merge.
- [ ] P1 **QA pesada (lighthouse, pa11y y reflow) en cada PR.** Gasta runners y alarga la cola.
  - Arreglo (ADR 0009): esa QA corre en push a main y por la noche, de forma coalescente; la PR solo lleva 4 workflows, con el contrato `test_workflows_pr_exactos`.
  - Tareas: #2366 y después b2-jefe15b (ruleset con copia previa; de 10 a 7 contextos).
- [ ] P1 **`content-indexes` agota sus 40 min.** Pendientes de los datos de a0m (`.ci/actions-causas-2026-12-17.json`) antes de crear la tarea.
- [ ] P1 **radar-clock dejaba un job abierto hasta 110 min** esperando la CI y relanzándose.
  - Arreglo: el job abre la PR con la App, activa el auto-merge y termina (30 min); el guardián cierra los radares de cualquier día. PR #2415.
  - Verificación pendiente en la primera ejecución real: PR de la App, auto-merge, CI, deploy-pages, y cierre de #2397 y #2408.
- [ ] P2 **Sin medición por etapas.** No sabemos cuánto se pierde en borrador, en la espera del verde, en update-branch, en reintentos o en cancelados.
  - Arreglo: métricas por PR desde la timeline y los jobs por intento; lo que falte queda como «desconocido», nunca como 0. Comparar con los SLO cada día (pulso).
  - Tarea: a0m (medición) y después la tarea de métricas.
- [ ] P2 **Los tests no tocados pueden fallar por la combinación de dos PR.**
  - Arreglo: herramienta de diagnóstico `fusion_recalculada.py` (ADR 0010, no es paso de la puerta). Tarea: e3.
- [ ] P2 **Riesgo de la cola en serie:** a unos 35 min por candidato, salen 1,7 fusiones por hora.
  - Arreglo: protección contra la inanición de la cabeza de cola en el controlador; medir con las métricas. Sin tarea hasta que el controlador esté en modo real.
- [ ] P2 **actionlint y zizmor** dentro de jobs ya existentes, sin workflow nuevo.
- [ ] P2 **Las PR en conflicto (DIRTY) se quedan paradas** sin que nadie las vea. Tarea: h1 (samuel). Pendiente: convertirlo en detección automática en el pulso.
- Medición de a0m (#2418, `scripts/ci_tiempos.py`): 289 PR fusionadas entre el 10 y el 17/12.
  - Del último push a la fusión: p50 46 min, p90 211 min. De lista a fusión: p50 77 min, p90 530 min.
  - El 26 % de las PR pequeñas tarda 3 h o más.
  - `Required merge gate` es el último check en ponerse verde en el 81 % de las PR.
- [ ] P1 **Espera de runner por niveles en serie** (plan → matriz → resumen): 1.888 min al día. Es la causa nº 1.
  - Cada push lanza unos 35 jobs, y 14 duran menos de 90 s.
  - Arreglo: juntar los jobs cortos, quitar niveles y añadir un contrato con tope de jobs. Tarea: f2, en espera de #2366 y c2.
- [ ] P1 **Pushes abandonados: 48,8 % de los minutos de espera.** Son fallos propios, merges de main con la puerta ya verde y runs cancelados.
  - Arreglo: puerta local antes de cada push (norma ya vigente), el controlador solo actualiza cuando hace falta (c2 y modo real) y la carrera push/ready (c3).
- [ ] P1 **Rachas en rojo en main que nadie ve:** `reading-failure-resilience` lleva 37 seguidos y `recommendations-browser-qa` 16.
  - Arreglo: f1 para resilience y a3 para browser-qa. La detección automática de rachas va en f3.
- [ ] P1 **El pulso y la autorreparación no corren desde el 11/12.** La tarea `web-escritor-autorepair` está Disabled.
  - Arreglo: f3 hace que el pulso corra programado, sin LLM e independiente de la autorreparación, y que detecte rachas rojas y PR bloqueadas más de 60 min.
- [ ] P2 **Una ejecución cancelada publica FAILURE** (#2415, run 49998752130, 17/12 07:13Z): la concurrency cancela la ejecución vieja, pero el job final tiene `if: always()`, corre con PREVIA=cancelled y deja un rojo falso en el rollup hasta que termina la nueva. Confunde a vigías y controlador. Pasa lo mismo en content-index-check («Todos los grupos en verde», #2412, run 49995799575).
  - Medido el 17/12 a las 07:32Z: 40 ejecuciones en cola y 8 en curso. El reemplazo de #2412 llevaba 14 min en cola, porque cada PR lanza pa11y, reflow y lighthouse (fila «QA pesada en cada PR»).
  - Arreglo: `if: !cancelled()` en los jobs agregadores y contrato `test_job_final_no_falla_al_cancelar`. Tarea: c4, en espera de c3 porque toca el mismo workflow.

## 16/12 (jefe13) — redirecciones/404 de samuel89 (PR #2352): decisiones del jefe
- [ ] A) URL con mayúsculas → 404. NO tocar Cloudflare. (1) 404.html redirige en el navegador a la versión en minúsculas si existe (comprobar que funciona hoy); (2) contrato en la puerta de enlaces/SEO ya existente: ningún href/canonical/sitemap/og:url interno con mayúsculas en la ruta; arreglar en el builder de origen con test; (3) URL externas con mayúsculas que dan 404: impacto bajo, aceptadas. Estado: hecho en la PR jefe13 (404-redirect con minúsculas + contrato uppercase-path en check-internal-graph; 0 casos en origen). Pendiente CI/fusión.
- [ ] B) data/bot-books.json (1.805 de 26.125 libros; regenerar entero ≈25 MB rompe test-book-finder). NO regenerar entero ni subir el tope. Rediseñar como índice compacto solo con los campos que se consumen (o troceado), generado por el builder de cada carga, consumidor y test-book-finder ajustados, contrato --check de cobertura total. Estado: hecho en la PR jefe13 (índice en 16 trozos, 26.125/26.125, 11,9 MB, publicado en recomendaciones/, --check de cobertura). Causa: data/ no se publicaba (404). Pendiente CI/fusión y despliegue del worker (David).

## 15/12 mañana (jefe) — ver .ci/jefe-2026-12-15-manana.md
- [x] #2286 fusionada 06:44 UTC. Samuel42 acabado; worktree borrado.
- [x] Cuarentena lote 1 «título repetido» (9788470749919, 9788413197845): la carga corrió antes de #2269; con main dan 0 repetidos. Se liberan en la próxima carga, sin regla nueva. 9781329655430 (título «A») se queda en cuarentena a propósito.
- [x] Samuel43 (07:51): filtros numéricos sin libros + coste del primer filtro móvil, cifra antes/después. → #2288 FUSIONADA.
- [x] Carga 15→16/12: sin 422 de despacho (lote 2) ni fotos de autor (lote 3); liberadas las dos fichas; #2285 cerrada o sustituida. → #2284 y #2286 en main; queda solo verificar. VERIFICADO 16/12: #2285 cerrada 16/12 00:12Z (sustituida por #2330, cerrada, y esta por #2345, abierta y DIRTY); sin 422 de despacho; fotos de autor: aviso de 5 sin fichero (sus fichas salen sin foto), 0 fallos. Cuarentena: ver informe.

## David 15/12 mañana (con capturas) — NO OLVIDAR
Tarjeta del libro:
- [x] (PR fix/tarjeta-precio-formatos) Caja de precio rota: «Tapa dura / blanda — / 21,03 €». Dura y blanda juntas; sin «—» cuando falta un precio.
- [x] (PR fix/tarjeta-precio-formatos) Caja de precio en tono marrón/crema: pasar a azul de la web (al menos el borde).
- [x] (PR fix/tarjeta-precio-formatos) Kindle sale sin caja y Audible no sale: deben salir siempre; sin libro → enlace de prueba gratis (Kindle Unlimited / Audible) de afiliado.
- [x] (PR fix/tarjeta-precio-formatos) «· 320 páginas» desalineado (tarjeta de «Debate»).
- [x] (PR fix/tarjeta-precio-formatos) Cinta «PRÓXIMAMENTE» sobre la portada ilegible/cortada.
Filtros:
- [x] Chips de género con colores mezclados y sin gusto: botones más elegantes y cómodos, color único de la web. → EN PR #2302 (samuel47, auto-merge; QA arreglada para recuentos «1.234» en d2e606f6110). → fusionada 15/12
- [x] «Todos los géneros» no se entiende como desplegable: usar un desplegable que se lea como filtro; si quedan chips, solo los más usados (Romance, Fantasía, Thriller…, no Manuales), máximo 2 líneas. → EN PR #2302. → fusionada 15/12
- [x] Modal «Ordenar»: el botón CERRAR queda mal bajo/sobre el select; tras ordenar, llevar al inicio de los resultados. → EN PR #2302. → fusionada 15/12
Procesos:
- [x] Testeo de la web en vivo: ronda GPT (.ci/gpt-prueba-vivo-2026-12-15.md) + Playwright ordenar/filtrar 390/320 (.worktrees/pw/interacciones.js). Fallos de ordenar/recuentos → tarea-samuel45.
- [ ] Hallazgos GPT 15/12: HECHO sr-only «En Amazon en Amazon» (#2297) y FAQ de autor (#2298); ASIGNADO a samuel (tarea-samuel-jefe-fechas.txt, encadenada tras samuel47): fechas >=2028 y títulos con autor/sello dentro. POR DISEÑO: autores sin página (catálogo no crea fichas); rótulo «Un libro en Amazon» (ancho #2048). COMPROBADO 15/12 12:58 en producción (8 fichas al azar): 0 enlaces de Amazon sin tag; las 2-3 búsquedas por formato llevan tag y son a propósito (formato sin precio comprobado); el H1 de la ficha es el título del libro → sin fallo. Recuento 37 vs 43 sin datos para reproducir (probable caché), se cierra salvo que reaparezca. FALTA: editoriales sin enlace (en curso abajo). → fechas: PR #2303 (auto-merge).
- [x] samuel44 (en marcha, PR #2296 DIRTY tras fusionar #2291 v103: rebase + bump). Cadena: samuel47 (filtros UI + ordenar) → fechas. #2291 fusionada 15/12 11:31. → #2296 FUSIONADA 15/12. → fusionada 15/12
- [x] Carga: falta la fuente 2 «completar bibliografía de autores ya en el catálogo» (solo existe presente/futuro por fechas + semillas TTL). → PR #2304 (fuente 2, auto-merge). → fusionada 15/12
  - 15/12 13:20 ASIGNADO a samuel (tarea-samuel-fuente2.txt), encadenado tras fechas (encadena-samuel-fuente2.ps1, PID 35344). 13:19: parado un samuel47 duplicado (lanza.ps1 a mano 12:51, repetía la comparación CSS de #2296); sigue solo 27244.
- [x] Editoriales: crear página para las que no la tienen, enlazarlas desde fichas/tarjetas y añadir su información (Wikidata/web). → #2299 fusionada (579 fichas); sameAs Wikidata ya en main; emparejado nuevo en PR #2305. samuel49 (15:50): fichas de sello finas → noindex. → fusionada 15/12
  - 15/12 EN CURSO (jefe, worktree jefe-edit): `scripts/editoriales_desde_libros.py` crea las fichas confirmadas por todostuslibros (sellos de 3 o más libros) y enlaza los libros; medido: 53 % de los libros sin enlace, 883 sellos candidatos; prueba con 25 sellos: 14 fichas y 1.164 libros. Después: PR solo de data+scripts y auto-merge. Luego: Wikidata (editoriales_wikidata.py) y los sellos con 1-2 libros. Anotado: los grupos de las fichas antiguas con ruido («CAPITÁN SWING LIBROS») → reparar con `group_for`.
  - 15/12 13:20 HECHO, PR #2299 con auto-merge: 579 fichas creadas, 6.709 libros enlazados (sin enlace: 13.882 → 7.173) y 122 grupos reparados. LF verificado; en los libros solo cambian los campos de la editorial. Regeneración de páginas: run 49537602363. FALTA: confirmar la fusión, añadir los alias de los 3 sellos del directorio (lista en C:/tmp/rechazados.json), revisar los 18 nombres no válidos, pasar Wikidata a las fichas nuevas y tratar los sellos de 1-2 libros.
  - 15/12 tarde: los 3 sellos del directorio (Amarante, Ápeiron, Letra r) NO llevan alias: `relevant_publisher` los deja fuera a propósito (modelo por verificar / mixto / coedición) → quedan en texto POR DISEÑO. Los 18 nombres «no válidos» eran reales: arreglado en origen (rama jefe/sellos-nombres: `bare_name` quita paréntesis y forma jurídica, letras Unicode y «/»; LEGAL_FORM único compartido con publisher_key; test). 205 tests verdes. FALTA: tras fusionar #2299, rebasar y `editoriales_desde_libros.py --escribir` para crear esas fichas.

## Formatos Kindle/Audible: SISTEMA, no parche (David 14/12) — encargado a samuel35
Caso: «Sangre roja y poder azul» (9788417528973, ASIN 8417528970) tiene Kindle en Amazon y la web no lo enseña.
Causas: el título trae «(… ) (INCIPIT EDITORES)» y la búsqueda título+autor en KindleStore no casa; la lectura de la
página de producto va a 60 libros/día y este nunca se leyó. Sistema: verificador de todos los publicados (API + página),
contrato «ningún libro sin un formato que existe» con muestra verificada, reparador en origen del título, cifras antes/después.

## Catálogo móvil: petición de David 14/12 (con capturas)
Hechas por Claude desde la sesión principal, salvo lo marcado.

1. Cabecera: «Catálogo» y debajo «Resumen de la semana» + iconos Telegram/Discord queda feo. Poner los iconos al lado del título o moverlos a la guía; comprobar que no afecta a SEO (el h1 sigue siendo texto).
2. Buscador: usar «Buscar por título, autor o ISBN» como placeholder en vez de «¿Qué te apetece leer?» y quitar la línea de encima (mantener label accesible/oculto). Botón/círculo de buscar en azul de la web.
3. Etiquetas de género (Infantil y juvenil, Ensayo, Cómic…): el scroll lateral no se lee bien, no están todas y no son bonitas. Nuevo formato fácil de seleccionar. **Esperando que David elija entre referencias** (portodiaz: `.ci/referencias-menu-categorias.md`).
4. Filtros/ordenar:
   - Pulsar «Filtrar» recarga la página y a veces se queda pillado → testeo a fondo (móvil).
   - Al elegir el primer filtro, desplegar automáticamente el siguiente.
   - Botones «Ordenar / Filtrar» en azul, no negro; con filtros activos el texto se rompe («Filtr ar · 8 activo s»).
   - «No hay libros con estos filtros»: el bloque «Cuaderno» no pinta nada ahí; quitarlo si no aporta SEO. Al aplicar filtros no sube a los resultados: llevar al inicio de los resultados.
   - Filtros dependientes: desactivar (o marcar con 0) los valores que no tienen libros dado lo ya elegido, para filtrar solo sobre lo que existe.
5. Botón compartir en cada libro (icono típico), donde encaje sin tapar nada; comparte la ficha (Web Share API, con copia de enlace de respaldo).
6. El «-X %» de descuento debe salir en rojo.
7. Formatos no disponibles muestran «Buscar»: no tiene sentido. Quitarlos o aprovechar el hueco para enlaces de afiliado propios (Kindle, Audible).

## Principio de David 14/12: un fallo visto una vez no vuelve a pasar
- Corregir los datos al entrar, no apartarlos después: un único reparador comparte detectores con el contrato. Lo que no se pueda reparar va a cuarentena, el lote publica igual y la regla nueva queda registrada para convertirla en reparador. Encargado a samuel29 (`tarea-samuel29.txt`, 14/12), informe en `.ci/samuel29-reparar-en-origen-2026-12-14.md`.
- Un fallo que no es de datos (QA de código rojo en main) no debe hacer perder la carga: #2259 hace que la PR de datos se reanude en vez de rehacerse. Falta además que un cambio de motor no entre con el QA de navegador rojo; se revisa tras el 18/12, cuando la CI deje de estar congelada.

## Arrastrado de la noche
- Samuel (tarea-samuel24.txt, lanzado 06:20): medición de #2241, carga nocturna (run 01:50 atascado, #2247 DIRTY, nodos_sin_mapear, orden por autor, fichas, fotos), fuente de editoriales, ficha del libro, rondas GPT 3-10, gh pr list vacío, informe final `.ci/samuel24-final-2026-12-14.md`.
- Limpieza de worktrees (`descubrir`, `escalon`, `hidratar`, `jer2`, `edit`, `s22-indice`) y Edge 9239.
- Codex sin cuota; cuenta2 96 % hasta 16/12; samuel 1 %; davidpd 28 % (tope 60 %).

## 14/12 mañana — catálogo móvil
- Hecho en PR #2250 (auto-merge): cabecera, buscador azul, compartir, -X % rojo, sin "Buscar" en tarjeta, Cuaderno quitado, siguiente filtro se abre solo, scroll a resultados.
- Falta: formato de etiquetas de género (esperar referencias de portodiaz y que David elija), testeo móvil de filtros en producción tras deploy, huecos Kindle/Audible con enlaces propios, avisar a David.

## REVISAR 17/12 (no olvidar)
- [x] Medir otra vez la CI: python .ci/medir-ci.py. Hipotesis:  0e fallos de Required merge gate bajo de 55 % (12/22) a <25 % con el hook pre-push (.git/hooks/pre-push, automatico en todos los worktrees). Si no baja, revisar con esos datos. RESULTADO 16/12: hipotesis NO confirmada (fallos gate 24 % antes vs 28 % despues; PR con >=1 fallo 23 % vs 34 %; push->verde mediana 34 -> 166 min; cola 110 vs 9 en curso). Ver .ci/medir-ci-prepush-2026-12-16.md
- [x] 18/12 CI descongelada: por que el gate tarda 42 min; docs-only sin Reflow/Pa11y/Lighthouse; merge queue para choques tipo #2250/#2255. Un cambio cada vez, con cifra previa. → 16/12 (.ci/actions-cuello-2026-12-16.md): la puerta tarda 41,5 min p50 por cola (3 etapas en serie con ~7 min de cola p50 cada una) más ~20 min de ejecución. Docs-only: el plan por job ya los saltaba, salvo por un bug (diff de dos puntos: lo que avanzó main contaba como de la PR), arreglado en PR jefe/actions-cuello. La cola de fusión es el controlador del ADR 0008 F1.
- [ ] Codex sin cuota (usage_limit_exceeded 14/12): mirar ~/.codex/sessions por rate_limits cada cierto tiempo; la tarea tarea-codex-catalogo-movil.txt sigue sin ejecutar. → 15/12: la tarea del catálogo móvil pasa a samuel53 (tras #2302).
- [x] (15/12: ya en main) Informe .ci/cuello-botella-ci-2026-12-14.md y .ci/medir-ci.py sin commitear: subirlos dentro de la proxima PR de codigo.

- [ ] #2277 (filtros móvil): `reflow shard 2/3` falla (15/12 00:55) por text-resilience: /recomendaciones/pagina/65 clips=4 en 320/390/768 con resize-text-200 y text-spacing. #2280 (CLEAN) pasa → causa probable en #2277 (tarjeta/panel). Comprobar al acabar el run; si es suyo, arreglar el recorte (min-width:0/overflow-wrap en la pieza que recorta) y no relanzar a ciegas.

- [x] Carga 15/12: lote 2 (run 49428211342) falló al despachar broken-links.yml sobre una rama de datos ya borrada (HTTP 422 No ref found). Encargado en tarea-samuel41.txt (lanzar cuando acabe samuel40). Comprobar que el reintento dejó los datos y que el lote 3/4 pasan. → ARREGLO FUSIONADO #2284 (15/12 04:50); verificar en la carga 15→16/12. VERIFICADO 16/12: runs 15→16/12 (49673334539 y lotes 49682510260, 49690095241, 49696232097) success; 0 HTTP 422 al despachar (el único 422 fue un merge conflict al actualizar la rama de #2330, resuelto por la carga); 26.128 libros publicados. RE-VERIFICADO 17/12 (carga 16→17, run 49940446436, PR de datos #2407): 0 HTTP 422 al despachar; la carga reanudó los datos de #2345 sin nueva consulta. Informe .ci/verificacion-carga-2026-12-17.md.

- [ ] Carga 14-15/12 lote 1 (run 49401953712, PR #2281 fusionada): 994 ediciones verificadas; 3 en cuarentena: isbn-9788470749919 y isbn-9788413197845 (contrato título único: título repetido) e isbn-9781329655430 (título vacío/ilegible); 15 liberadas. El artefacto reading-intake-review NO trae nodos_sin_mapear (solo pr-body, publisher-report y carga-descargar). Comprobar si el reparador `titulo_unico` (#2269) las libera la próxima carga; si siguen en cuarentena, regla en origen. publisher-report: «CI timed out; PR left open: recommendations-browser-qa.yml» (la PR se fusionó luego a mano/auto). PARCIAL 16/12: las dos de título repetido ya no chocan con book_title de main (reproducido) y #2345 no las trae; isbn-9781329655430 («A», autor «a») seguía en cuarentena: reading_quarantine.repair_normalizar no pasaba recuperadores a reparar(). Arreglado en la PR de fix/titulo-vacio-recuperador; sigue [ ] hasta que #2345 o la carga siguiente la libere. → #2345 CERRADA sin fusionar, revisar

- [x] PEDIDO DE DAVID 15/12 (tarjeta del catálogo), encargo listo en C:\Users\pblac\ia\tarea-samuel48.txt: lanzar con lanza.ps1 samuel tarea-samuel48.txt en cuanto acabe samuel47 (filtros-ui, vivo a las 13:58). Maquetación: un formato = etiqueta izquierda y precio derecha en la misma fila; dos formatos = etiqueta arriba y precio pegado debajo; descuento pegado al precio. Verificar enlaces «Prueba gratis» de Kindle Unlimited (hoy /kindleunlimited genérico, sospechoso) y Audible con tag/actionCode que paga Afiliados; mostrar precios cuando existan. → LANZADA: PR #2301 (auto-merge). → #2301 FUSIONADA 15/12 ~16:15.
- [ ] DAVID (necesita su sesión): mirar en Afiliados → Informes → Bonificaciones si se acreditan las pruebas de Kindle Unlimited (3 €) y Audible (10 €) tras unos días; los enlaces conservan el tag (verificado 15/12 con Edge real). Samuel48 lanzado 14:00 → #2301.
- [x] Lección: antes de crear tarea-samuelNN.txt comprobar que el número está libre (sobrescribí 44, 45 y 47). → aplicado (samuel50 comprobado libre).
- [x] Carga 15/12 lote 3 (run 49441665706) y PR de datos #2285 caen en content-indexes (paginas): 10 referencias a fotos de autores (autor-ai-yazawa, khalil-gibran, ludwig-wittgenstein, miguel-hernandez, william-blake .webp) que no existen en assets/reading-covers. Encargado a tarea-samuel42.txt (lanzado 06:55). Verificar que la próxima carga publica sin ese fallo y que #2285 se cierra o se sustituye. → ARREGLO FUSIONADO #2286 (15/12 06:44); verificar en la carga 15→16/12. #2285 sigue OPEN/MERGEABLE, sin tocar. VERIFICADO 16/12: 0 fallos por fotos de autor: aviso «5 sin fichero ni alta en el almacén» (miguel-hernandez, ludwig-wittgenstein, william-blake, khalil-gibran, ai-yazawa) y sus fichas salen sin foto (#2286). RE-VERIFICADO 17/12 (#2407): content-indexes (paginas) y (catalogo) en success; solo el aviso «5 sin fichero ni alta en el almacén» (las mismas 5 fichas salen sin foto), 0 referencias huérfanas.
- [ ] samuel49 (15:50, claude 20080): sellos con 1-2 libros sin texto propio → noindex,follow y fuera del sitemap; medir antes. Informe .ci/samuel49-sellos-finos-2026-12-15.md. → PR #2306 (auto-merge): 21 fichas a noindex (11 con 1 libro, 10 con 2). FALTA: CI de publisher_pages/texts y comprobar sitemap.
- [ ] (tras 18/12, revisar-carga) Orden de claves en data/reading-catalogue/libro-categorias.json: 12.097/53.740 relaciones sin ordenar porque unos escritores llaman a store.save(sort_keys=True) (intake, catalogo_amazon, editoriales_desde_libros, backfill) y otros no (reading_quarantine, classification-verdicts, normalize-authors, amazon-audit, import-sheet). Cada PR de datos reordena miles de líneas. Arreglo de origen: forma canónica única en reading_catalogue_store.split/save (siempre ordenado) y quitar el parámetro; un PR de datos de una sola vez.

- [x] (backlog, fallo menor) 2 sellos con nombre >60 caracteres rechazados: «Editorial Universidad de Sevilla-Secretariado de Publicaciones» y «Sociedad Científica Sanitaria Europea…». Método si se repite: aceptar nombres de hasta 120 con slug truncado (colisión ya comprobada), no alias a mano.
- [ ] samuel50 (15:56, claude 32740): QA en vivo de davidportodiaz.com/recomendaciones (escritorio+móvil, consola, 4xx, desbordes, enlaces, filtros); arreglos de método en una PR; informe .ci/samuel50-qa-vivo-2026-12-15.md.
- [x] samuel51 (16:04, claude 35744): /recomendaciones/pagefind/pagefind.js da 404 en producción (QA en vivo #2307): ¿referencia muerta, despliegue roto o no se usa? Informe .ci/samuel51-pagefind-2026-12-15.md. → FALSO POSITIVO: pagefind se publica en /pagefind/ (200) y nada referencia /recomendaciones/pagefind/. PR #2308 solo informe.
- [ ] samuel52 (16:04, claude 36172): medir Actions 7 días (minutos por workflow, push→gate, cola vs ejecución, workflows sin paths, fallos de infraestructura), 5 propuestas priorizadas. Solo lectura. Informe .ci/samuel52-medir-actions-2026-12-15.md.
- [ ] (tras 18/12, cambio-arquitectura) GPT 15/12 sobre Actions: P0 quitar el environment espera-generados (needs + upload/download-artifact del HTML en tar, medir coste frente a regenerar); un orquestador obligatorio sin paths en el disparador y dorny/paths-filter dentro (lo desconocido = validación amplia); pocos shards por PR por el tope de 20 jobs; QA exhaustiva a post-deploy/cron. Contrastar con las cifras de samuel52 y aplicar de uno en uno. Respuesta en C:/tmp/gpt-actions-resp.txt (copiar a .ci si se usa).
- [x] samuel53 (tras fusionar #2302): QA en vivo con clics reales de los filtros de escritorio (casillas de género, precio, fecha, Ordenar); samuel50 solo pudo por URL. AÑADIR la tarea de codex sin cuota (tarea-codex-catalogo-movil.txt: móvil 390x844 táctil, recargas, bloqueos, valores sin libros desactivados) para que no quede huérfana. → HECHO jefe19 16/12: qa/recorrido-clics-escritorio.mjs (informe .ci/jefe19-clics-escritorio-2026-12-16.md).
- [ ] jefe19 16/12: tarea codex catalogo movil (~/ia/tarea-codex-catalogo-movil.txt) NO ejecutada tal cual; jefe12 (#2370) cubre movil tactil. Huecos sin cubrir: contar recargas de pagina al Aplicar en 390x844, y valores sin libros desactivados en precio/paginas/fechas (hoy solo facetas). Pendiente: sesion nueva que amplie recorrido-bugs-movil, tras fusionar #2370.
- [ ] jefe19 16/12: enganchar qa/recorrido-clics-escritorio.mjs al flujo de jefe16 (bugs-web-nocturno.yml, #2365): `node qa/recorrido-clics-escritorio.mjs publicada escritorio.json` + `--fuente escritorio=...` y adaptador `escritorio: _hallazgos_lector` en LECTORES de scripts/bugs_web.py. No lo toco: #2365 sin fusionar y workflows son de jefe15/jefe16.
- [x] samuel54 (16:07, claude 12296): auditoría SEO en vivo (400 URLs del sitemap: HTTP, noindex en sitemap, canonical, title/description, JSON-LD, h1, huérfanas). Informe .ci/samuel54-seo-vivo-2026-12-15.md.- [ ] samuel55 (16:08, claude 8280): QA en vivo de 300 fichas (tag de afiliado, portadas, precio/fecha, sinopsis, enlaces internos y relacionados). Informe .ci/samuel55-fichas-vivo-2026-12-15.md. → PR #2309 (solo informe+script). 504 URLs: 200 sin redirecciones, 0 noindex, canonical propio, JSON-LD bien, 0 huérfanas. Anotado sin arreglo: title >60 en 46 % de libros (plantilla «Título · Autor», Google lo recorta, no se toca); 30 libros sin offers (solo con oferta vigente, es dato). Repetir tras desplegar #2299/#2306.

- [x] samuel56 (16:19, claude 13160): rendimiento en vivo (Lighthouse móvil, 12 páginas tipo, LCP/CLS/TBT, imagen LCP perezosa, JS de sobra, caché). Informe .ci/samuel56-rendimiento-vivo-2026-12-15.md. → PR #2312 (informe). page-order.generated.js 1,2 MB en 8/12 páginas → samuel58; LCP portadas sin preconnect → samuel59; buscador indice-catalogo.json 1,6 MB (TBT 4,2 s) pendiente; Cache-Control max-age=0 en assets con ?v= → Cloudflare, solo anotado (es de David).
- [x] samuel57 (16:23, claude 22780): sinopsis cortadas a mitad de palabra → medir en todos los datos y reparar en origen (reparador en la entrada que comparte detector con el contrato). Informe .ci/samuel57-sinopsis-cortadas-2026-12-15.md. → (parada por disco lleno, relanzada 16:32) PR #2311: corte viene de la fuente; reading_sinopsis_corte.py + regla sinopsis_cortada en reparar_en_origen + contrato; 446 fichas (435 recortadas, 11 descartadas). Pendiente: falsos negativos.
- [x] DISCO C: lleno 15/12 16:25 (paró samuel57). Liberado 10 GB retirando 22 worktrees de PR fusionadas. Quedan ~60 worktrees sin PR (ci0xx, s19-*, autorepair-*) y cachés (.cache/codex-runtimes 3,6 GB, puppeteer 2,7 GB, npm-cache 4,2 GB, C:/tmp 4,6 GB): limpiar con criterio y añadir aviso de disco al pulso. → PR disco-c/arreglo (16/12): limpia worktrees sin PR ya empujados, cachés viejas y aviso <10 GB en el pulso; ver .ci/disco-c-2026-12-16.md.
- [ ] samuel58 (16:45, claude 36128): trocear page-order.generated.js (vecinos por página), bump tras #2302. Informe .ci/samuel58-page-order-2026-12-15.md.
- [ ] samuel59 (16:45, claude 6268): LCP portadas con traza real; preconnect/preload hacia el host de portadas si mejora. Informe .ci/samuel59-lcp-portadas-2026-12-15.md.
- [ ] Buscador (jefe19 16/12, informe .ci/jefe19-buscador-indice-2026-12-16.md): LCP en frío ya OK (3,6 s; el índice no se pide en frío). Queda la PRIMERA BÚSQUEDA: ~8-12 s de hilo bloqueado (CPU x4) por crear 26.125 tarjetas en el DOM + normalizar. Causa: el diseño (una tarjeta DOM por libro). Arreglo real = no crear DOM de las ocultas (refactor de reading-catalogue.js); cambiar setAttribute por HTML NO ayuda (medido).
- [x] samuel52 → PR #2313 (informe + .ci/medir-actions.py): 75.040 min/7 días; 15 % cancelados (6.689 min en PR); push→gate verde mediana 35 min (p90 76); paths solo 1 %; 147 runs failure sin jobs; browser QA 58 % y deep audit 33 % de fallos.
- [x] samuel60 (16:58, claude 19240): causa de los 147 fallos sin jobs y de browser QA/deep audit; arreglo solo en scripts/tests. Informe .ci/samuel60-fallos-ci-2026-12-15.md. → PR #2315 (informe): de los 147 «sin jobs» solo 40 lo son (caché de #2313 vacía); los 40 = PR automation/radar-clock-*, ninguno desde 11/12. Vigentes: PD «release marker 404» (31, orden deploy/auditoría → workflow tras 18/12) y RB .dp-guia-boton en /recomendaciones/autores/ desde #2262 (rojo real → samuel62).
- [ ] TRAS 18/12, uno a uno con cifra (GPT High, .ci/gpt-actions-2-2026-12-15.txt): 1) cancelaciones redundantes (concurrency por PR, push+pull_request duplicados; meta <4.500 min cancelados); 2) paralelizar contratos Python y generación (gate mediana <=25, p90 <=60); 3) equilibrar los 3 shards de contratos (<=9 min mediana); 4) generar una vez y compartir artefacto entre gate/Reflow/content-indexes/Pa11y (64,5 % del consumo; -20 %); 5) selección por impacto dentro de los QA pesados. Merge queue NO justificada aún; paths rebajado.
- [ ] content-indexes (catalogo) agota 40 min en «static reading catalogue up to date» (#2305, 15/12): medir duración en main; candidato a trocear tras 18/12.
- [x] #2306 rojo real (15/12 17:2x): sellos finos noindex fuera de sitemap.xml pero registro con sitemap=true → 21 rutas. Arreglado en la PR (sitemap False junto a searchIndex False).

- [ ] samuel61 (17:30, claude 10832): content-indexes (catalogo) 40 min; perfilar y acelerar en scripts/ con mismo veredicto.
- [x] samuel62 (17:40, claude 24228): rojo real RB .dp-guia-boton en /recomendaciones/autores/ desde #2262. → PR #2317 (auto-merge): el rojo era /recomendaciones/editoriales/ (zona «sellos» de guia-web.js con selectores desfasados desde #2262), no autores; selectores nuevos, guia-web v9, test.
- [ ] Corregir #2313/medir-actions.py: la caché de jobs dejó 107 runs vacíos (los «sin jobs» son 40, no 147). → samuel64 (claude 18252) sobre la misma PR #2313. → #2313 CERRADA sin fusionar, revisar
- [ ] Tras 18/12: postdeploy-deep-audit espere a /_release/<sha>.json 200 (hoy 8 reintentos ~42 s); medir antes cuántos 404 pasan a 200 en 3-5 min.
- [x] samuel59 → PR #2316 (auto-merge): preconnect al host de portadas en la plantilla; LCP ficha ~2,7 s → ~1,2 s en laboratorio; test tests/test-portadas-preconnect.py. Pendiente: medir en vivo tras desplegar.
- [x] samuel63 (claude 21004): falsos negativos del detector de sinopsis cortadas, commits sobre #2311. → commit 4ff4c0d en #2311: clase «palabra final truncada» (vocabulario del catálogo), 6 fichas; resto de patrones (306 minúscula, «…», mayúsculas, longitudes tope) legítimos o ≤3 casos, conservados.
- [x] samuel58 → PR #2314 abierta (page-order en 512 trozos); al cerrar samuel58 lanzar el buscador (indice-catalogo.json 1,6 MB). → buscador lanzado como samuel65 (claude 34784).
- [x] #2302 DIRTY (15/12 17:05): conflicto de ?v= con main (CSS 105 en las dos ramas) → fusionado main, CSS a v=106, JS 94; pre-push ok.
- [x] samuel66 (claude 28968): causa real de PD /prensa (25), RB con aviso de caché (13) y ~19 sueltos; arreglo en scripts/tests. → PR #2318 (solo informe): /prensa cerrado por #2142 (huella de assets); RB: 85 runs clasificados, aviso de caché benigno, único vigente = guía (#2317, que es editoriales y no autores como copia el informe). Sin diagnosticar: «hash de página ≠ página mostrada».
- [x] samuel67 (claude 6928): clase del fallo de #2317 — selectores muertos en TODAS las zonas de guia-web.js, test sin red contra los generadores y FALLO con página y ancho en qa/guia-web-browser.mjs. → MUERTO a las 17:20 por límite de 5 h de samuel; se relanza solo a las 20:42 (C:/tmp/relanzar_2042.ps1). → jefe19 16/12: test sin red tests/test_guia_selectores_vivos.py, QA con página/ancho/selector, zonas emociones y nav.home-paths muertas eliminadas. Informe .ci/jefe19-guia-selectores-muertos-2026-12-16.md.
- [x] NO REPRODUCIBLE: samuel68 (tarea-samuel68.txt): diagnosticar «hash de página ≠ página mostrada» (fuzz del catálogo, 3 runs). [jefe19 16/12: NO reproducido en 60 secuencias × 20 pasos con 6 semillas ni con carrera forzada; sin diagnosticar, ver .ci/hash-pagina-fuzz-2026-12-16.md]
- [ ] 15/12 17:20 samuel al límite de 5 h (renueva 20:40): s61/s64/s65 se pararán en su próximo turno → revisar a las 20:45 y relanzarlos con «continúa» sobre su worktree. davidpd89 al 56 % semanal (tope 60 %), portodiaz y codex sin cuota.
- [x] 15/12 17:45 #2314 rojo = COPY TILDES sobre un rótulo Anterior/Siguiente cortado a 160 car. («…La Unica Linea…» perdía la palabra en mayúscula siguiente). Arreglado en origen en check-copy-tildes (commit 99f925f2778) + test; pendiente que pase su CI.
- [x] #2285 (datos 15/12) rojo = 10 fotos de autor enlazadas sin fichero (run 49441665706). Causa ya arreglada en main por #2286 (soltar_fotos_sin_fichero). No parchear a mano: la carga 15→16/12 genera la nueva PR; entonces cerrar #2285 como sustituida. VERIFICADO 16/12: #2285 CLOSED desde 16/12 00:12Z; sustituida por #2330→#2345.
- [ ] 15/12 20:00 ARQUITECTURA CI (prioridad 1, pedido de David): solución total y duradera, no parches. Causa estructural: lo obligatorio por PR son ~22 jobs (gate 12 + content-indexes 3 + Pa11y 4 + Reflow 2 + Lighthouse + visual) con 20 runners de cuenta -> techo ~4 pushes de PR/h. Método skill cambio-arquitectura: GPT High (r-ci-arq-1) + crítica, ADR 0008, fases con cuarentena/paridad, contratos sobre YAML, métrica diaria con aviso. Sin tocar workflows hasta el ADR.
- [x] 15/12 19:45 #2314 segundo rojo: v1-shell.js sin subir ?v= -> 48 (4e1fad29113). Run zombi 43671627810 ya estaba terminado.
- [x] 16/12 DECISIÓN TOMADA: el mínimo de autores para ficha se queda en 2 (no bajar a 1 libro). Bajarlo supondría unas 19.000 fichas finas de un solo libro, con peor SEO y más peso del sitio; los autores de 1 libro siguen en texto.
- [ ] 16/12 b6: sellos con ficha existente se enlazan aunque su modelo sea «por verificar»/«coedición»/«mixto» (include_existing en la carga). Los 102 libros ya publicados se relinkean con la carga/Actions, no a mano. Informe .ci/b6-enlazar-sellos-existentes-2026-12-16.md
- [ ] 16/12 jefe11 (fichas autores/sellos): cola de sellos sin consumidor → fase nocturna `sellos_refresh` (30 sellos/noche, memoria de intentos). Pendiente: comprobar la primera carga real (sellos-report.json); decisión de David: mínimo de autores a 1 libro (~19.000 fichas); 102 libros con sello en directorio excluido (Amarante, Épeiron, Letra R, Vanadis). Informe .ci/jefe11-fichas-autores-editoriales-2026-12-16.md
- [ ] 16/12 b6: sellos con ficha existente se enlazan aunque su modelo sea «por verificar»/«coedición»/«mixto» (include_existing en la carga). Los 102 libros ya publicados se relinkean con la carga/Actions, no a mano. Informe .ci/b6-enlazar-sellos-existentes-2026-12-16.md MEDIDO 17/12 (#2376 y #2378 fusionadas el 16/12): siguen sin enlace 102 libros en main (104 en #2407: +Fragua, +Univ. del País Vasco). relink_published no falla: solo corre dentro de catalogo_amazon.aplicar y la carga 16→17 reanudó datos sin consulta, así que no corrió (sin contador sellos_reenlazados). Se espera 0 tras la primera carga que consulte Amazon; si #2407 sigue abierta, la reanudación vuelve a saltarse el relink.

## ACTIONS: registro problema → solución permanente

- [ ] 17/12, revisión jefe GPT puntos 1 y 4C (#2410: seis contratos de main cancelados): rojo sobre base vieja apartado, rulesets desactivados/otras ramas incluidos y cancelación del run activo. Arreglo local: revalidar rojo atrasado, leer reglas activas de main y conservar run activo; regresiones reproducen los tres fallos y puerta de seis suites pasa (78 tests, 33 subtests). Tarea `fix/controlador-rojo-viejo-2026-12-17`; [informe](controlador-rojo-viejo-2026-12-17.md). Sin push: run de main [50005813074](https://github.com/davidpd89/web-escritor/actions/runs/50005813074) queued. Pendiente fusión y verificación real; no marcar resuelto todavía.

## Jefe 16/12
- [ ] Fusionar RRSS #251 (enlace de Pinterest, con la sesión del Edge 9227).
- [ ] `cola.ps1` arreglada: log compartido, `tail` de huérfanos y RAM con 0 procesos vivos.
- [ ] RAM: VS Code ocupa 2,8 GB; David cierra las ventanas que no usa.
- [ ] 21 PR abiertas que se vacían con el controlador de fusión en modo real (ADR 0008 F1, #2350).
- [ ] jefe05 en espera de #2340 y #2328.
- [ ] Tras el controlador real: borrar los worktrees fusionados uno a uno, sin `--force`.
- [ ] ADR 0009 (jefe15, `.ci/jefe15-ci-puerta-rapida-2026-12-16.md`): tras fusionar su PR, `python scripts/ruleset_aplicar.py --aplicar > .ci/ruleset-aplicado-<fecha>.json` (quita lighthouse, pa11y-baseline y reflow-sitewide de los obligatorios); después vaciar `transicion` de `config/checks-requeridos.json` y quitar `pull_request` de esos tres workflows (lo exige `tests/test_ci_arquitectura.py`).
- [ ] Strict en el ruleset solo cuando el controlador esté en modo real y los auto-merge nativos estén vacíos.

## Formatos y precios (David 16/12, ejemplo «Días en blanco») — jefe10, rama jefe10/formatos-precios
- [x] Audiolibro a precio de socio (10,84 € en vez de 15,48 €): 438 audiolibros publicados de 857 (70 % del público). Entrada (select_offers) + reparador (precio_incumple, mismo detector que el contrato) + datos reparados en la PR (438 libros). Test: tests/test_audiolibro_precio_publico_y_formatos.py. Lección en config/lecciones.json.
- [x] Otra edición en papel no buscada: discovery_reason dejaba fuera a los libros con Kindle y audiolibro (681 con un solo papel). Ahora «completo» = los cuatro formatos; entran en el relleno 'metodo' (~1.200/día, los más recientes primero).
- [ ] Tras la fusión: comprobar en las cargas siguientes cuántos de los 681 ganan su segunda tapa (`python scripts/formatos_perdidos.py` y recuento de libros con tapa blanda y dura con precio; hoy 157 con las dos y precio, 150 con las dos en datos pero una sin precio y por eso oculta). Sin credenciales de Creators aquí no se ha podido medir cuántos tienen realmente la otra edición en Amazon. MEDIDO 17/12 (main e2d8715 y datos de #2407): 0 de los 681 han ganado su segunda tapa (siguen 681 con un solo papel, 307 con las dos tapas en datos, como antes). Causa: la carga 16→17 reanudó #2345 «sin nueva consulta» (0 libros nuevos), así que no hubo relleno de formatos; la última fecha formatos_amazon_buscados en el catálogo es 2026-12-13 y 0 de los 681 se han buscado desde DISCOVERY_METHOD_DAY (15/12). Medir tras la primera carga que consulte Amazon (17→18/12 si #2407 se fusiona; si sigue abierta se reanuda otra vez sin consulta). Nota: formatos_perdidos.py en Windows necesita PYTHONUTF8=1 (falla con «≈»).
- [ ] DAVID: abrir «Días en blanco» (isbn-9788401043116) tras la regeneración de páginas: audiolibro debe salir a 15,48 €; la tapa dura saldrá cuando el relleno llegue a ese libro (publicado 16/12/2026, es de los recientes).
- [x] Afiliación: 111.851 enlaces de la caja de formatos de 26.125 fichas, todos con tag davidporto-21 (papel, Kindle, audio y pruebas Kindle Unlimited/Audible). Ver informe.

## ACTIONS: registro problema → solución permanente
- [ ] 17/12 Humo «catalogue-pagination-shareable-url» rojo en #2390 (run 49996631208, job 154121075414: «segunda página con identificadores o portadas ausentes») y verde en otra PR el mismo día (run 49996641660). Causa medida: las tarjetas de las páginas 2+ se hidratan por fetch (`materialize` en assets/reading-catalogue.js) y el test hacía la captura justo tras el cambio de hash; #2390 solo toca el build de relacionados, no el JS ni el HTML. Arreglo permanente: la captura espera a que las tarjetas visibles tengan portada (PR jefe18/humo-paginacion-espera). [x] cuando esté en main y el humo no repita. Tarea jefe 17/12.
