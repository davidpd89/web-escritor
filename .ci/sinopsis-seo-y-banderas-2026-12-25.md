# Sinopsis y posicionamiento; banderas, Kindle Unlimited y descuentos (25/12/2026)

## Decisión: la sinopsis de la editorial no se reescribe
Se deja entera y se añade texto propio. Medido con Search Console (24/11 a 21/12, run 51339944129), solo fichas que ya estaban antes del 24/11 y comparadas dentro del mismo mes de salida, popularidad y tamaño de editorial (catálogo del commit baaa9069e09):

| Comparación | Aparecen en Google | Clics por mil fichas | Impresiones por ficha |
|---|---|---|---|
| Sinopsis entera frente a ninguna (1.489 y 960) | 95,6 % / 90,8 % | 880 / 990 (sin diferencia clara) | 30 / 20 |
| Sinopsis entera frente a extracto corto (1.531 y 322) | 95,1 % / 90,4 % | 886 / 612 | 35 / 23 |
| Con texto propio frente a sin él (1.513 y 3.265) | 94,1 % / 90,7 % | 950 / 711 | 36 / 18 |

Límites: son comparaciones, no un experimento; puede que se diera texto antes a los libros con más tirón. No hay fichas con la sinopsis reescrita, así que ese efecto no está medido. Ni la búsqueda ni GPT (Instant) encontraron una prueba publicada que lo demuestre.
Experimento posible, si algún día interesa: unas 4.000 fichas por grupo y 11 semanas (estimación de GPT, no comprobada).

## PR #3080
Banderas, filtros «Traducido a» y «Kindle Unlimited», aviso en la ficha y «Solo con descuento» recuperado. Pruebas locales OK (idiomas 7, carrusel 3, formatos 19).
Enlace de Kindle Unlimited comprobado: `kindle-dbs/hz/signup?tag=…` redirige a la página de suscripción y conserva la etiqueta.

## Pendiente
- Carga 51759032633: falló en «una persona por autor» (cinco clásicos con «Y»); arreglada en la rama fix/autor-y-conjuncion y por relanzar. «Sinopsis pendientes» 51769877717: en marcha.
- Fase 3, por orden: orden de lectura de sagas, de qué trata y para quién es, valoraciones, comparativa de formatos y ediciones, libros parecidos y otros del autor.
