# Pendientes vivos (web-escritor)

Lista única que sobrevive a los compact. Se lee al retomar y cada tarea se marca al cerrarla, con su PR o su prueba.
Leyenda: `[ ]` pendiente · `[~]` en curso o esperando a la CI · `[x]` hecho y comprobado.

## P0: tiempos de CI y salir del bucle de 3 h

- [~] content-indexes en 3 grupos paralelos (#1718); bajaría de unos 30 a unos 12 min.
- [~] #1711: el test de lotes dependía de tool-tests.yml y daba 0 lotes; ahora usa un workflow sintético (93d8d6c4dec). 02/12 12:20: había 116 runs en cola por «Tool engine tests» (unittest de toda la batería en serie, sin timeout, 3 h por PR). Cancelé 9 de esos runs, que no son obligatorios ni los espera la puerta. Al fusionar #1711 desaparece.
- [~] Fragmentos dinámicos de la QA con un job `plan` (#1717).
- [ ] offline-tests de reading-intake-qa: el trozo 0 tarda 23 min. Hacer que `tests/tiempos-reading-intake-qa.json` se actualice solo con los tiempos medidos.
- [ ] Analizar con datos por qué un cambio tarda 3 h: run a run, colas frente a ejecución y reintentos.
- [ ] Sacar el HTML de git (P0 de GPT). Manifiesto de afectados, caché de lychee y ntfy.

## Contenido y catálogo

- [~] Vetados: «El camino correcto de la vida» y Ediciones Gerbe (`data/reading-vetados.json`, #1719). Tests locales de vetados y cuarentena en verde; `test_reading_quarantine.py` lanza la batería entera y se deja a la CI. Tras fusionar, la carga los pasa a borrador. Hay que comprobar que las fichas desaparecen.
- [~] Textos únicos de libros, autores y editoriales nuevos (GPT y APIs).
  - Editoriales: #1721, con `scripts/reading-publisher-texts.py` (144 sellos pendientes) y pintado en la ficha. Tests en verde. Faltan la prueba real con GPT (1 sello) y el bucle.
  - Autores: 798 pendientes. La prueba de 1 autor está en marcha; después, el bucle `run --port 9261 --hours 12`.
  - Altas nuevas: los bucles toman primero los pendientes; falta enlazarlos a la carga nocturna.
- [ ] Tras #1712 y #1713: relanzar los textos de #1706.

## Hosting

- [~] Workers como primario (#1709). Después, una PR de corte con `config/workers-reparto.json`.

## Revisiones

- [x] CodeRabbit no revisa solo (el repo tiene menos de 10 estrellas): se comenta `@coderabbitai review` en cada PR. Pedido en #1709-#1718 el 02/12.
- [x] P2 de Codex: en #1709 (tope frente a sitio lleno, test del corte) y en #1716 (URLs repetidas en el sitemap) arreglados; en #1713 ya estaba arreglado.
- [ ] Automatizar la petición a CodeRabbit al abrir la PR. Hay que comprobar si atiende un comentario hecho por un bot.

## Fusiones en serie

Orden: #1711, #1710 (después update-branch de #1702), #1712, #1713, #1709, #1714, #1715, #1716, #1717, #1718 la PR de vetados (#1719), la de metas (#1720) y la de textos de editorial (#1721).
Antes de cada una: `carga_en_curso.py`, leer los revisores y comprobar que queda MERGED.

## Visibilidad e ingresos

- [x] Search Console (9263, 02/12): 7.785 indexadas y 3.255 sin indexar (1.744 rastreadas sin indexar + 1.502 descubiertas, casi todas fichas de libro: falta texto propio). Los 5 noindex y el 404 son intencionados. Sitemap con 18.656 URLs leído hoy. 5.896 clics en 3 meses. La sugerencia de Shopping no aplica (somos afiliados, no vendedores).
- [x] Bing (9263): 136 clics y 2,9 mil impresiones. Avisos: pocos enlaces entrantes y metas cortas.
- [~] Metas cortas (Bing): PR #1720. Autores 611→0, editoriales del catálogo 71→0 y directorio de manuscritos 2 de 150 (por debajo de 110 caracteres). Tests de builders e idempotencia OK. Falta: CI, CodeRabbit (en cola) y fusionar.
- [ ] Contenido único (ronda GPT 02/12 hecha). Plan: P0 auditoría de indexación por API (URL Inspection, ~2.000 consultas/día → ~9 días para todo); P0 toda alta nueva (libro, autor, editorial) sale con módulo propio validado + enlaces internos antes de entrar al sitemap prioritario; P0 enlazado bidireccional libro↔autor↔editorial↔género y sin huérfanas; P1 enriquecer las 3.246 no indexadas con BNE/Wikidata/Google Books/Open Library; experimento 4×200 (control / contenido / enlaces / ambos) medido a 7-14-28-56 días.
- [ ] API de Search Console (URL Inspection) para medir la indexación por tipo de ficha sin navegador. Revisar AI Performance de Bing.
- [ ] Monetización (ronda GPT 02/12 hecha). P0 David: alta en Awin y solicitud Casa del Libro (5 %, cookie 30 d) y Fnac; Kobo también. P0 yo: módulo de enlaces comerciales por ISBN junto al de Amazon (cuando haya IDs de afiliado). P1 kit editorial + directorio PRO vendidos en Payhip (sin cuota) — pendiente de la decisión de David sobre pagos. P1 newsletter Brevo segmentada lectores/escritores + Adtraction. P2 AdSense con un bloque manual.
- [ ] Rondas GPT de SEO, velocidad de los flujos y automatización.

## Cola antigua

- [ ] #1698, #1679, #1680 y #1636. No tocar #1563.
