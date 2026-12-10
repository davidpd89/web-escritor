# Sesión noche 09→10/12/2026 (David duerme; autónomo)

Encargo: todo lo pendiente (N1–N10 en PENDIENTES.md), 2 rondas GPT por tarea, no parar.

## Fusionado (comprobado en GitHub)

- #2035 géneros: la ficción sale de Ensayo y el teatro va con la poesía.
- #2036 portada con selector «¿Qué buscas?» (N1).
- #2037 guía v6.
- #2040: Atlas en español, lugares en las fichas de autor y radar de convocatorias nuevas (Convoca y BDNS).
- #2030 D5: faceta de emoción.
- #2042 editoriales homogéneas (N6). Incluye `facet_group` sin valores repetidos.
- #2043 lote:
  - menús por territorios (N2/N9);
  - Telegram por género (N10);
  - radar con niveles, BOE y reverificación con PDF;
  - autores en los lugares del Atlas (N7).

## Abierto (estado a las 05:15 Madrid)

- #2047 Novedades · 7 días (N4):
  - regeneración verde;
  - Sonar: comparador explícito en los `sort` de la QA (34f4f0f6ec0).
- #2048 ficha de autor:
  - próximas ediciones, recuento por obras y botón de Amazon;
  - su regeneración 48464978688 cayó por el fallo de abajo; relanzar cuando se fusione #2049.
- #2049 QA del menú de editoriales y **arreglo de la carga** (058b1a5d18d):
  - vigilante `esperar_requeridos --fusionar` en marcha.
- #2050: cobertura del radar con reloj fijo.
- #2051 promotor del radar:
  - alta automática solo si la convocatoria está confirmada en su página oficial: año, rol de la fecha (descarta el fallo y la ceremonia), anulación, cuota (cualquier importe) y título por palabra completa;
  - fallos aislados por candidata;
  - escritura atómica;
  - ensayo con los datos de main: 46 altas y 128 descartes, sin pérdidas.
- #2052: reloj del radar (bot).

## Carga nocturna caída (48438918770): causa y arreglo

- **Síntoma:** `build-reading-catalogue.py --check` daba «recomendaciones/autores/index.html desactualizado» nada más escribirlo. Era el mismo rojo que content-indexes en #2049 y que la regeneración de #2048.
- **Causa:** en el filtro «Grupo editorial» están «Grupo Anaya» y «GRUPO ANAYA», con el mismo slug y el mismo casefold.
  - El orden empataba y decidía el set, que sigue `PYTHONHASHSEED`.
  - La deduplicación de #2042 se quedaba con el primero, así que cada proceso pintaba un rótulo distinto.
- **Reproducido en local:** con las semillas 1 y 2 salen hashes distintos. La única diferencia es `<span>Grupo Anaya</span>`.
- **Arreglo de clase:**
  - un rótulo fijo por slug (la variante que no va en mayúsculas) y desempate total;
  - test `tests/test_reading_catalogue_determinismo.py` con seis semillas: con main salen 3 variantes y con el arreglo, una;
  - lección `render-no-depende-de-semilla-hash`.
- **Pendiente:** cuando se fusione #2049, lanzar la carga (`gh workflow run reading-catalogue-sync.yml --ref main`) y relanzar la regeneración de #2048.

## Listo en local, sin PR (tope de 2 PR de producto)

- **Guía por zonas v7 (N3):** `.worktrees/guias2`.
  - 42 ok contra producción.
  - Falta: rebase con las versiones de assets actuales y PR.
- **Atlas:** `.worktrees/atlas3`, feat/atlas-libros-y-webs.

## Pendiente

- Ver PENDIENTES.md, sección «Encargo nocturno 09→10/12».
- Sin investigar en main: «Post-deploy deep audit» y «Navigation round trips (advisory)».
- Telegram/Discord: las invitaciones por canal de Discord las tiene que crear David.
