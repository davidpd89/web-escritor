# Auditoría móvil de 20 fichas de libro (390x844) — 2026-12-14

Alcance: 20 fichas al azar (semilla 1412) de `sitemap-libros-a/b.xml` en producción, Chromium (Playwright) con viewport 390x844, móvil/táctil. Script temporal fuera del repo; resultados crudos no versionados.

## Resultado

| Comprobación | Resultado |
|---|---|
| HTTP 200 | 20/20 |
| Errores de consola / pageerror | 0/20 |
| Desbordamiento horizontal (scrollWidth = 390) | 0/20 |
| Título (h1) visible | 20/20 |
| Autor visible (enlace `/autores/` o bloque autor) | 20/20 (comprobación laxa: ver límites) |
| Portada principal cargada (naturalWidth > 1) | 20/20 |
| Enlaces de compra Amazon con `tag=` | 20/20 en los enlaces de compra del libro; ver nota |
| Alturas de toque >= 24 px | 0/20 pasan: ver fallos |

Fichas: bobadas-9788426741622, a-veces-nadie-...-9788418967931, argumentacion-juridica-9789564078014, alta-cultura-descafeinada-...-9788432319396, bajo-el-muerdago-...-9788466379595, alla-vamos-nate-...-9788427223004, auditoria-de-sistemas-...-9786630029598, babilonia-...-9788466382328, bola-de-drac-...-9788413416663, boyfriends-1-9786073842037, american-western-...-9788412835656, anecdotario-de-un-breaking-up-9789893809747, aventuras-en-el-litenverso-9788412571752, benditos-colores-...-9791388439308, asia-menor-...-9788425455346, anatomia-estructuras-...-9791388023286, aysel-desde-el-silencio-...-9781300151340, ballotage-9789870566182, battle-royale-5-9789875622432, alicia-en-el-pais-de-las-maravillas-...-9788408277163.

## Fallos

1. **Objetivos táctiles < 24 px (20/20 fichas).** Siempre los mismos enlaces de texto en línea de cabecera/pie: `Inicio` (17 px), `Libros recomendados` (17 px), `Metodología` (22 px), `Afiliación` (19-22 px). Además, en 5 fichas `Prueba Kindle Unlimited` (22 px) y en algunas fichas enlaces sueltos de título de libros relacionados (17-22 px). Causa probable: enlaces `display:inline` sin `min-height`/padding en la navegación y el pie compartidos (plantilla común, no la ficha). Arreglo probable: una regla CSS para `nav a, footer a` con `display:inline-block; min-height:24px` (o padding vertical). Requiere bump de versión de assets; no hecho aquí (diseño no aprobado).
2. **Enlace Amazon sin `tag=` visible (1 por ficha, 20/20):** `https://amzn.to/4zW6Yeu`. No es fallo: es el enlace corto al libro propio del autor (`editorial-facts.json`, "Las manecillas del recuerdo"), el `tag` va resuelto en el acortador. Los otros 6-7 enlaces Amazon por ficha llevan `tag=`.

## Límites (qué NO se comprobó)

- Portadas "no cargadas" detectadas solo en `bobadas` (5 imágenes con `src` vacío): son miniaturas de relacionados con carga diferida bajo el pliegue, no la portada principal; no se hizo scroll para forzarlas. Pendiente si se quiere descartar.
- El filtro de portadas por clase/alt incluye miniaturas de relacionados; la portada principal se tomó como la primera.
- Autor: comprobación de existencia de enlace/bloque, no de que el texto coincida con el autor correcto.
- Una sola pasada, sin red móvil limitada ni otros navegadores.
- Los títulos con caracteres acentuados salieron mal en el volcado de consola de Windows (codificación), no en la web.

## Pendientes

- Decidir con David la regla CSS de alturas de toque en cabecera/pie (afecta a todo el sitio).
