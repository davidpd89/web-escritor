# Memoria del lector de Amazon, carriles de textos y puerta de datos (26/12/2026)

Rama `memoria-lector-carriles`, worktree `.worktrees/memoria-lector`. Sin reiniciar nada en marcha: los cambios entran
cuando el jefe reinicie lector y carriles tras fusionar.

## Medidas reales (privado de Windows, `psutil`)

Procesos vivos antes del cambio: lector 975-1.121 MB; carriles 828 / 912 / 933 MB.

### 1. Lector (`.local/medir/medir_memoria_lector.py`, catálogo entero de origin/main y foto fija de los registros)

| | antes | después | ahorro |
|---|---|---|---|
| retenido (catálogo + registro publicado + registros locales) | 512 MB | 319 MB | −38 % |
| pico extra al guardar `audit-plano.json` (cada 90 s) | +290 MB | +0 MB | −100 % |
| tiempo de carga del catálogo / de `due` / de guardar | 6,3 s / 0,24 s / 3,65 s | 6,2 s / 0,21 s / 3,0-3,7 s | igual |

Salidas iguales: cola de `due` (9.010 libros, mismo orden), cola sin navegador, ISBN sueltos, lotes, autores e ISBN;
`audit_book` igual en 400 de 400 libros comparados en el mismo proceso (las dos medidas por separado diferían en 18
porque el lector real estaba leyendo justo esos libros entre una y otra). El fichero guardado, mismos bytes.

Cambios: catálogo con los 19 campos que lee el bucle (`CAMPOS_BUCLE`, medido con un dict que anota cada clave leída;
`from_git(..., campos=)` sin `libro_categorias`), registro publicado resumido (`resumen_publicado`: fecha, estado,
versiones y migas) y `write_json` por trozos (mismos bytes, CRLF incluido).

### 2. Carriles de textos: NO SE CAMBIA (no llega al 25 % medido)

Con 0,8-1,4 GB libres no se pudo medir el catálogo entero sin arriesgar el equipo: `.local/medir/medir_memoria_textos.py`
(sin IA, salida temporal) reproduce el carril con 16 y 32 de los 64 trozos (`--trozos`), la misma lógica a escala.

Qué crece (tracemalloc y globales tras cada fase):
- La ficha intercalada de autor lee `data/reading-authors.json` en cada ficha (pico +207 MB para quedarse 47) y el
  almacén de autores de Amazon cada hora (pico +213 MB para 6 MB de bios). No depende del tamaño del catálogo.
- Cada refresco lee el catálogo nuevo con el viejo vivo en `_RUTAS_DE`, `_BY_ID`, `_HUELLA`, `AFFINE_INDEX`,
  `CATEGORY_INDEX`, `_CATALOGUE_CACHE` y `_BOOKS_BY_AUTHOR` (dos catálogos e índices a la vez hasta el pending
  siguiente).
- La memo de afines, `_PREPARADAS`, `_AUTORES` y `WORN` no crecen (≤ 6 MB).
- El resto es memoria que Python no devuelve tras cada pico (tracemalloc ve 62 MB vivos con 439 MB privados).

Se probaron dos arreglos (leer esos dos JSON en un proceso hijo; soltar catálogo y cachés antes de leer el nuevo,
con vuelta al commit anterior si falla) y se midieron:

| escala | métrica | antes | con los arreglos | ahorro |
|---|---|---|---|---|
| 1/16 | privado tras las dos fichas intercaladas | 440 MB | 225 MB | −49 % |
| 1/4, 3 refrescos | pico | 559 MB | 382 MB | −32 % |
| 1/4, 3 refrescos | privado máximo / final | 352 / 345 MB | 338 / 338 MB | −4 % / −2 % |
| 1/2, 1 refresco | pico | 668 MB | 534 MB | −20 % |
| 1/2, 1 refresco | privado máximo / final | 458 / 441 MB | 444 / 444 MB | −3 % / +1 % |

El privado acaba igual en cuanto hay un refresco y una segunda ficha: el ahorro del primer tramo se pierde. No llega
al 25 % medido, así que los arreglos se deshicieron (no van en la PR). Datos: `.local/medir/t16-*.json`,
`t32-antes.json` y `t32-despues.txt` del worktree. Siguiente idea si se quiere seguir: que la ficha intercalada y la
cola de pendientes corran en un proceso hijo de vida corta (el pico lo paga el hijo y se devuelve al salir), o
medir a escala real cuando haya más de 2 GB libres.

### 3. `check-reading-data.py`

Fuera de Actions, `procesos()` elige los hijos por la memoria libre (900 MB por hijo, 1 GB de reserva; al menos 1).
Antes: uno por CPU (12 en este PC) en los contratos unittest y 4 en los de script y artefacto. Con 0,2-0,8 GB
libres ahora abre 1 (−92 % de hijos con el catálogo a la vez); con 4,7 GB, 4. En Actions y con `PUERTA_PROCESOS`, igual.

## Verificaciones

- `tests/test_lector_amazon_memoria.py`, `tests/test_puerta_procesos_memoria.py`, `tests/test_reading_catalogue_store.py`
  (sin el del catálogo real), `tests/test_check_reading_data_procesos.py`, `tests/test_check_reading_data_scripts.py`,
  `tests/test_contratos_canal_libros.py`: verdes.
- Puerta local: ver la PR.

## Pendiente

- Medir el lector real a la media hora tras el reinicio del jefe y comparar con 975-1.121 MB.
- Carriles de textos: sin cambio (ver punto 2).
- El registro sin navegador (`audit-plano.json`, 128 MB en memoria) sigue entero en el lector: hace falta para
  guardarlo; no se tocó.
- Al arrancar, el lector lee `audit-plano.json` de una vez (pico de ~350 MB transitorio); no se tocó.
