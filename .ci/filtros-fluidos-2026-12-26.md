# Filtros del catálogo sin vaivenes (26/12/2026)

Encargo de David: al pulsar «Novela» y luego «Acción y aventura» la página cargaba, se desmarcaba, se volvía a marcar,
enseñaba el catálogo sin filtrar y volvía a cargar. Une el trabajo propio y el de Porto 10 (p9, carga del panel).

## Causas y arreglo
- Dos pasos ponían y quitaban el aviso de carga cada uno por su lado → un solo aviso con motivos (`setBusy`).
- La marca salía al final → se pinta al tocar, también antes de tener el índice.
- 48 tarjetas de un género salían de 27 páginas enteras (1 MB) → `recomendaciones/tarjetas/N.json`, 12 por fichero y por
  categoría (`catalogue_card_files` en Python y `shards` en JS hacen la misma cuenta; lo prueba `test_catalogue_index`).
- El índice se bajaba y leía al tocar → se prepara en reposo, a trozos de 35 ms y sin tocar lo que se ve.
- La lista se vaciaba y se rellenaba → la anterior espera, atenuada, a que estén las primeras tarjetas de la nueva.
- Los géneros de la cascada salían 1-2 s después y empujaban la lista → salen con ella.
- Web actualizada con la pestaña abierta: leía ~500 páginas antes de recargar → recarga una vez y conserva lo elegido.
- `data-catalogue-ready` se ponía con el catálogo aún sin filtrar (QA de main en rojo, run 51939622514: enlace con filtros
  y `pagina`) → espera al resto del índice.
- De p9: casillas de Amazon creadas al usarlas, mercado en reposo y validado una vez, sin recuentos repetidos.

## Pedido por David el mismo día
- «Sagas» enciende «Incluir próximamente» y al quitarla lo apaga (98 de 966 sagas enseñaban un solo libro).
- «Edición»: «Todas las ediciones especiales» o cada tipo (especial, ilustrada, coleccionista, limitada).

## Medido como visitante (Chromium, mismo recorrido y equipo)
| | Antes | Después |
|---|---|---|
| Móvil, Novela | 3,8 s, aviso encendido dos veces, marca al final | 1,2 s, marca a los 0,2 s, un solo cambio |
| Móvil, Acción y aventura | 0,8 s | 0,4 s |
| PC, Novela | 1,1 s | 0,5 s |

Respuesta al toque (INP, CPU 2x): 70-360 ms. Tamaño: +147 MB sin comprimir y ~2.500 ficheros (el sitio tiene 3,85 GB y
103.607 en Workers, sin tope total).

## Pendiente
- Comprobar en la web publicada tras el despliegue los mismos recorridos.
- Visto y no tocado (diseño): el globo «¿Te enseño esta página en medio minuto?» tapa los primeros resultados en móvil.
