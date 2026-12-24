# 0012 — Árbol de géneros del catálogo: tipos, ≤12 géneros por tipo, sinónimos y edad

Estado: Aceptada
Fecha: 2026-12-23

## Contexto

Pedido D6 de David. Los filtros del catálogo salen del árbol de categorías de amazon.es (#2686, #2691:
`data/reading-amazon-rutas.json`, 23.161 de 28.274 libros con ruta). La cascada era Grupo > Tipo > Género >
Subgénero, y Novela bajaba directa a los géneros: **75 géneros planos** (Poesía 1.179 libros, Fantasía 630… Médico 5),
con sinónimos sueltos (Misterio / Thriller y suspense; Literatura española / Literaria / Literatura y ficción;
Médica / Médico; Gótica / Gótico) y unos 60 pares de nombres casi iguales (plural, género, orden de palabras).
Poesía y Teatro eran géneros de Novela. En Infantil y juvenil el primer nivel era el departamento de Amazon, no la
edad. Referencias que gustan a David: Casa del Libro y Pasajes (Literatura > género > subgénero; Poesía, Teatro y
Cuentos al lado de Novela; tramos de edad en infantil).

## Alternativas

1. **No hacer nada.** Sin coste; la lista de 75 sigue siendo inusable y los sinónimos parten los libros en dos.
2. **Listas fijas a mano en el builder** (géneros de librería inventados y cada libro a uno). Rápido, pero se separa de
   Amazon, hay que reclasificar 23.000 libros y cada barrido nuevo lo rompe.
3. **Árbol de Amazon tal cual, más profundo** (Departamento > Contenedor > Género). Fiel, pero «Literatura y ficción»
   sigue con ~40 hijos y los sinónimos siguen ahí.
4. **Configuración versionada sobre el árbol de Amazon (elegida):** un único `config/generos-jerarquia.json` con los
   tipos (y sus nodos de Amazon), los grupos grandes de primer nivel, el mapa de sinónimos y los tramos de edad; un
   módulo (`scripts/generos_jerarquia.py`) que lo aplica al generar las rutas y, para la edad, al construir la web.

## Decisión

Tipo de libro (Novela, Poesía, Teatro, Cómic y manga, Infantil y juvenil, Historia y ensayo, Salud y crecimiento,
Cocina, Ocio y viajes, Estudio y trabajo) > Género (≤ 12 por tipo) > Subgénero > Sub-subgénero, calculado desde el
camino de Amazon con la configuración. Infantil y juvenil: el primer nivel es el tramo de edad del libro.

## Motivo

- Sale de los datos: cada grupo reúne nodos reales de Amazon; nada se reclasifica a mano y un barrido nuevo se
  ordena solo. Los grupos de Novela siguen a Casa del Libro/Pasajes (respuesta GPT del 23/12) ajustados a los datos.
- **N = 12:** la cascada enseña 12 hijos antes de «Ver todos» (`LIMIT` en `assets/reading-catalogue.js`); con ≤ 12 el
  primer nivel se ve entero. Casa del Libro usa 10 en Novela y Pasajes 6; 12 deja sitio a LGBTQ+ y Biográfica sin
  mezclar géneros dispares.
- Sinónimos: mapa explícito para los de significado (misterio/thriller, literaria/literatura española…) y unión
  automática de los nombres que solo cambian en plural, género, tildes u orden, con lista de excepciones
  (`distintos`: Hermanas/Hermanos, Autoras/Autores…). Así entran también «todos los parecidos» de barridos futuros.
- La edad se calcula al construir (no al generar las rutas) porque la edad recomendada llega de las fichas de
  Amazon en la carga nocturna, y las rutas solo se regeneran con un barrido.

## Consecuencias

- Las facetas conservan sus claves por compatibilidad (`grande` = tipo de libro, `tipo` = género, `gen` = subgénero,
  `sub` = resto); los enlaces viejos `#tipo=…` de fichas compartidas pueden apuntar a valores que ya no existen (sale
  todo el catálogo, sin error).
- Desaparece el atajo «directo» de Novela en la cascada; un tipo con un solo género sigue bajando solo.
- Infantil y juvenil: hoy solo 293 libros traen edad recomendada; el resto cae en «Juvenil (desde 12 años)» o
  «Infantil (edad sin indicar)» según el departamento de Amazon. Mejora sola al llenarse `edad_recomendada`.
- El JSON de rutas de la página pesa menos (92 KB frente a 123 KB) al unir sinónimos.

## Ampliación (24/12/2026): taxonomía de Amazon en todo el catálogo

David (22/12) pide sustituir la clasificación vieja por la de Amazon. Regla única en la entrada, sin tocar libros a
mano: `amazon_rutas_catalogo.aplicar_migas` convierte las migas de cada libro (`categorias_amazon`, nombres largos de
Amazon) en rutas con la tabla `migas` del JSON (camino de nombres del árbol → ruta, la misma regla que el barrido) y
las suma a las del barrido. La usan el generador y el builder (`amazon_routes`, con las migas que fija
`set_route_ages`), así lo que la carga nocturna trae con migas se clasifica al construir sin esperar a otro barrido.
Una miga que se queda en un contenedor («Cómics y novelas gráficas», «Ficción por género») deja el libro en su tipo.
Lo deducido de las categorías de antes (≥ 60 % de 8 libros) sigue, pero va en `heredadas` y se cae en cuanto el libro
trae migas; sin nada claro, el libro se queda sin ruta. `schema_version` 2. Cifras en
`.ci/reclasificar-taxonomia-amazon-2026-12-24.md`. Control: `tests/test_rutas_migas_amazon.py`.

## Control automático

`tests/test_generos_jerarquia.py`: casos sintéticos y contratos sobre la carga real (ningún tipo con más de
`max_primer_nivel` géneros; `max_primer_nivel` igual al `LIMIT` de la cascada; sinónimos sin cadenas ni sin resolver y
sin nombres casi iguales; Poesía y Teatro son tipos y no aparecen dentro de Novela; Infantil y juvenil solo tiene
tramos de edad en el primer nivel). Además `amazon_rutas_catalogo.py` no escribe rutas que incumplan el máximo.

## Fuentes

- Respuesta de ChatGPT (23/12/2026) sobre Casa del Libro y Pasajes: Casa del Libro, 10 categorías de Novela
  (Clásicos, Humor, Viajes, Fantástica, Contemporánea, Ciencia ficción, Terror, Histórica, Negra, Romántica y
  erótica) y Poesía/Teatro/Cuentos aparte; tramos infantiles 0–2, 3–4, 5–6, 7–9, 10–12 y juvenil +13.
- Barrido local de categorías de amazon.es (`.local/amazon-barrido`, 2.539 nodos, 1.164.150 tarjetas).
- PR #2686 (cascada), #2691 (datos del barrido completo).
