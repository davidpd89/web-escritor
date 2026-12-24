# Carga más corta: publicar en menos de 90 min (24/12/2026)

Rama `fix/carga-mas-corta` (sobre main con #2886 fusionada). Medido sobre el run 51485895680 (log y estado bajados
en una sesión anterior; hoy la API devolvió 403 por cupo y no se volvió a pedir).

## Dónde se iban las altas (02:44→03:44, 60 min sin una línea)
| Fase | Peticiones | Antes (estimado) | Después (estimado) |
|---|---|---|---|
| Listados por fecha de todostuslibros (`semillas_fechas`) | 1036 (504 listados + 532 fichas solo para leer una fecha) | ~38 min (1 s de pausa + ~1,2 s de respuesta, medida hoy) | ~15 min: ~53 % de esas fechas ya están en casa (catálogo o `amazon-listados.json`: 13.539 ISBN en la ventana) y la pausa cuenta desde la petición anterior |
| Creators (reintentos, semillas, autores, novedades) | hasta 600 (config) | ~10 min | igual |
| Aplicar (portadas, textos, cuarentena) | — | ~11 min (932 altas × ~0,7 s) | igual |
| Más vendidos, sitemap, listados del lector | pocas | ~1 min | igual |

Desde ahora cada fase deja `Altas · <fase>: N s (peticiones…, nuevas…)` en el registro: la próxima carga da el
reparto exacto en lugar de esta estimación.

**Mismas altas**: `test_misma_cola_con_menos_peticiones` corre `semillas_fechas` dos veces con la misma entrada (con y
sin fechas de casa): la cola de semillas, de la que salen las altas, es idéntica, se hacen menos peticiones y la
diferencia coincide con `fechas_de_casa`.

## Montaje y contratos
| | Antes | Después |
|---|---|---|
| Libro defectuoso nombrado por un contrato de solo datos | vuelta entera (~10 min páginas + 12-22 min contratos + ~9 min `--check`) | se aparta antes de construir (`check-reading-data.py --sin-paginas`: 26 de 69 contratos, 177 s en local) |
| Tras construir | todos los contratos | si el catálogo no cambió, solo los que leen páginas (`--con-paginas`) |
| Vuelta tras apartar | todos los contratos de datos | primero solo los que fallaron (`--solo`); si pasan, la pasada entera |
| `materializar.comprobar` (builders `--check`) | en cada vuelta | una vez, tras la última |

Ningún contrato se quita (`test_ningun_contrato_se_queda_fuera`). Prueba real: con el catálogo local,
`--sin-paginas` nombra 5 libros con sinopsis cortada (que la carga apartaría antes de pintar).

## Repasos
| | Antes | Después |
|---|---|---|
| Con libros esperando (heredados o altas de hoy) | 47 min (portadas 20, precios 6,5, sinopsis 10, autores 10) antes de montar | ninguno: van en sus jobs (Precios Amazon; Autores pendientes, que ahora también busca sinopsis) |
| `market_refresh` con libros esperando | barrido de respaldo | sin barrido: solo valoraciones y formatos (no tienen otro job) |
| Lote recuperado con libros | fichas de autor y sello antes | sin ellas |

## Verificado
- `tests/test_carga_mas_corta.py` (16) y la batería previa al push: verde.
- Los 69 ficheros que nombran lo tocado: 19 fallos propios (tests que simulaban el orden anterior) adaptados; los 9 que
  quedan fallan igual con los scripts de main en este equipo (entorno local, no del cambio).
- Main rojo (run 51579034390: `test_builders_lf`, `test_reading_sinopsis_cortada`): pasan sobre la cabeza de main.

## Pendiente
- Verlo en una carga real (no se lanzó: había una en marcha) y leer las líneas `Altas ·` para cambiar la estimación por la medida.
- Reconstruir solo las páginas afectadas: no hecho (`materializar.construir` monta todo); propuesta: que los builders
  acepten la lista de ids apartados y borren o rehagan solo esas fichas y los índices que las citan.
- La puerta completa (238 contratos) la cubre Actions.
