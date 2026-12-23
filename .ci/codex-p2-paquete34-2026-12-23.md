# Hallazgos P2 de Codex en la PR #2685 (paquete-34), 23/12/2026

Tarea del jefe: arreglar los 4 P2 de Codex en la PR de revisión #2685 (paquete-34, cerrada).

## Cambios
- `scripts/cobertura_cercana.py:88`: **no se reproduce en main**. #2761 (backlog #2613) ya hizo que
  `Presupuesto.fetch` devuelva `None` al fallar y que `recorrer` lance `ListadoFallido` (el listado queda a medias y
  `completo: false`); lo cubre `test_un_listado_que_falla_no_cuenta_como_terminado`. Sin cambios.
- `scripts/cobertura_cercana.py:140`: la página frontera ya no corta el listado sin más. Solo se para si una fecha
  **legible** pasa la ventana en el sentido del listado (asc: > hasta; desc: < desde). Una fecha ilegible en el
  extremo no lo prueba, así que se sigue con la página siguiente.
- `scripts/cobertura_cercana.py:258`: `publicados_en_la_web()` filtra a `estado == 'publicado'` (misma regla que
  `published_books()`); un borrador ya no cuenta como `en_la_web`.
- `scripts/check-responsive-images.py`: las regex `<img[^>]*>` y `<source[^>]*>` cambian por `TagParser` (html.parser),
  que lee la etiqueta completa y su línea (`getpos`). Un `>` entrecomillado ya no la corta.

## Verificaciones
- Tests nuevos en `tests/test_cobertura_cercana.py` (2 de paginación, 1 de borrador) y en
  `tests/test-check-responsive-images.py` (img y source con `>` entrecomillado, y la línea).
- Con el código de main fallan los 3 que reproducen los hallazgos 2, 3 y 4. Con el arreglo: 19 passed y OK.
  `test-responsive-image-parser-adversarial.py` y `test-responsive-picture-source-sizes.py` siguen en PASS.

- `puerta_previa.py` (36 contratos) pasó de 10 min en local con la máquina cargada: la cubre Actions.

## Pendiente
- CI de la PR (la sigue el jefe).
