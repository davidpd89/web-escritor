# prices-report formato_ajeno / precio_raro y los 681 sin segunda tapa — 23/12/2026

Rama `fix/prices-report-formatos-1223` desde `origin/main` 1800b7b. Filas:
`2026-12-21-revisar-a-fondo-prices-report-formato-aj` y `2026-12-17-003-tras-la-fusion-comprobar-en-las-cargas-s`.

## (a) prices-report de la última carga con informe

Fuente: artefacto `reading-intake-review` del run 51287535531 (carga manual 23/12 08:32, la última con artefacto;
acabó en failure y `cortado_por_tiempo: true`, por eso main no recogió sus cambios). Totales: 1.650 libros, 2.358
precios, 184 formatos nuevos, **3 formato_ajeno, 10 precio_raro**.

**precio_raro (10): los 10 son reales.** En todos el precio quitado es el de *otra* edición en papel (nunca el ASIN propio
= ISBN-10 del libro ni su enlace): importaciones de Argentina/Chile (950…, 987…, 956…), ediciones viejas (B00…) o de
otro sello, de vendedor externo, a 4,9×–79× el otro papel. Ejemplos: «La niebla y la doncella» tapa dura B008HGNAGU
750 € frente a 9,45 €; «Veinticuatro horas…» B00G9BVVCU 312 € frente a 12,99 €; «El marciano» 9562625516 322 €
frente a 16,10 €. Son los «10 publicados de antes de la regla» que el barrido inicial de cada carga quita; como la carga
falló, main los seguía teniendo con precio. **Apartados** en datos con la propia `drop_price_outliers`.

**formato_ajeno (3): reales.** Los tres son del mismo libro, «Así habló zaratrustra» (Ediciones Mi-lla, 9791399286588,
tapa dura): tapa blanda 8497945875 «ASÍ HABLÓ ZARATUSTRA: 2 (LETRAS MAESTRAS)» (otra editorial y tomo), y un Kindle y
un Audible de otras ediciones; los tres sin precio, guardados el 14/11. No son de esta edición: **apartados** con
`drop_foreign_asins` (quedan en `asin_ajenos`). Aviso: el detector los marcó por la errata del título del libro
(«zaratrustra», autor «Friederich Nietzche»); el resultado es correcto, pero la errata del dato viene de la fuente.

Sin falsos positivos → no se toca el detector (ni test nuevo de detector). Diff de datos: 13 cambios en 10 ficheros de
`data/reading-catalogue/libros/`, nada más.

## (b) Los 681 con un solo papel (16/12)

Método: grupo reconstruido del catálogo en b4d3512 (16/12): publicados con Kindle y audiolibro y una sola tapa →
**681 exactos**. Comparado con el catálogo de main 1800b7b (23/12):

- de los 681, **23 tienen ya las dos tapas con precio** (29 con las dos en datos). El 17/12 eran 0. **Mejora.**
- catálogo entero: dos tapas con precio 157 → **314**; dos tapas en datos 307 → 457.
- `formatos_amazon_buscados` de los 681: 385 buscados desde el cambio de método (15/12) (329 el 18/12, 52 el 20/12,
  4 el 21/12); 296 aún no (47 nunca, 246 el 12–13/12, 3 antes). El relleno `metodo` sigue (formatos_perdidos.py:
  17.784 pendientes por método, ≈6 días).
- `PYTHONUTF8=1 python scripts/formatos_perdidos.py`: 28.156 publicados; Kindle 7.386, audiolibro 1.098.

Como el número mejora, no se buscó causa en la entrada (Creators/listados) ni se usaron credenciales.

## Verificación
- Apartado: script con las funciones de `reading_amazon_market` sobre el catálogo; solo cambian los 11 libros previstos.
- Puerta local: ver sección final.

## Pendiente
- Volver a medir los 681 cuando el relleno `metodo` haya pasado por los 296 que faltan.
- Errata de título/autor de isbn-9791399286588 (fuente de la editorial), no corregida aquí.
