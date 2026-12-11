# Textos generados sin marcado interno — 11/12/2026

## Cambios
- Continuación del trabajo sin confirmar dejado en HEAD `4aaa6c070d5`; rama `fix/textos-sin-marcado-2026-12-11`.
- Limpieza compartida de citas, entidades y marcado de ChatGPT, nombres internos de campos y referencias al registro de datos. Se usa al guardar y en el builder que publica con el código de main, incluso con productores antiguos GPT/Meta.
- Lo irreparable se aparta por bloque de libro o ficha de autor/editorial; una segunda opinión irreparable se rechaza por separado. Sin retener el lote.
- Main: **321 fragmentos corregidos en 277 fichas**, 0 apartados; autores/editoriales: 0 casos detectados. Veredictos de clasificación publicados: solo etiquetas y huellas, sin prosa. También se protege el motivo de la segunda opinión al guardarlo.
- Inventario con antes/después: [ia-marcado-inventario-2026-12-11.json](ia-marcado-inventario-2026-12-11.json). Reproducible con `python .ci/limpiar-textos-marcado.py`; `--aplicar` guarda la reparación y `--informe ruta.json` conserva el inventario.
- Lección registrada con contrato que nombra los ISBN afectados. No se modifican workflows, #2087 ni los bucles.

## Comprobaciones y límites
- Antes: entidades como `【entity-Kindle¦canonical_name=Kindle】` y `formatos_disponibles` en la prosa de main, reproducidos con datos reales y fixtures.
- Después de corregir: inventario sin hallazgos (`{}`). `git diff --check` correcto.
- Primera batería dirigida: 88 aprobadas; 2 pruebas de renderizado de editoriales no ejecutables aquí porque falta `recomendaciones/index.html`.
- Contrato ampliado y registro de lecciones: 8 pruebas aprobadas; se añade después la comprobación de todos los bloques publicados, con el id en el fallo.
- `check-reading-data.py --fallos ...` iniciado y detenido al confirmar que faltan portadas/páginas/sitemap en este worktree ligero. No aprobado; no se repite sin artefactos.
- Pendientes al redactar: última prueba ampliada, CI de PR, revisión y fusión. Actualizar con los resultados definitivos.

## Procesos
- Comprobación general temporal y sus hijos detenidos. Ningún bucle del usuario tocado.

## Continuar
> Lee `.ci/ia-marcado-2026-12-11.md` en este worktree. Comprueba la PR `fix/textos-sin-marcado-2026-12-11`, resuelve solo fallos confirmados y fusiona al pasar los obligatorios. No toques #2087, workflows ni los bucles. Verifica después el despliegue y la publicación de textos de las 21:00.
