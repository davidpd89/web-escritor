# ChatGPT automático en Instant (11/12/2026)

## Cambios
- Web: `config/gpt-modos.json` en `instant` por defecto, en `expertos` y en `fichas-editorial` (`textos-autor` y veredictos ya lo estaban). `consulta` sigue en `high` (consultas manuales de arquitectura).
- Web: `gpt-consulta.mjs` mira la posición del selector (con «Medium» puesto daba `instant` por bueno).
- Web: segunda vuelta de verificación en el mismo chat para fichas de autor y de editorial; la revisada solo sustituye a la primera si llega entera y sin errores.
- RRSS (rama `integracion/crecimiento-2026-10`): `set_power` por posición (comparaba «Instantánea» con una interfaz en inglés), todo en Instantánea, segunda vuelta en respuestas (`reply_writer`) y textos de Pinterest; Pinterest (textos e imágenes) ahora fija el modo, antes heredaba el último usado.

## Comprobado
- Imagen de Pinterest en Instant: calidad equivalente a la anterior (texto y portada correctos).
- Textos de Pinterest: dos turnos, 84 s. Ficha de autor (`eva-munoz`, sin guardar): dos turnos, 153 s, sin errores.
- `gpt-consulta.mjs` en vivo: termina en Instant.
- Tests web: 135 pasan, 2 fallan porque el worktree ligero no tiene `recomendaciones/`.
- Tests RRSS relacionados: 10 fallos en la primera pasada; 2 eran del cambio (corregidos). Los otros 8 son de X, Facebook, Threads y registro de saltos.

## Sin comprobar
- `model_slug` real en el servidor: respondió 429. Verificado solo por la posición del selector.
- Segunda vuelta de `reply_writer` y de fichas de editorial en vivo.

## Pendiente de decisión
- Codex (`autorepair` nocturno, esfuerzo `medium`) gasta la misma cuota y no tiene Instant; se puede bajar a `low`. No se ha tocado.
