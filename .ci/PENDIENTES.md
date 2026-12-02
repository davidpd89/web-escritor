# Pendientes vivos (web-escritor)

Lista única que sobrevive a los compact. Se lee al retomar y cada tarea se marca al cerrarla, con su PR o su prueba.
Leyenda: `[ ]` pendiente · `[~]` en curso o esperando a la CI · `[x]` hecho y comprobado.

## P0: tiempos de CI y salir del bucle de 3 h

- [~] content-indexes en 3 grupos paralelos (#1718); bajaría de unos 30 a unos 12 min.
- [~] Fragmentos dinámicos de la QA con un job `plan` (#1717).
- [ ] offline-tests de reading-intake-qa: el trozo 0 tarda 23 min. Hacer que `tests/tiempos-reading-intake-qa.json` se actualice solo con los tiempos medidos.
- [ ] Analizar con datos por qué un cambio tarda 3 h: run a run, colas frente a ejecución y reintentos.
- [ ] Sacar el HTML de git (P0 de GPT). Manifiesto de afectados, caché de lychee y ntfy.

## Contenido y catálogo

- [~] Vetados: «El camino correcto de la vida» y Ediciones Gerbe (`data/reading-vetados.json`, PR fix/libros-vetados). Tras fusionar, la carga los pasa a borrador. Hay que comprobar que las fichas desaparecen.
- [ ] Textos únicos de libros, autores y editoriales nuevos (GPT y APIs). Hoy no se generan para las altas.
- [ ] Tras #1712 y #1713: relanzar los textos de #1706.

## Hosting

- [~] Workers como primario (#1709). Después, una PR de corte con `config/workers-reparto.json`.

## Revisiones

- [x] CodeRabbit no revisa solo (el repo tiene menos de 10 estrellas): se comenta `@coderabbitai review` en cada PR. Pedido en #1709-#1718 el 02/12.
- [x] P2 de Codex: en #1709 (tope frente a sitio lleno, test del corte) y en #1716 (URLs repetidas en el sitemap) arreglados; en #1713 ya estaba arreglado.
- [ ] Automatizar la petición a CodeRabbit al abrir la PR. Hay que comprobar si atiende un comentario hecho por un bot.

## Fusiones en serie

Orden: #1711, #1710 (después update-branch de #1702), #1712, #1713, #1709, #1714, #1715, #1716, #1717, #1718 y la PR de vetados.
Antes de cada una: `carga_en_curso.py`, leer los revisores y comprobar que queda MERGED.

## Visibilidad e ingresos

- [ ] Search Console y Bing (Edge 9263): errores, API e informe AI Performance. Si no hay sesión, dejarlo abierto para que David entre.
- [ ] Rondas GPT de monetización: afiliados además de Amazon, publicidad y brainstorming. Las altas las hace David con Edge abierto.
- [ ] Rondas GPT de SEO, velocidad de los flujos y automatización.

## Cola antigua

- [ ] #1698, #1679, #1680 y #1636. No tocar #1563.
