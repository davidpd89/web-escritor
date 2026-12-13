# Orden de carga: prueba de extremo a extremo y falsos positivos (2026-12-13)

Rama `test/orden-carga-e2e`, apilada sobre #2204 (que incluye #2203); si se fusionan antes, rebasar sobre main.

## Cambios
- Hueco 1: `autores_de_novedades` devolvía los autores en el orden del catálogo; ahora van por cercanía de su novedad a hoy (y reconoce al autor con ficha aunque cambie la capitalización). `semillas_autores` respeta ese orden en vez del alfabético.
- Hueco 2: `priorizar` solo trataba como «autor de novedades» a los de candidatos frescos de la pasada; los de novedades ya publicadas caían al escalón 1/2. Nuevo parámetro `novelty_authors` ({autor: días}); dentro del escalón 0 van antes los de novedad más cercana.
- Falso positivo demostrado (revisados 25.198 títulos del catálogo): `Agenda España: Políticas y reformas…` (ensayo) se rechazaba por `^agenda`. La agenda desnuda solo cuenta sin subtítulo tras «:»; los productos reales siguen cayendo por el patrón con año/tipo y por los nodos.
- Los demás títulos marcados en el catálogo (calendarios de Adviento, colorear, pegatinas…) son no-lectura reales; no se tocan.

## Verificado
- `pytest tests/test_catalogo_amazon.py tests/test_reading_classification_repair.py`: 120 pasadas.
- Nuevos tests: `OrdenDeCarga` (4 escalones con proveedor falso, aplazados, 'Varios autores'/'Anónimo', varios autores), `risky words` en to_record.

## Pendiente
- CI de la PR (workflows congelados, no tocados). Rebase si #2203/#2204 cambian.
- Autores con varios nombres en una sola cadena y autores sin ficha ya cubiertos; no hay más huecos conocidos.
