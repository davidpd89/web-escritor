# samuel80 — ronda exploratoria: estado e interacción (2026-12-16)

Zona: filtros/orden/paginación en la URL, Atrás/Adelante, recarga, enlaces compartidos, almacenamiento, Escape en
hojas y menús, service worker / offline, 60 fichas cruzadas con `recomendaciones/indice-catalogo.json`.

## Resultado

**40 recorridos encadenados y 54 fichas revisadas: 0 fallos reales en el código del repo.** No hay arreglos ni
tests de arreglo porque no hay nada que arreglar. Se entrega el recorrido como regresión:
`qa/lector-estado-navegacion.mjs` (`QA_ORIGIN=http://127.0.0.1:PUERTO node qa/lector-estado-navegacion.mjs`;
`SOLO=05,21` ejecuta recorridos sueltos). No está enchufado a ningún workflow (la tarea prohíbe tocarlos).

| Fallo | Cómo reproducir | Causa | Arreglo | Test |
|---|---|---|---|---|
| (ninguno real) | — | — | — | `qa/lector-estado-navegacion.mjs` |

Cubierto: faceta+recarga, facetas+Atrás/Adelante, enlace compartido en contexto limpio, `q` en hash,
página 3→ficha→Atrás, paginar x3 sin repetir libros, Restablecer, hash basura (`pagina=999`, `<script>`, `%E0%A4%A`,
precios inválidos), almacenamiento corrupto/bloqueado, Escape en las 3 hojas móviles y en el asistente, vistas
Novedades/Publicados/Próximos, precios min>max, orden (9 valores) con recarga, hash editado a mano, doble Atrás,
redimensionar con hoja abierta, offline (portada y catálogo visitados, página no visitada → offline.html),
sin JS, enlace de compartir.
Fichas (54: novedad 8, saga 8, sin portada 8, sin precio 8, descuento 8, audiolibro 6, otros 8): sin errores de
consola, 4xx/5xx propios, imágenes rotas, desbordes, «null/undefined», enlaces vacíos; ISBN presente; precio del
índice coherente con la ficha.

## Falsos positivos descartados (no son bugs)

- Cambiar facetas/orden usa `replaceState` (no ensucia el historial); solo paginar y cambiar de vista hacen `pushState`.
  Atrás tras filtrar sale del catálogo: diseño, no fallo (lo cubre `catalogue-sequence-fuzz`).
- Hidratación diferida: sin interacción previa `data-catalogue-ready` no se pone; por eso los recorridos enfocan un `summary`.
- En móvil «Filtrar/Ordenar/Género» son `<dialog>`; Escape los cierra.
- Valores desconocidos en el hash (`grupo=zzz`) se conservan sin casilla: inocuo.
- Ruido de entorno local ignorado: `assets/page-order.generated.js` (artefacto de otro builder) y consola «Failed to load resource».

## Limitaciones / pendiente

- Probado contra build local completo de la rama (26.125 libros), Chromium 1280 y 390 px, un solo motor.
- No se probó que el service worker sirva una versión vieja tras un despliegue real (necesita dos versiones desplegadas);
  la revisión estática de `service-worker.js` muestra JS/CSS/.mjs network-first y `/assets/` stale-while-revalidate: sin hallazgo.
- Zonas de PR abiertas no tocadas: #2329 (accesibilidad tarjetas), #2325 (fichas), #2314 (pie Anterior/Siguiente).
- Para continuar: enchufar el recorrido a un workflow de QA de navegador (lo lleva el jefe, ADR 0008).
