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
- Contrato ampliado y registro de lecciones: 8 pruebas aprobadas. Contrato final, incluida la comprobación de todos los bloques publicados con el id en el fallo: **9 aprobadas**.
- `check-reading-data.py --fallos ...` iniciado y detenido al confirmar que faltan portadas/páginas/sitemap en este worktree ligero. No aprobado; no se repite sin artefactos.
- Lectura de los dos casos de #2087, sin modificarla: el builder limpia 1 bloque de `isbn-9788466667289` y 2 de `isbn-9788467940923`; ninguno apartado. El recuento de 277 fichas/321 fragmentos se contrasta con los ids actualmente publicados del catálogo.
- PR: [#2119](https://github.com/davidpd89/web-escritor/pull/2119), commit bot `16f443b4f04`. Fusión automática squash activada.
- Codex completado sin hallazgos; comentarios de revisión vacíos. CodeRabbit omite por superar su límite de 100 archivos. Revisión existente #2088: hallazgos sobre calendarios/social, ajenos a este cambio.
- Última consulta: PR abierta, 9 checks aprobados, 12 pendientes, 6 omitidos, 0 rojos. Construcción de generados y SonarCloud en curso. **La CI completa y la fusión no están confirmadas.**
- Pendiente remoto: completar CI y fusión automática de #2119, confirmar despliegue y posteriormente la publicación de textos de las 21:00. No se toca #2087.

## Procesos
- Comprobación general temporal y sus hijos detenidos. Vigilante local de fusión detenido al cerrar; GitHub conserva la fusión automática y las ejecuciones remotas de CI. Ningún bucle del usuario tocado.
- Este informe se actualiza localmente al cerrar; no se hace un segundo push de documentación que reinicie los checks.

## Continuar
> Lee `.ci/ia-marcado-2026-12-11.md` en este worktree. Comprueba la PR `fix/textos-sin-marcado-2026-12-11`, resuelve solo fallos confirmados y fusiona al pasar los obligatorios. No toques #2087, workflows ni los bucles. Verifica después el despliegue y la publicación de textos de las 21:00.
