# Edad sin indicar en Infantil y juvenil (23/12/2026)

Origen: prueba de #2811 (`.ci/textos-fichas-rehacer-2026-12-23.md`, «Lectura del verificador»). Un cómic de la colección
DC Young Adults caía en «Infantil (edad sin indicar)» y los textos salían para «pequeños lectores».

## Causa

`Jerarquia.banda_edad` usaba la edad recomendada y, sin ella, el departamento de Amazon: **Infantil → «Infantil (edad sin
indicar)»**. Un libro de Infantil sin edad recomendada quedaba como infantil a ciegas.

## Señales revisadas (datos de main, 23/12)

| Señal | Libros de Infantil sin edad que la tienen | Uso |
|---|---|---|
| Edad de la ficha de Amazon (`apply_ficha` → `edad_recomendada`) | 0 (ya se aplica en origen; el resto no tiene ficha) | ya estaba |
| Nodo Amazon Juvenil (departamento de la ruta) | ya da `edad-juvenil` | ya estaba |
| `categorias_amazon` con «Juvenil > …» | 3 libros con categorías en todo el grupo | sin peso |
| `publico_amazon` | «infantil» = departamento, no tramo | no es señal de edad |
| Colección: paréntesis del título de Amazon, prefijo «Colección. Título», campo `coleccion` | 75 con «juvenil/young adult/adolescentes» en el título | **nueva** |
| Registro de entrada (todostuslibros/editorial: `coleccion`, `edad_recomendada`) | 55 en el registro; 4 con edad que no llega al libro | pendiente (no se copia al libro) |

## Cambio

- `generos_jerarquia.Jerarquia.edad_de_coleccion(libro)`: «A partir de 12 años» si una colección lleva una palabra de
  `edad.colecciones` (juvenil, young adult(s), adolescente(s)) y ninguna de `colecciones_ambiguas` («Cómic infantil
  juvenil» no da tramo). Solo palabras, nunca números («(Mundo 3D)» no es una edad).
- `set_route_ages` (builder): edad recomendada o, sin ella, la de la colección; `banda_edad` la convierte en tramo antes
  del departamento.
- Tramo por defecto renombrado: `edad-infantil-sin-indicar` «Infantil (edad sin indicar)» → `edad-sin-indicar`
  «Edad sin indicar» (y su exclusión en `config/categorias-amazon-seo.json`).
- Contratos (`tests/test_generos_jerarquia.py`): sintético de colección (prefijo, paréntesis, campo; ambiguas, números y
  palabras parecidas no cuentan) y contrato sobre la configuración real: el tramo por defecto no se llama «Infantil».

## Medida

| | Antes | Después |
|---|---|---|
| Libros de Infantil y juvenil (con ruta) | 4378 | 4378 |
| En el tramo sin edad | 3009 («Infantil (edad sin indicar)») | 2981 («Edad sin indicar») |
| Con tramo por la colección | 0 | 66 (28 salen del tramo sin edad; el resto ya estaba en Juvenil) |
| Juvenil (desde 12 años) | — | 1319 |

## Verificado en local

- `tests/test_generos_jerarquia.py`, `test_validate_fija_route_ages.py`, `test_paginas_categoria_amazon.py`,
  `test_textos_genero_amazon.py`, `test_paginas_parecidos.py`: 38 aprobados.
- Las cuatro pruebas rápidas de la norma: 54 aprobados.
- `puerta_previa.py --lista`: 127 contratos (>50): la cubre Actions.

## Pendiente

- Páginas: las regenera Actions (deploy-pages al fusionar; versionados con «content-index-check», cron 04:07 o a mano).
  La URL `#tipo=edad-infantil-sin-indicar` cambia a `#tipo=edad-sin-indicar` (fragmento, sin página propia).
- Textos ya generados con «pequeños lectores» para libros juveniles: se rehacen con la siguiente pasada de textos.
- Copiar `coleccion` y `edad_recomendada` del registro de entrada al libro (hoy no llegan): tarea aparte.
