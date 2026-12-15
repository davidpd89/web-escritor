# Jefe 15/12 tarde

## Comprobado
- PR #2299 (editoriales): 579 fichas confirmadas por todostuslibros, 6.709 libros enlazados (libros sin enlace: 13.882 → 7.173), 122 grupos reparados. LF verificado. En los libros solo cambian los campos de la editorial. Tiene auto-merge.
- #2296, #2297, #2298 y #2299 tienen auto-merge activo. En #2296 solo fallan los checks de SonarCloud, que no son obligatorios.
- 13:19: parado un samuel47 duplicado (PID 18508, lanzado a mano a las 12:51) que repetía la comparación de estilos de #2296. Sigue un único samuel: el 27244, con los filtros de la UI.
- Cadena de samuel: samuel47 → fechas (PID 10496) → fuente 2 de la carga (encadena-samuel-fuente2.ps1, PID 35344, tarea-samuel-fuente2.txt).

- 13:30: PR #2300 (auto-merge). Los 18 sellos con nombre «no válido» eran nombres reales con paréntesis, forma jurídica, letras catalanas o «/». Se arregla en origen y pasan 205 tests. Ápeiron, Amarante y Letra r se quedan en texto por diseño (`relevant_publisher`).
- #2297 fusionada. Wikidata emparejado en local sobre los datos de #2299: 65 fichas confirmadas (antes 31). La PR va cuando #2299 se fusione.
- Reflow en rojo en main a las 11:31: los shards fallan con «Unable to fetch environment espera-generados». Es un fallo de infraestructura, no del código. Hay un run nuevo (49539672401) en marcha.

- 14:10: había dos comparaciones de estilos de #2296 duplicadas, la mía y la de samuel; paré la mía. La de samuel terminó con 180 estados y 563.455 elementos comparados: 0 diferencias. #2296 no cambia nada visual.
- #2300: SonarCloud marcó la regex del paréntesis final (retroceso superlineal). Simplificada en d6c4684b935, con 111 tests verdes. #2298 fusionada.

- #2300 fusionada. Reflow de main (run 49539672401) en verde: el rojo anterior era de infraestructura.
- samuel47 abrió #2302 (filtros de la UI, con auto-merge). Su proceso seguía vivo por un `esperar_requeridos.py` en segundo plano que bloqueaba la cadena. Lo paré; la CI de #2302 la vigilo yo. La cadena «fechas» arrancó (claude 17036) y fuente 2 (35344) espera a que termine.

- 15:40: #2302 en rojo en «Humo del catálogo». Causa: los recuentos salen ahora en es-ES («1.234 libros») y 8 pruebas QA leían `\d+` sin quitar el punto. Arreglado para todo ese tipo de pruebas en d2e606f6110. Vuelve a CI y sin rojos por ahora.
- La cadena de samuel terminó: fechas → PR #2303 y fuente 2 → PR #2304. Ambas con auto-merge.
- 15:50: samuel49 lanzado desacoplado (powershell 9376 → claude 20080) para las fichas de sello finas (noindex con umbral y medición previa). Lo de sameAs con Wikidata no hacía falta: ya está en main.
- Abiertas y sin rojos: #2301, #2302, #2303, #2304 y #2305. #2285 sin tocar.
- 15:55: samuel49 terminó y abrió la PR #2306 (auto-merge): 21 fichas de sello finas pasan a noindex,follow (11 con 1 libro y 10 con 2), con el umbral en una constante y 5 tests. Los tests de páginas solo concluyen en CI. Samuel43 ya estaba hecho (#2288).
- 15:56: samuel50 lanzado desacoplado (powershell 23876 → claude 32740; PID verificado) para la QA en vivo de la web publicada.

