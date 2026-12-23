# Barrido rápido de Amazon continuo, versionado y vigilado (23/12/2026)

Pendiente «Bucle Amazon por barrido», paso 1. Rama `feat/barrido-continuo`.

## Cambios
- `scripts/amazon_barrido.py` (nuevo): el motor de `.local/amazon-barrido/barrido_rapido.py`, ahora en git.
  `Coordinador` (sin Edge, testeable) + trabajadores = pestañas de 1 Edge (puerto 9290, perfil en
  `OUT/perfiles/p9290`, sin imágenes, minimizado, JS de la página desactivado). Árbol Libros/castellano, página 1
  apunta hijos, hojas reparten 2..min(última, 75), orden `date-desc-rank`. Mismo formato de `estado.json`
  (`arbol`, `hechas`, `hojas`; se añaden `vuelta`, `vueltas` y `cabeza*` por hoja) y de `tarjetas.jsonl`.
- Continuo: al vaciarse la cola empieza la vuelta n+1 (`hechas` a cero, fecha en `vuelta`, historial en `vueltas`).
  Lo nuevo primero: páginas 1, luego, por hoja, la página siguiente pasa delante mientras la actual traiga <50 % de
  ASIN de la cabeza (págs. 1..3) de la vuelta anterior; después el resto de la vuelta entera. Sin topes: solo espera
  por captcha/429/503 (30 s × intento, máx. 300); una página que falla 5 veces queda para la vuelta siguiente. Tarea
  sin respuesta en 180 s vuelve a la cola; pestaña muerta se relanza.
- Rotación por tamaño (`BARRIDO_ROTAR_MB`, 1024) a `tarjetas-AAAAMMDD-HHMMSS.jsonl`, se guardan 3
  (`BARRIDO_ARCHIVOS`). `amazon_listados.importar_barrido` lee los rotados antes que el actual y `heredar_marca`
  pasa la marca de bytes (sin perder ni repetir). `amazon_rutas_catalogo` lee también los rotados.
- `scripts/amazon_listados.py barrer [--pestanas 4] [--puerto 9290] [--horas H]`. OUT: `BARRIDO_OUT` o
  `.local/amazon-barrido` del checkout principal.
- `scripts/install-amazon-barrido-task.ps1`: tarea `web-escritor-amazon-barrido` (wscript `oculto.vbs` +
  `%LOCALAPPDATA%\ventana-oculta\amazon-barrido.cmd`; worktree parcial `C:\GIT\wt-amazon-barrido` en origin/main
  en cada arranque; `--horas 23.75`; relanzado cada 30 min con IgnoreNew; si origin/main aún no tiene
  `amazon_barrido.py`, anota y sale con 0).
- Pulso: tarea `web-escritor-amazon-barrido` (26 h) y registro `C:/GIT/web-escritor/.local/amazon-barrido/barrido.log`
  con patrón `barrido` (`HH:MM:SS páginas N vuelta`, solo se escribe si avanzó), `max_horas` 1.
- `tests/test_amazon_barrido.py`: reparto de hojas y tope 75, páginas 1 primero, reanudación (también con el
  `estado.json` del 22/12), vuelta nueva por lo nuevo, historia de vueltas, captcha/429, tarea vencida, rotación +
  importación, contrato con el pulso, CLI.

## Verificado
- `pytest tests/test_amazon_barrido.py tests/test_pulso.py tests/test_amazon_barrido_carga.py tests/test_amazon_listados*.py`
  y los 4 rápidos de la norma + contratos cercanos: verdes. `puerta_previa --lista`: 172 contratos (>50), la cubre Actions.
- Prueba real (OUT temporal, 2 pestañas, ~3 min): 309 páginas, 2.352 tarjetas, 1.374 nodos, 147 hojas, 0 captchas
  (~6.000 páginas/h). Reanudación: arrancó con la cola guardada (10.313) y siguió. Edge 9290 cerrado tras cada
  prueba (0 procesos del perfil, puerto libre). Carpeta de prueba borrada.
- Al importar no se lee nada fuera de `scripts/` (el worktree parcial basta).
- Tarea registrada en Windows (03:48, cada 30 min, sin límite de ejecución).

## Carga (punto 5)
- `reading-catalogue-refresh.yml` ya no existe; la carga es «Reading catalogue intake». Hoy: run 51207164844 en
  curso a las 03:45 (job intake sin log todavía) → `pasado`/`nuevas` de hoy PENDIENTE.
- Ayer, run 51129597785 (failure): `semillas_amazon_listados` vistos 236, en_catalogo 122, nuevas 0, pasado 0.
  En catalogo-estado ya hay listado de 7.490 libros (03:01 de hoy), así que hoy debería subir.

## Pendiente
- Tras fusionar: comprobar en `barrido.log` que la tarea arranca sola (siguiente disparo ≤30 min) y que la vuelta 1
  del estado real (83.981 hechas) termina y empieza la 2.
- Ver `semillas_amazon_listados` de 51207164844 cuando acabe (`pasado` ≈ 1.000, `nuevas` > 0).
- El script suelto `.local/amazon-barrido/barrido_rapido.py` queda obsoleto (no lanzarlo a la vez que la tarea:
  compartirían `estado.json`).
