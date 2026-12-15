# Pendientes (lista viva) — actualizada 15/12 08:10

## 15/12 mañana (jefe) — ver .ci/jefe-2026-12-15-manana.md
- [x] #2286 fusionada 06:44 UTC. Samuel42 acabado; worktree borrado.
- [x] Cuarentena lote 1 «título repetido» (9788470749919, 9788413197845): la carga corrió antes de #2269; con main dan 0 repetidos. Se liberan en la próxima carga, sin regla nueva. 9781329655430 (título «A») se queda en cuarentena a propósito.
- [ ] Samuel43 (07:51): filtros numéricos sin libros + coste del primer filtro móvil, cifra antes/después.
- [ ] Carga 15→16/12: sin 422 de despacho (lote 2) ni fotos de autor (lote 3); liberadas las dos fichas; #2285 cerrada o sustituida.

## David 15/12 mañana (con capturas) — NO OLVIDAR
Tarjeta del libro:
- [x] (PR fix/tarjeta-precio-formatos) Caja de precio rota: «Tapa dura / blanda — / 21,03 €». Dura y blanda juntas; sin «—» cuando falta un precio.
- [x] (PR fix/tarjeta-precio-formatos) Caja de precio en tono marrón/crema: pasar a azul de la web (al menos el borde).
- [x] (PR fix/tarjeta-precio-formatos) Kindle sale sin caja y Audible no sale: deben salir siempre; sin libro → enlace de prueba gratis (Kindle Unlimited / Audible) de afiliado.
- [x] (PR fix/tarjeta-precio-formatos) «· 320 páginas» desalineado (tarjeta de «Debate»).
- [x] (PR fix/tarjeta-precio-formatos) Cinta «PRÓXIMAMENTE» sobre la portada ilegible/cortada.
Filtros:
- [ ] Chips de género con colores mezclados y sin gusto: botones más elegantes y cómodos, color único de la web.
- [ ] «Todos los géneros» no se entiende como desplegable: usar un desplegable que se lea como filtro; si quedan chips, solo los más usados (Romance, Fantasía, Thriller…, no Manuales), máximo 2 líneas.
- [ ] Modal «Ordenar»: el botón CERRAR queda mal bajo/sobre el select; tras ordenar, llevar al inicio de los resultados.
Procesos:
- [ ] Testeo de la web en vivo (1.ª ronda GPT hecha: .ci/gpt-prueba-vivo-2026-12-15.md; falta Playwright de interacciones) (GPT Instant + Playwright), con lista de fallos y arreglo.
- [ ] Carga: falta la fuente 2 «completar bibliografía de autores ya en el catálogo» (solo existe presente/futuro por fechas + semillas TTL).
- [ ] Editoriales: crear página para las que no la tienen, enlazarlas desde fichas/tarjetas y añadir su información (Wikidata/web).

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
- [ ] Medir otra vez la CI: python .ci/medir-ci.py. Hipotesis:  0e fallos de Required merge gate bajo de 55 % (12/22) a <25 % con el hook pre-push (.git/hooks/pre-push, automatico en todos los worktrees). Si no baja, revisar con esos datos.
- [ ] 18/12 CI descongelada: por que el gate tarda 42 min; docs-only sin Reflow/Pa11y/Lighthouse; merge queue para choques tipo #2250/#2255. Un cambio cada vez, con cifra previa.
- [ ] Codex sin cuota (usage_limit_exceeded 14/12): mirar ~/.codex/sessions por rate_limits cada cierto tiempo; la tarea tarea-codex-catalogo-movil.txt sigue sin ejecutar.
- [ ] Informe .ci/cuello-botella-ci-2026-12-14.md y .ci/medir-ci.py sin commitear: subirlos dentro de la proxima PR de codigo.

- [ ] #2277 (filtros móvil): `reflow shard 2/3` falla (15/12 00:55) por text-resilience: /recomendaciones/pagina/65 clips=4 en 320/390/768 con resize-text-200 y text-spacing. #2280 (CLEAN) pasa → causa probable en #2277 (tarjeta/panel). Comprobar al acabar el run; si es suyo, arreglar el recorte (min-width:0/overflow-wrap en la pieza que recorta) y no relanzar a ciegas.

- [ ] Carga 15/12: lote 2 (run 49428211342) falló al despachar broken-links.yml sobre una rama de datos ya borrada (HTTP 422 No ref found). Encargado en tarea-samuel41.txt (lanzar cuando acabe samuel40). Comprobar que el reintento dejó los datos y que el lote 3/4 pasan.

- [ ] Carga 14-15/12 lote 1 (run 49401953712, PR #2281 fusionada): 994 ediciones verificadas; 3 en cuarentena: isbn-9788470749919 y isbn-9788413197845 (contrato título único: título repetido) e isbn-9781329655430 (título vacío/ilegible); 15 liberadas. El artefacto reading-intake-review NO trae nodos_sin_mapear (solo pr-body, publisher-report y carga-descargar). Comprobar si el reparador `titulo_unico` (#2269) las libera la próxima carga; si siguen en cuarentena, regla en origen. publisher-report: «CI timed out; PR left open: recommendations-browser-qa.yml» (la PR se fusionó luego a mano/auto).

- [ ] Carga 15/12 lote 3 (run 49441665706) y PR de datos #2285 caen en content-indexes (paginas): 10 referencias a fotos de autores (autor-ai-yazawa, khalil-gibran, ludwig-wittgenstein, miguel-hernandez, william-blake .webp) que no existen en assets/reading-covers. Encargado a tarea-samuel42.txt (lanzado 06:55). Verificar que la próxima carga publica sin ese fallo y que #2285 se cierra o se sustituye.
