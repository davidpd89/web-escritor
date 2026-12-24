# Categorías de Amazon en todo, carga que no se para y avisos (24/12/2026)

## Medido
- Categorías: filtros y etiquetas de la ficha usaban las de Amazon; tarjetas, miga, `genre` del JSON-LD, autores y sellos, las de antes. 4.344 de 28.274 libros no tenían ninguna categoría de Amazon y no salían al filtrar.
- Carga 51485895680 (02:43→06:23, sin publicar): 60 min de altas descartadas por un libro, 47 min de repasos (portadas 20, precios 6,5, sinopsis 10, autores 10) y varias vueltas de montaje y contratos.
- Avisos al móvil: 25 en 11,5 h; solo 2 (PingID y sesión de Copilot) eran algo que hacer por David.

## Cambios
- `config/generos-a-amazon.json` y `aplicar_equivalencias`: categoría de Amazon para todo libro que aún no la tenga, a partir de su género de antes; la de Amazon la sustituye en cuanto llega. Publicados sin categoría: 0 de 28.156.
- Tarjeta (`card_tags`), ficha (`amazon_tags`), miga (`book_trail`), `genre` (`schema_genres`), autores, sellos y llms salen de las mismas rutas (`ordered_routes`).
- Carga: la cuarentena corre también antes de las altas (un libro defectuoso no las tira) y, con libros de otra carga sin publicar, se saltan los repasos.
- Pulso: `ntfy` escribe en la bandeja local `~/ia/avisos`; al móvil solo va `ntfy_david` (sesiones, PingID).
- `test_rutas_migas_amazon`: comparaba con el JSON guardado y fallaba en main desde #2883; ahora comprueba la regla.

## Sin cambiar
- Las páginas `/recomendaciones/generos/` conservan nombre, URL y lista: son las que posicionan. Las etiquetas de Amazon equivalentes enlazan a ellas.

## Pendiente
- Verlo en una carga real y en producción tras el despliegue.
- Vueltas de montaje repetidas (~28 min cada una): encargo aparte.
