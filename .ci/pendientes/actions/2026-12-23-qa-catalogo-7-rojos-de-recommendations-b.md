---
estado: "nota"
prioridad: "normal"
tarea: "QA catálogo: 7 rojos de recommendations-browser-qa que no son de la regla del filtro (23/12)"
pr: "#2781, #2872"
---
QA catálogo: 7 pasos de recommendations-browser-qa siguen rojos en main tras #2781 y no son de la regla del filtro (línea base: run 51345059831, 23/12).
  - Medido: guia-web (faltan pasos «Cambia de vista», «Este género», inicio); reading-catalogue-browser (html{font-size:200%} a 320 px); reading-intake-browser («Author page lists its books» / sello 0 !== 52, tras #2745); reading-commerce-browser («Anna Karénina · Newton Compton Editores» no es prefijo de «Anna Karénina (VINTAGE)»); catalogue-mobile-discovery (false !== true); reading-type-selector-browser (espera «Novela» primera en el grupo viejo, ahora oculto y alfabético: la fila visible es «Tipo de libro» = grande, #2728); catalogue-user-profiles (usa las casillas grupo/genero, ahora data-facet-offstage hidden; scrollIntoView agota 30 s).
  - Arreglo permanente: cada uno decidir con los datos si es fallo de la web (ficha de autor/sello y título son candidatos) o QA viejo del rediseño D6 (#2728); los QA, con qa/lib/reglas-catalogo.mjs y las facetas reales de la página, nunca listas fijas.
  - Método: un PR que cambie la UI del catálogo despacha recommendations-browser-qa.yml sobre su rama antes de fusionar (desde #2754 no corre en PR).
  - 23/12 noche (rama fix/qa-catalogo-rojo-2-2026-12-23): los 8 rojos del run 51402850799 eran QA viejos del rediseño (facetas grupo/genero fuera de escena, cascada #2701, tarjetas #2779, H1 único, comparador de ediciones, guía #2719) y no fallos de la web, salvo dos que arregla la PR: las opciones de las rutas a (0) aparecían y desaparecían al cargar (reading-catalogue.js) y la guía decía que «Solo mostrar» se suma (guia-web.js). Verde pendiente del run de la rama.
  - 24/12: sigue abierta; Recommendations browser QA rojo en main (51469231375, 24/12 00:03): catalogue-filter-matrix («3 etiquetas para 2 filtros»), catalogue-ratings-trust («sin JS: una nota a la vista»), catalogue-user-profiles rc=124 a 1200 s. El humo de paginación y b7b ya pasan en ese run.
  - 24/12: los rojos de 51469231375 ya los arreglaban #2845/#2861 y el de 51505846741 #2868; queda la carrera del clic en user-profiles --only=tipo (51497758538, anuncia 1483 salen 24.163), arreglada en #2872 con qa/lib/catalogo-listo.mjs. QA de la rama: run 51520209002. Borrar la fila con un run verde en main.
  - 24/12 (run 51530701606): novedades caía porque el href del conmutador lleva ya la ruta delante (Pa11y G1) y el QA hacía slice(1); generos no se colgaba, 10 recorridos de ~2 min no cabían en 1200 s: recorrido acotado por perfil (3+2 géneros, todas las clases). Rama fix/qa-catalogo-dos-rojos-2026-12-24.
