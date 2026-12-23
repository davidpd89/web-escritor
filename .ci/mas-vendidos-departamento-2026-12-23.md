# Más vendidos por departamento en el lector de Amazon (23/12/2026)

Fila: `.ci/pendientes/formatos-precios/2026-12-21-barrer-mas-vendidos-por-departamento-el.md` (alta).
Rama `feat/mas-vendidos-departamento`, PR https://github.com/davidpd89/web-escritor/pull/2792 (auto-merge).

## Cambios
- `scripts/amazon_listados.py`: trozo diario `mas_vendidos` en el estado del barredor. Cada día, cuando acaban las
  novedades, lee `MV_PAGINAS = 2` páginas de cada departamento (las hojas de las novedades) en el **orden por defecto**
  (`url_trozo(..., orden=None)`, sin `s=`), con la misma pestaña del lector. Va también con el «Barrido rápido»
  (`rapido=True`) y antes del carril del fondo. Captcha = misma página, el bucle de siempre espera: sin topes propios.
- Las tarjetas con `rio-badge-style-BEST_SELLER` (o el texto «Más vendido») se guardan en
  `.local/amazon-barrido/mas-vendidos.json` (`{isbn13: fila}`, con `insignia_en` = la categoría y los departamentos
  sumados); caducan a los `MV_GUARDAR = 9` días sin verlas. El listado publicado no cambia por este trozo.
- `scripts/amazon_listados_aplicar.py`: `filas_locales()` junta ese fichero con las filas de novedades/fondo
  (`con_mas_vendidos`): una fila por fecha más nueva no borra el distintivo; `insignia_visto` lleva el día en que se vio.
  `registro()` pone `ficha.mas_vendidos = [{puesto: 1, categoria}]` y `mas_vendidos_fecha` = ese día;
  `reading-amazon-audit.apply_ficha_completa` lo pasa a `mas_vendidos_amazon` (el campo que ya pinta la web).
- Tests: `tests/test_amazon_mas_vendidos.py` (HTML sintético de tarjeta con y sin distintivo por el extractor real en
  Chromium, URL sin `s=`, pocas páginas, caducidad, turno con barrido rápido, paso a `mas_vendidos_amazon`), y ajuste
  de `test_amazon_listados.py` y `test_amazon_listados_fondo.py` (un turno más; MAS_VENDIDOS en temporal).

## Verificado (local)
- 106 tests del barredor/aplicar/barrido/ficha en verde (el de Chromium se ejecutó, no se saltó).
- Puerta rápida (reparar_en_origen, cobertura, gh_listas, git_rutas_nul, barrido_carga): 64 en verde.
- `test_reading_amazon_audit.py` + `test_scripts_sin_salida_al_importar.py`: 27 en verde.
- `puerta_previa.py` lista 65 contratos (>50): la cubre Actions, no se ejecutó entera en local.

## Pendiente
- CI de la PR (no esperada, la sigue el jefe).
- **El jefe debe relanzar la tarea `web-escritor-amazon` tras la fusión** (no lo he relanzado).
- Tras la primera vuelta real: comprobar en `estado.json` → `recuento.paginas_mas_vendidos` / `mas_vendidos` y que
  `mas-vendidos.json` trae categorías; luego la fila de diseño
  `2026-12-21-web-distintivo-mas-vendido-con-su-catego.md` (pintar con categoría, en amarillo, con David).
- Main al empujar: el último run completado de «Contratos en main tras fusionar» (1da2cf870) estaba rojo por el
  contrato de tipografía V1, que ya arregla #2782 (en la base); el de 5b6f4ac seguía en curso. Es la primera subida de
  la rama, así que se empujó sobre e34cd90.
- Incidencia local: con la máquina cargada (un pytest grande de otro trabajador), git y pytest pasaron de 10 min; al
  parar la tarea en segundo plano se cortó un rebase a medias (index.lock huérfano). Se abortó y se rehízo; los tests
  propios no se repitieron tras el rebase (main no tocó ninguno de los ficheros del cambio).
- Nota: el worktree ya existía con este trabajo sin commitear de una sesión anterior cortada; se revisó y se completó.
