# Publicación de textos: el árbol perdido (29/11/2026)

- **Fallo**: `.local/reading-texts/main` se quedó sin `.git` el 20/11; `clean_main_tree` solo miraba si existía el directorio y su `reset --hard`/`clean` caían en el repositorio padre. Publicaciones del 28 y 29/11: `TypeError: 'NoneType'` en `index_categories`.
- **Cambio**: el árbol se valida como raíz git propia; si no lo es se aparta (sin borrar contenido) y se recrea. Vale también para la auditoría de Amazon.
- **Comprobado**: `tests/test_clean_main_tree.py`, 5 casos; con el código anterior fallan los del árbol perdido.
- **Pendiente**: ver la publicación de textos de las 21:00 del 30/11.
