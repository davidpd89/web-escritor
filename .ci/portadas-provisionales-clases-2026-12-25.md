# Libros sin portada real: clases y arreglo (25/12/2026)

Rama `fix/portadas-clases-2026-12-25`. Datos: `origin/main` 59f30d90165 (catálogo, `data/reading-amazon-audit.json`).

## Antes

2039 libros con portada provisional (`portada_provisional.es_provisional`): 2037 publicados y 2 borradores (52 son autopublicados).
Todos tienen ISBN-13; 2037 vienen de la ingesta de Amazon (`amazon_catalogo`, altas del 11/2026 y del 12/2026, antes de
que el 20/12 se dejara de publicar altas sin cubierta). Tramos: 120 salen de hoy al 27/03/2027 y 1045 salieron en los últimos 60 días.

| Clase | Libros | Comprobado |
|---|---|---|
| Sin ISBN | 0 | todos tienen `isbn13` |
| Amazon sin imagen: ficha leída con «Imagen no disponible» (B) | 590 (67 próximos, 460 últimos 60 días) | 10/10 fichas reales sin imagen: 9791399336276, 9791399255300, 9791387924577, 9791399300604, 9791399338102 (próximos); 9791388200151, 9791399058444, 9791370625429, 9788492787791, 9781805206224 (últimos 60) |
| Nunca auditados en la ficha (D): cola general detrás de ~23 000 | 1274 (35 próximos, 452 últimos 60) | 10/10 fichas reales sin imagen: 9788467984446, 9791399242249, 9788410633407, 9788466360425, 9791399222135; 9791399221060, 9788419833624, 9791370623470, 9791370383046, 9791399268737 |
| Marcador guardado como portada (A): la auditoría guardó la URL del GIF de 60×49 o del de 650×930 | 99 de 104 | 104 descargas: 97 GIF 60×49, 2 «imagen no disponible» 650×930 (9788419686305, 9791387928636) |
| Imagen rechazada por tamaño o proporción | 4 | 9788418052095 (143×218), 9791370621483 (100×150), 9788431339159 (236×314), 9791399022223 (1000×443, proporción 2,26) |
| Imagen duplicada de otro libro | 1 | 9791388366253 (480×755, misma imagen que otra ficha) |
| Sin ASIN auditable (979 sin ISBN-10 ni formatos; el ASIN de origen estaba en `fuente_publicacion_url`) | 193 (49 últimos 60 días) | 10/10 fichas de origen leídas, todas sin imagen: 9791399036299, 9791388385483, 9791388535635, 9791388385452, 9791399213638… |
| Portada solo en Kindle | ≤16 con ASIN de Kindle | 1/1 leída válida: 9791399336276 → B0HWGM3QK2 (349×500) |
| Portada en otra edición (mismo título y autor) | 19 | p. ej. 9786316863201 → 9788410391543 (no vale: otra edición) |
| Error de descarga guardado para siempre | 0 | auditoría `error` 2 libros (9788467981469, 9791399220995); se reintentan al día siguiente (RETRY_AFTER) |
| Otras fuentes por ISBN | — | Open Library: 40/40 con 404. Google Books: 429 por cuota anónima desde este equipo (en Actions va con clave); históricamente 23 portadas |

Conclusión: el ~96 % son libros cuya cubierta Amazon aún no ha publicado. Se recuperan cuando Amazon la publica y alguien
vuelve a mirar: así llegaron 3423 portadas tras el alta (Google 23, Open Library 3). Ese es el método que más rinde.

## Arreglo (método, no libros)

- `scripts/reading-amazon-audit.py` `due()`: los libros con portada provisional que salen de hoy a 92 días o salieron hace
  menos de 60 (`portada_por_llegar`) van primero, del más cercano al más lejano, y se releen cada 3 días (`COVER_AFTER`)
  en vez de cada 7 y detrás de toda la cola.
- `scripts/reading_amazon_market.py` `audit_asin()`: sin formatos ni ISBN-10, el ASIN de la ficha de Amazon de origen
  (`fuente_publicacion_url`); sigue pasando el control de título («otra_obra»).
- Pruebas: `tests/test_reading_amazon_audit.py` (2 nuevas). No se toca la tarjeta sin portada.

## Comprobado

- 98 pruebas de auditoría y mercado en verde; obligatorias previas al push en verde; puerta previa: 31/32 en verde,
  `test-ci-content-lane.py` falla en local por el árbol sin materializar (lo cubre Actions).
- Simulación con los datos de hoy: 1129 provisionales en la ventana entran ahora en los puestos 1–1129 de una cola de
  28 222 (antes, repartidos hasta el puesto 28 221). Libros de la ventana sin ASIN auditable: 49 → 0.
- Main tenía en rojo `test_public_time_semantics_codex_p2.py`; en la cabeza de main pasa (3/3).

## Después esperado

Cada pasada del lector local relee primero esas ~1130 fichas (~380 al día con relectura cada 3 días). Una portada que Amazon
publique entra en ≤3 días en vez de esperar semanas. No recupera nada si Amazon no pone la imagen: hoy 0 de 30 fichas leídas la tenían.

## Pendiente

- El barrido de precios (que lleva el repaso nocturno de portadas por la API) se salta desde el 22/12 por «la carga tiene
  datos en vuelo» (run 51586894993): ningún provisional tiene `portadas_amazon_buscadas` posterior al 23/12. Tarea aparte.
- Kindle como portada en la auditoría (≤16 libros) y los 4 rechazados por tamaño: poco volumen, sin tocar.
- Google Books no se pudo medir desde aquí (cuota anónima).
