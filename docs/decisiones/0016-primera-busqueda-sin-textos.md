# 0016 — La primera búsqueda enseña resultados sin esperar a los textos del catálogo

Estado: Aceptada
Fecha: 2026-12-31

## Contexto

Buscar en `/recomendaciones/` necesitaba el índice (unos 900 KB) y los textos de los 44.000 libros (1,4 MB). En un móvil
lento, el primer resultado de «quijote» tardaba 16 s en la web publicada; casi todo era esperar a esos ficheros.
Reducirlos daba segundos sueltos: el tamaño crece con el catálogo.

## Alternativas

1. **Seguir aligerando los textos.** Mejora poco y se pierde con la siguiente carga de libros.
2. **Buscar en el servidor (Worker con base de datos).** Rápido, pero añade un servicio que puede caerse y un segundo
   buscador que mantener igual que el del navegador.
3. **Una librería de búsqueda por trozos (Pagefind).** Otro índice y otro orden de resultados distintos de los nuestros.
4. **Publicar los libros repartidos por las tres primeras letras de cada palabra** de su título y autor, y puntuarlos con
   las mismas funciones que ya usa la búsqueda completa.

## Decisión

La 4. `catalogue_search_files` escribe `recomendaciones/tarjetas/buscar-<tres letras>.json`. Con la tercera letra el JS
pide el fichero; al dejar de teclear pinta la primera página de resultados con sus tarjetas. El índice y los textos llegan
después y `apply()` da la lista entera, el recuento y los filtros, empezando por los mismos libros.

Solo se usa con los filtros sin tocar. Si la palabra es muy común («los», «del»), es un ISBN o solo casa con la editorial,
se espera a la búsqueda completa, como antes.

## Motivo

La espera deja de depender del tamaño del catálogo, sin servicios ni librerías nuevas, y si un fichero falla queda lo que
ya había.

## Consecuencias

- El primer resultado y el recuento total llegan en momentos distintos.
- El recuento puede tardar alrededor de un segundo más, porque comparte conexión con las primeras tarjetas.
- Unos 4.500 ficheros más por publicación (56 MB sin comprimir), en una carpeta que ya se publicaba.

## Control automático

- `tests/test_catalogue_index.py`: ningún libro falta en el fichero de una palabra suya.
- `qa/catalogo-primer-toque-al-momento.mjs`: con el índice bloqueado se ven resultados; al llegar, la lista empieza por
  los mismos y las tarjetas no se vuelven a crear.

## Cuándo revisarla

Si un fichero pasa de 1 MB sin comprimir (el mayor, «mar», tiene 697 KB) o si los ficheros alargan la publicación.

## Fuentes

- Medidas del 31/12/2026 con `qa/proxy-publicada.mjs`: móvil simulado (1,6 Mbps, 150 ms, procesador 4 veces más lento),
  caché vacía, tres pasadas por búsqueda. Primer resultado, antes y después: «quijote» 12,4-13,1 s y 1,4-1,5 s; «harry
  potter» 12,2-13,1 s y 1,2-1,3 s; «garcia lorca» 11,8-12,3 s y 1,2-1,3 s; «sapiens» 15,6-16,0 s y 0,7 s.
- Lección: `config/lecciones/primera-busqueda-espera-a-los-textos.json`.
