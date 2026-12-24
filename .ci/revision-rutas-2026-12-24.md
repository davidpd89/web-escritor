# Revisión de producción de las rutas principales, 24/12/2026

Rama `revision-rutas-2026-12-24`. Tarea del jefe: enlaces, accesibilidad y rendimiento en móvil de davidportodiaz.com.

## Rutas revisadas (las fichas y el género/categoría, al azar del sitemap publicado)

`/`, `/recomendaciones/`, `/recomendaciones/generos/narrativa-juvenil/`, `/recomendaciones/categorias/cocina/rapida-y-facil/`,
3 fichas (`otros-escritos-contemporanea-narrativa-9788466388252`, `ojala-algun-dia-te-encuentres-79-cum-sideris-narrativa-9791388285950`,
`otra-manera-de-vivir-2-una-reflexion-alternativa-a-los-salmos-9781445290270`), `/recomendaciones/editoriales/`,
`/recomendaciones/autores/` y el buscador (`/recomendaciones/?q=novela`; no hay página `/buscar/`: el buscador es el
filtro `q` del catálogo).

## 1) Enlaces rotos (comprobado)

Se usó el analizador de `qa/enlaces_internos_recorrido.py` (`Pagina`, `pedir` con 429/Retry-After). Ese script hace un BFS
de toda la web, así que para estas 10 páginas se sacaron sus enlaces y se comprobaron con HEAD (GET si 405), a ritmo
de 0,15 s y respetando 429/Retry-After. **1.173 enlaces internos únicos, 0 con 4xx/5xx.**

## 2) Accesibilidad (comprobado)

`pa11y-ci` del repo (configuración `.pa11yci`: WCAG2AA, solo errores, umbral 0) sobre las 10 rutas: **9 limpias, 1 error
real**, ninguno por umbrales viejos:

- `/recomendaciones/?q=novela` (pasa a `#q=novela`): la pestaña «Solo ya publicados» llevaba
  `href="#q=novela&estado=publicados"`, un enlace a un ancla inexistente (WCAG 2.4.1, G1 NoSuchID).
  **Arreglado en origen** (`assets/reading-catalogue.js`, versión 108 → 109): el href lleva la ruta delante
  (`/recomendaciones/#q=…`), igual que la paginación. El clic sigue igual (el JS lo intercepta) y no cambia nada
  visible. Contrato: `tests/test_catalogo_pestanas_href.py`.
  Comprobado en Chrome (puppeteer) contra producción con el JS nuevo inyectado: href `/recomendaciones/#q=novela&estado=publicados`
  y, tras el clic, la misma URL y el mismo estado que con el JS publicado.

## 3) Rendimiento móvil (medido, poco fiable)

`scripts/psi_movil.py --pasadas 2`. Sin clave de PSI va con Lighthouse 13.6 local; el equipo estaba cargado (otros
trabajadores) y dos tandas se cortaron a los 10 min, así que solo hay 5 páginas:

| Página | Perf | LCP s | CLS | TBT ms | 23/12 |
|---|---|---|---|---|---|
| `/` | 41 / 91 | 5.7 / 2.4 | 0 / 0 | 7995 / 283 | CLS 0 |
| `/recomendaciones/` | 46 / 71 | 6.7 / 5.9 | 0 / 0 | 2597 / **308** | TBT 694 |
| `/recomendaciones/autores/` | 99 / 27 | 1.2 / 16.3 | 0 / 0 | 77 / 25124* | CLS 0 |
| `/recomendaciones/editoriales/` | 83 / 61 / 30 | 3.1 / 6.2 / 14.7 | 0 | 224 / 444 / 16797* | CLS 0 |
| ficha todo-bajo-control | 80 | 5.4 | 0 | 0 | CLS 0 |

`*` = pasada contaminada por la carga. Lo estable: **CLS 0 en todas** (como el 23/12). El mejor TBT de
`/recomendaciones/` (308 ms) queda por debajo de los 694 ms del 23/12, pero la otra pasada dio 2.597 ms: no se puede
afirmar mejora ni empeoramiento. Fila nueva: `.ci/pendientes/rendimiento-movil/2026-12-24-rendimiento-movil-medir-con-la-api-de-ps.md`.

## Para David (cambio visible)

Nada: ningún hallazgo pide cambiar el aspecto.

## Verificaciones locales

- `pytest tests/test_catalogo_pestanas_href.py tests/test_reading_format_pages.py` + los 4 de la norma: 62 pasan.
- `node --check assets/reading-catalogue.js`: bien.
- `scripts/check-asset-versions.py` no corre en local (falta el árbol generado: `materializar_generados.py` sale con 75);
  lo cubre Actions.

## Pendiente

- Medir rendimiento con la API de PSI (fila nueva arriba).
- Procesos: Chrome de puppeteer y Lighthouse cerrados; no queda nada mío abierto.