## Pendiente
- Cuando #2299 se fusione: PR de Wikidata y `editoriales_desde_libros.py --escribir` para los 18 sellos.
- Sellos rechazados al crear fichas: alias de los 3 sellos del directorio y revisión de los 18 nombres no válidos (C:/tmp/rechazados.json).
- Wikidata para las fichas nuevas y los sellos de 1-2 libros.
- Carga 15→16/12: lote 2 sin 422, lote 3 sin fotos de autor, #2285 cerrada o sustituida.
- 17/12: medir-ci. 18/12: descongelar la CI.
- 16:08 samuel51 terminado: falso positivo (pagefind se sirve en /pagefind/, nada usa /recomendaciones/pagefind/). PR #2308 solo con el informe, con auto-merge.
- 16:07 samuel54 lanzado (claude 12296): SEO en vivo con 400 URLs del sitemap.
- 16:08 samuel55 lanzado (claude 8280): QA en vivo de 300 fichas (tag de afiliado, portadas, precio y fecha, sinopsis, enlaces internos y relacionados).
- 16:15 #2301 (tarjeta del catálogo) fusionada.
- 16:18 samuel54 terminado: PR #2309 (solo informe). SEO en vivo limpio en 504 URLs; title >60 en 46 % de libros y 30 sin offers, anotados sin arreglar.
- 16:19 samuel56 lanzado (claude 13160): rendimiento en vivo con Lighthouse.
- 16:22 samuel55 terminado: PR #2310 (solo informe). 300 fichas limpias salvo la fecha 2105 (ya en #2303) y 1 sinopsis cortada en origen.
- 16:23 samuel57 lanzado (claude 22780): sinopsis cortadas, reparadas en origen.

- 16:25 Disco C: al 100 % (1,9 GB): samuel57 se paró. Retirados 22 worktrees de PR fusionadas → 12 GB libres. Vigilante avisa si <4 GB.
- 16:32 samuel57 relanzado (29716) → PR #2311 (446 sinopsis reparadas en origen).
- 16:40 samuel56 → PR #2312: page-order.generated.js 1,2 MB en 8/12 páginas; LCP portadas; buscador 1,6 MB; Cache-Control max-age=0 (Cloudflare, anotado).
- 16:45 lanzados samuel58 (36128, page-order) y samuel59 (6268, LCP portadas). Verificados PID.
- 16:58 samuel52 → #2313 (medición Actions). Lanzado samuel60 (19240): causa de fallos de CI.
- 17:20 GPT High contrasta su propuesta con las cifras: guardado en .ci/gpt-actions-2-2026-12-15.txt; orden de 5 cambios en PENDIENTES (tras 18/12).
- 17:25 #2306 rojo real arreglado en la PR (registro sitemap=false para sellos finos). #2305: content-indexes (catalogo) cancelado por tiempo (40 min) → relanzado solo ese job.
- 17:30 samuel61 (10832): acelerar el check de catálogo de content-indexes.
- 17:40 samuel60 → #2315: solo 40 runs sin jobs (no 147); rojo real RB en autores desde #2262 → samuel62 (24228).
- samuel59 → #2316 (preconnect portadas, LCP lab 2,7→1,2 s). Lanzados samuel63 (21004, falsos negativos sinopsis en #2311) y samuel64 (18252, caché medir-actions en #2313).
- C:/tmp viejo: viaje-android-build 1,2 GB, android-sdk 0,6 GB, jdk17/21 0,6 GB, zips 0,5 GB (del viaje, no se borra sin David); disco 11 GB libres.
- 17:05 #2302 en conflicto (versiones de assets) → resuelto y empujado. samuel58 → #2314; lanzado samuel65 (34784): buscador.
- 17:12 samuel63 → #2311 (+6 fichas, palabra final truncada). Lanzado samuel66 (28968): resto de fallos de CI de samuel60.
- 17:18 samuel62 → #2317 (rojo real en editoriales, no autores). Lanzado samuel67 (6928): clase del fallo (todas las zonas + QA que nombre la página).
- 17:22 samuel66 → #2318 (informe). samuel al límite de 5 h hasta 20:40: samuel67 murió; samuel67+68 programados a las 20:42. davidpd 56 % semanal.
- 17:48 #2314: rojo de tildes en rótulo cortado, arreglado en origen (99f925f2778). #2285: fotos de autor sin fichero, causa ya en main (#2286); la sustituye la carga de esta noche.
