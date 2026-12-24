# Páginas de género retiradas — 24/12/2026

Decisión de David (24/12): fuera `/recomendaciones/generos/`. Repetían el catálogo, no estaban en el menú y daban 55 clics de Google en cuatro semanas (35 páginas; la web entera, 11.405).

## Qué cambia

- Dejan de generarse las 34 páginas de género, las 6 de temporada, su índice y sus RSS, con el código que solo usaban ellas (generador, JS, CSS, guía, textos «Por dónde empezar» e introducciones).
- Cada URL antigua redirige con un 301 a su categoría de Amazon (`config/generos-retirados.json`, aplicado por `reglas_generos` en `scripts/reparto_workers.py`). El destino se comprueba en cada despliegue: si la categoría se queda sin página, va a la de su tipo de libro y, si tampoco, al catálogo. Romantasy va a Fantasía; las temporadas, al catálogo; los RSS, al de novedades.
- Las categorías que antes enlazaban a la página del género (Fantasía, Terror, Historia…) tienen ahora la suya en `/recomendaciones/categorias/`.
- «Géneros» sale del pie, del panel «Explorar», del mapa del sitio, de `llms.txt` y del registro. «Novedades de la semana» usa los géneros de Amazon.
- Los enlaces compartidos con el filtro antiguo (`/recomendaciones/#genero=fantasia`) siguen funcionando.
- «Ver todas» (#2910, de otra sesión, el mismo día) abría una lista de enlaces a las páginas de género: ahora lista las categorías de Amazon que tienen página, con su tipo de libro al lado.
- «Ver los N libros con filtros» de cada categoría abre el catálogo con los próximos incluidos: en Fantasía anunciaba 789 y salían 722.
- `/recomendaciones/fantasia/`, `/recomendaciones/thriller/`… escritos a mano llevan a su categoría (`assets/404-redirect.js`).

## Comprobado

- Redirecciones con `wrangler dev` 4.169.0 sobre una web de prueba: con y sin barra, RSS, índice, género inventado y parámetros `?utm`; todas en un solo salto a una página 200.
- Generación completa en local: 26.071 libros, 67 categorías; en 2.379 páginas, 0 enlaces a géneros y 0 rotos.
- Navegador, escritorio: el enlace antiguo `#genero=` filtra y cada categoría abre el catálogo con los libros que anuncia (789, 471 y 243).
- Filtros de #2897 en producción: 74 filtros y 2.732 tarjetas, sin fallos.
- En producción tras el despliegue (24/12, 15:10): 47 direcciones antiguas con 301 a una página 200; 67 categorías y 50 páginas más (portada, mapas, `llms.txt`, RSS) en 200 y sin enlaces a géneros; «Ver todas» bien en móvil y escritorio; uso real de los filtros, 27 pasos en escritorio y 18 en móvil, sin fallos.
- Contratos nuevos: `tests/test_generos_retirados.py` (destinos reales, sin cadenas, sin enlaces a las páginas retiradas) y `tests/test_reading_category_pages_smoke.py` (puerta de datos de la carga).

## Pendiente

- 31/01/2027: ver si `/recomendaciones/categorias/` trae visitas; si no, retirarlas igual (`.ci/pendientes/gsc-indexacion/2026-12-24-revisar-categorias-a-fin-de-enero.md`).
- Google tardará semanas en cambiar las URL antiguas por las nuevas; no borrar las redirecciones.
