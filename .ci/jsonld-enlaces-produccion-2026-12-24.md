# Auditoría JSON-LD y enlaces en producción — 24/12/2026

Rama `seo/jsonld-enlaces-prod-1224`. La producción canónica es **https://davidportodiaz.com**: `https://davidporto.es/`
responde 200 con cuerpo vacío (no es la web; dominio aparcado o redirección rota fuera del repo, a revisar por David).

## Ejecutado contra producción

| Comprobación | Resultado |
|---|---|
| `scripts/auditar_jsonld_produccion.py --muestra 150` | 0 errores; 150 páginas (45 libros, 25 autores, 15 editoriales, 12 géneros, 15 herramientas, 5 listados, 33 fijas); 1.620 URL de @id/url → 200 |
| `qa/production-jsonld-link-integrity.mjs` (ámbito completo) | PASS: 107 bloques en 85 fuentes públicas, 96 URL propias vivas |
| `qa/enlaces_internos_recorrido.py --max 3000` | 0 enlaces rotos, 0 5xx, 0 cadenas de redirección, 0 migas rotas; 41 «huérfanas» (falso positivo, abajo) |
| `qa/enlaces_internos_fichas.py --n 60` | antes: 5 «404» + 1 «Más del autor vacío» (falsos positivos); después del arreglo: 0 404; el «vacío» comprobado a mano como falso |
| Revisión por tipo (script sobre las 150 + 3 categorías + 2 parecidos) | Book + BreadcrumbList en 45/45 fichas; Offer solo con precio verificado (5/45), EUR, availability schema.org, url Amazon; AggregateRating en 0 páginas (no hay dato real: correcto); Person con sameAs en 6/25 autores (solo con fuente verificada); ItemList en autores, géneros, categorías y listados |

## Hallazgos

Arreglados (en origen, por clase, con test `tests/test_qa_fichas_en_la_web.py`, que entra solo en los contratos):

1. **QA que eligen fichas por `estado == publicado`**: los libros de portada provisional y los autopublicados no
   tienen ficha a propósito (`portada_provisional.en_la_web`, David 22–23/12). El muestreo daba 404 falsos
   (5 de 60 en vivo). Corregidos `qa/enlaces_internos_fichas.py` (en_la_web), `qa/reading-navigation-roundtrips.mjs`,
   `qa/reading-failure-resilience-browser.mjs` (comparaba `data-catalogue-total` con todos los publicados, que ya no
   cuadra) y `qa/reading-catalogue-v2-browser.mjs` (enLaWeb). El test prohíbe el filtro solo por estado en cualquier
   QA que construya rutas /recomendaciones/libros/.
2. **Huérfanas falsas con el recorrido cortado**: `ruta_profunda()` incluye ahora parecidos y editoriales además de
   libros y autores. Verificado en vivo: las /parecidos/ están enlazadas desde su ficha (200).
3. **«Más del autor» leído antes de tiempo**: se leía el texto de `main` a los 400 ms fijos; ahora espera a que
   `[data-catalogue-count]` diga ≥ 1 (hasta 8 s). En vivo: Leticia García y Anne Berest → True; búsqueda sin
   resultados → False.

Descartados:

- Editoriales sin `ItemList`: usan `CollectionPage` + `hasPart` con el @id de cada Book (válido); el carrusel
  ItemList de Google no admite libros y añadirlo inflaría miles de páginas sin beneficio.
- Offer en `las-manecillas-del-recuerdo/kindle` con `amzn.to`: enlace corto oficial de Amazon, válido.
- `/recomendaciones/sagas/` da 404: no hay índice por diseño y ninguna página la enlaza; las sagas viven como
  `BookSeries` en la ficha (aún no hay sagas con ≥ 3 entregas publicadas para página propia).
- Ningún fallo real de generador o builder en esta muestra: no se toca el HTML ni los builders.

## Pendiente

- `davidporto.es` sirve 200 vacío: si debe redirigir a davidportodiaz.com, se configura en el DNS/hosting (fuera del repo).
- El recorrido completo (19.824 URL en cola con tope 3.000) no se ha hecho aquí; lo cubre el cron nocturno.
- Verificar en CI la PR (la sigue el jefe).
