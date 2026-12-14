# samuel31 — reparadores 2 (14/12/2026)

Continúa `.ci/samuel29-reparar-en-origen-2026-12-14.md` (PR #2263).

## Hecho
1. **Reparadores de las reglas que solo iban a cuarentena** (`scripts/reparar_en_origen.py`, mismo detector que el contrato):
   - `precios` ← `test_market_published_offer_chronology.test_price_dates`. `precio_incumple(libro, oferta)` lo importa el
     contrato; el reparador retira el precio (y su referencia) de una oferta con precio < 100 cts o no entero (nunca inventa
     uno) y acota fechas (verificación ≤ revisión ≤ hoy).
   - `título único`: la causa estaba en el generador, no en el dato: `book_title` solo miraba hermanos con la MISMA lista
     de autores y la cola «Primer autor y otros» es común a listas distintas. Ahora se comparan hermanos por primer
     firmante (`title_siblings`, `lead_clash`); si el corte choca, cae al sufijo con ISBN (único siempre). Detector
     compartido: `titulos_de` / `titulos_repetidos` (el contrato de `test_reading_intake_pipeline` los usa).
     Efecto en el catálogo real: 25.127 publicados, 0 repetidos y solo 4 títulos cambian (reciben el ISBN por prudencia).
   - `dos_puntos` (contrato nuevo de #2254 `test_titulo_dos_puntos`, que no estaba clasificado: el control de clase de
     #2263 estaba en rojo en main por eso). Regex compartida `reading_titles.ANTES_DE_DOS_PUNTOS`.
   - Inventario: el resto de reglas del contrato ya estaban en `CONTRATOS`/`FAMILIAS` (reparables o irreparables con motivo).
2. **Cuarentenas de las últimas 14 cargas** (`python scripts/cuarentenas_historicas.py 14`, baja `data/reading-quarantine.json`
   de cada PR `automation/reading-catalogue-*`): 5 causas, 17 libros: `test_price_dates` ×10 (ebook a 99 cts),
   `título único` ×6 (Cuerpo de Profesores ×3, Neurocomunicación ×2, Libros de Cámara del Concejo ×1), gritos ×1 (FEMINISMOS)
   y título vacío ×1 (isbn-9781329655430): las dos últimas ya reparadas en #2263. Cada una es un test en
   `tests/test_reparar_en_origen.py` (`CasosRealesDeCuarentena`, con los autores/títulos reales; el de título único
   comprueba además que con el generador anterior sí chocaba).
3. **Rojo de código en main ≠ fallo de datos** (`publish-reading-refresh.py`): `resume_pending` devuelve `esperar_main`
   si la PR de datos está roja Y `main-contratos` está en rojo en main (`main_en_rojo`, misma regla que `main_verde`, falla
   abierto). Entonces no se cierra, no se traslada (`carry`) ni se regenera, y `refresh()` no consulta fuentes: informe
   `publisher-report.json` con `rojo_de_codigo_en_main` + `clase_rojo: codigo`, y `noche.py` lo anota como `aplazado`
   (no cuenta como fallida). Con main verde o ilegible todo sigue igual (regenerate/carry).

## Comprobado (local, worktree de checkout parcial)
- Verde: `test_reparar_en_origen` (19), `test_titulo_dos_puntos`, `test_market_published_offer_chronology`,
  `test_book_title_cribado`, `test_titulo_limpio_seo`, `test_lecciones`, `test_reading_intake_pipeline` (37),
  `test_reading_pending_publication`, `test_reading_pending_multiple`, `test_noche_pr_abierta`, `test_noche`, `test_main_verde` (93).
- `test_reading_quarantine` y `test_ensayo_carga` dan 29 fallos por «portada local inexistente» (faltan portadas en el
  checkout parcial; ya ocurría en #2263): NO comprobados aquí, los valida la CI de la PR.

## Pendiente
- CI/fusión de la PR (ver PR). Workflows sin tocar.
- La parte 2 de la tarea (robustez de la carga: reintentos y fuentes caídas) va en PR aparte si queda cuota.
- `recuperador_ttl` sigue sin activarse en la carga (decisión de David).

## Prompt para seguir
«Lee .ci/samuel31-reparadores-2-2026-12-14.md. Revisa que la PR de samuel31 esté fusionada y, en un worktree propio, añade
a la carga nocturna reintentos con espera (Retry-After) para fuentes caídas, con test y PR aparte.»
