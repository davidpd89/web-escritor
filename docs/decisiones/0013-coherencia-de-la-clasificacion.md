# 0013 — La categoría de Amazon se contrasta con lo que ya se sabe del libro antes de usarla

Estado: Aceptada
Fecha: 2026-12-29

## Contexto

Amazon coloca libros donde vende, no siempre donde corresponde. *Witch Watch 22*, un manga, solo traía «Arte y
fotografía > Diseño y moda»; *El general en su laberinto*, «Fantasía > Paranormal». Salían en esas categorías, en sus
novedades y en los libros relacionados.

La respuesta correcta ya estaba guardada: 31.178 de los 45.887 libros tienen veredicto
(`data/reading-classification-verdicts.json`) y otros 8.201, segunda opinión (`data/reading-classification-gpt.json`).
El fallo era de arquitectura:

1. Las categorías visibles (`amazon_routes`) salían solo de Amazon. La corrección vivía únicamente en los canales.
2. Una segunda opinión contradictoria añadía el género bueno, pero no quitaba el malo si venía de Amazon.
3. Los temas del estante («Arte y diseño») sobrevivían al veredicto y pesaban mucho en los relacionados.
4. Para recomendar un libro de otro autor bastaba compartir un tema, aunque no compartieran ningún género.

## Alternativas

1. **No hacer nada** y esperar a que Amazon corrija. Sin coste; unos 2.700 libros siguen mal colocados.
2. **Excepciones por libro o por título.** Rápido, pero no evita el siguiente caso.
3. **Reclasificar todo el catálogo con IA.** Gasta cuota en decenas de miles de libros ya revisados.
4. **Guardar una clasificación validada en un fichero nuevo.** Duplica veredictos y opiniones, y hay que mantener las
   tres copias de acuerdo en cada carga.
5. **Calcular la coherencia al construir, con lo ya guardado (elegida).** Una función pura en el único punto del que
   salen todas las categorías. Sin IA nueva y sin datos nuevos.

## Decisión

`scripts/coherencia_clasificacion.py` corrige las rutas de Amazon después de las equivalencias y antes del tramo
infantil. La usan el generador de la web, los canales de Telegram y la cola de veredictos.

**Quién decide**, de más a menos: veredicto; colección escrita en el título («(Manga Shonen)»); segunda opinión con
motivo. Sin ninguna, manda Amazon.

**Qué se corrige:** solo lo incompatible. Un cómic sin categoría de cómic, un cómic de ficción en «No ficción» o en
«Cómo crear cómics» (los manuales de dibujo se quedan), una novela en no ficción o al revés, y fantasía o ciencia
ficción en un libro que no lo es. Los géneros vecinos se respetan.

**Qué pasa con la duda:** el libro se publica igual y pasa al principio de la cola diaria de veredictos. Entran los
corregidos sin veredicto, los que Amazon pone a la vez en novela y no ficción, y las novelas que la segunda opinión
cree no ficción (una sola opinión no basta para sacar un libro de novela).

**Relacionados:** un libro de otro autor necesita un género común y el mismo formato (cómic o no; un ensayo sobre
cómics no es un cómic). El carrusel «Los
más vendidos en…» se salta la categoría en la que casi nada se parece al libro. Lo que los lectores de Amazon compraron
o vieron junto al libro no cambia: es una señal real.

## Motivo

- El dato original no se toca. Si Amazon o el veredicto cambian, la corrección cambia o desaparece sola.
- La procedencia queda en `coherencia` ({id: fuente, retiradas, añadidas}) y se consulta con
  `python scripts/coherencia_clasificacion.py --libro ID`.
- Es idempotente y no gasta IA en lo ya revisado: la cola solo pide los libros nuevos o cuya ficha cambió.

## Consecuencias

- Medido el 29/12 con 50.129 libros: 2.921 corregidos (2.422 por veredicto, 494 por segunda opinión, 5 por el título),
  1.081 dudosos y ninguno sin categoría. En 202 fichas de muestra, todas conservan 6 relacionados y cambian 11.
- Los géneros propios (`libro-categorias.json`) se recalculan en la siguiente carga o publicación de veredictos.
- Matiza la regla del 27/12 «la categoría es la de Amazon»: sigue siendo la de Amazon salvo contradicción demostrada.
- Límite: un error de Amazon en un libro sin veredicto, sin segunda opinión y sin contradicción interna no se detecta
  hasta que la cola lo lea.

## Control automático

`tests/test_coherencia_clasificacion.py`: un caso por clase de fallo.
`tests/test_coherencia_clasificacion_smoke.py`: el contrato sobre el catálogo real, antes de la PR de la carga y con el
nombre de cada libro que lo incumple, para apartar solo ese.
Lección: `config/lecciones/categoria-amazon-sin-contrastar.json`.

## Fuentes

Auditoría de ChatGPT aportada por David (29/12/2026) y medición propia sobre el catálogo. Amplía el ADR 0012.
