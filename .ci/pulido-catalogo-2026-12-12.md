# Pulido final del catálogo — 12/12/2026

Worktree propio: `C:/GIT/web-escritor/.worktrees/ia-pulido`, creado con el script de origin/main; rama inicial `fix/catalogo-pulido`. Base inicial actualizada a `03846142930`. No se modifican workflows. Una PR de este encargo abierta como máximo.

## Referencias observadas en Edge temporal, puerto 9277, sin extensiones

- [PRH próximos](https://www.penguinrandomhouse.com/books/all-coming-soon/) y [novedades](https://www.penguinrandomhouse.com/books/list/new-releases/): HTTP 200. Barra de estado/géneros bajo cabecera, contador sobre portadas. Aprovechamos ubicación del selector sobre los libros; descartamos cabecera grande y portadas de alturas distintas.
- [Bookshop paperback](https://bookshop.org/lists/new-books-in-paperback/): HTTP 403, verificación de seguridad. No hemos podido comprobar tarjetas ni alineación de pies.
- [Casa del Libro próximos](https://www.casadellibro.com/proximos-lanzamientos-en-libros): HTTP 403 Access Denied. No se extraen decisiones visuales de esta página.
- [Waterstones Cecelia Ahern](https://www.waterstones.com/booklist/501640/books-by-cecelia-ahern): HTTP 403/CAPTCHA. Botones sin comprobar; no se intenta eludir el bloqueo.
- [Open Library](https://openlibrary.org/): HTTP 200. Enlaces azules subrayados, selección con fondo azul pálido y borde azul, botones azules. Aprovechamos señales interactivas; descartamos distribución y grandes fondos.
- [PRH ficha 679154, The Bookshop](https://www.penguinrandomhouse.com/books/679154/): HTTP 200. Formatos en filas desplegables con separadores, precio junto al formato, distribuidores contorneados. Relacionados en fila horizontal con cuatro portadas y flechas circulares; nombres accesibles «previous/next slide» e intervalo visible. Aprovechamos filas, asociación precio/formato y desplazamiento de relacionados. No copiamos naranja, etiquetas negras ni plegado obligatorio.
- Evidencia: [capturas y estados HTTP](pulido-referencias/resultados.json), [selector PRH](pulido-referencias/prh-proximos.png), [Open Library](pulido-referencias/openlibrary.png), [ficha PRH](pulido-referencias/prh-ficha.png), [relacionados PRH](pulido-referencias/prh-relacionados.png). Se cerró el contexto Edge tras cada inspección.

## 1. Tarjetas

- Cambio: portada sin encogimiento; el margen automático pasa al inicio de los formatos, de modo que formatos y botones forman un pie continuo. Cuatro filas de 36 px en escritorio y 44 px en móvil, precios a la derecha, separadores finos y descuentos sin etiqueta de color. Datos, descuentos, enlaces y atributos de afiliación intactos.
- CSS `reading-catalogue.css`: versión 80 → 81 y hashes actualizados con el script del repositorio.
- Navegador real con builder y datos reales (24.135 libros, 96 tarjetas iniciales), a 1440 y 390 px: sin desbordamiento ni errores JS; cuatro formatos, alturas iguales, afiliación conservada y pies alineados. «El Último Pago» y «Cada noche te escribo»: 12 px de margen inferior.
- [Antes](pulido-capturas/01-antes/resultados.json) / [después](pulido-capturas/01-despues/resultados.json); capturas de ambos libros y catálogo en esas carpetas. Se usa la reescritura oficial de portadas externas del despliegue. Los primeros ensayos sin esa reescritura mostraban imágenes ausentes; se corrigió la preparación local.
- Python: 15 pruebas aprobadas (formatos y diseño aprobado). Otras 6 pruebas de `test_reading_affiliate_card_ux.py` terminaron en error de preparación: `isbn-9788466396080: portada local inexistente`, al validar todos los datos en un checkout que excluye portadas. No se cuentan como aprobadas. La navegación afiliada se comprobó en navegador sobre las tarjetas de los casos.
- [PR #2144](https://github.com/davidpd89/web-escritor/pull/2144), auto-merge activado. Codex Review completado sin hallazgos; CodeRabbit sin cuota. Checks obligatorios todavía en cola (incluidos los previos), fusión pendiente.

## 2. Selector dentro de la barra

- Las cuatro vistas se trasladan al encabezado de resultados junto al contador y a «Más recientes», como control segmentado. En móvil ocupan una fila y contador/orden comparten la siguiente. Altura de 44 px, sin recortes.
- Enlaces conservados: `#`, `#estado=novedades`, `#estado=proximos`, `#estado=todos`; título, descripción, canonical y H1 intactos. Se conserva el grupo de resumen/canales.
- [Antes](pulido-capturas/02-antes/resultados.json) / [después](pulido-capturas/02-despues/resultados.json): Edge 1440/390 px, cero desbordamientos/errores JS, Enter activa las cuatro vistas y conserva foco. HTML: 580.268 bytes en ambos estados.
- Seis contratos del diseño aprobado pasan. CSS 81 → 82, hashes actualizados. PR todavía sin abrir para respetar una abierta a la vez.

## Continuación

## 3. Acentos interactivos

- Se reutilizan `--color-accent` (#0075b8), `--color-accent-hover` (#004f73) y `--dp-sky` (#e3f1f6); separadores #e5e7eb. Selección, borde de chips/casillas, subrayados y foco azules; sin nuevos fondos grandes. Los textos «Buscar» recuperan contraste suficiente.
- Navegador 1440/390 px: filtros reales y teclado; selección/chips 7,68:1, texto sin precio 7,44:1, casillas 4,96:1. Cero desbordamientos/errores JS. [Antes](pulido-capturas/03-antes/resultados.json) / [después](pulido-capturas/03-despues/resultados.json).
- CSS 82 → 84 (83 fue versión local intermedia). PR sin abrir hasta fusionar las anteriores.

## Consulta de afiliación (sin implementación)

## 4. Botones

- «Ver ficha» contorneado azul; compra con fondo azul oscuro del sitio. Radio 6 px, altura comprobada 40 px escritorio y 44 px móvil. El botón de compra de la ficha usa también azul.
- [Antes](pulido-capturas/04-antes/resultados.json) / [después](pulido-capturas/04-despues/resultados.json): Edge 1440/390 px, dimensiones/colores medidos; clic real en «Ver ficha» abre la ficha correcta en otra pestaña. URL Amazon, tag y `rel="sponsored nofollow noopener noreferrer"` idénticos al antes. Cero errores JS/desbordamientos. Capturas de ficha incluidas.
- CSS 84 → 85, hashes actualizados. PR local pendiente de turno.

## 9. Consulta de afiliación (sin implementación)

## 5. Relacionados en la ficha

- Lista HTML desplazable con scroll-snap; seis enlaces y ranking intactos. Flechas con nombre accesible y `aria-controls`, estado desactivado en extremos; Home/End y flechas sobre la lista. Respeta movimiento reducido. No se añade carrusel al catálogo.
- [Antes](pulido-capturas/05-antes/resultados.json) / [después](pulido-capturas/05-despues/resultados.json): Edge 1440/390 px; clic, teclado, extremos y seis destinos idénticos. Con ejecución de JavaScript desactivada, los seis libros siguen en HTML y el desplazamiento horizontal nativo funciona; controles JS ocultos. Capturas con y sin JS.
- Dos contratos dirigidos de relacionados pasan; sintaxis JS válida. CSS 85 → 86; JS 76 → 77; hashes actualizados. PR local pendiente de turno.
- Fallos de preparación corregidos: resolución de recursos del builder antiguo y una ejecución de pruebas solapada; los resultados enlazados son de la ejecución final secuencial aprobada.

## 9. Consulta de afiliación (sin implementación)

- Instant respondió inicialmente que el tag habitual serviría para Kindle Unlimited/Audible, pero en la segunda ronda retiró la confirmación de Audible y los importes: [respuesta corregida](pulido-gpt-fuentes-respuesta.txt).
- Verificación directa de los enlaces oficiales facilitados: [promoción KU](https://afiliados.amazon.es/promotion/kindleunlimited) y [Audible](https://afiliados.amazon.es/promotion/audible) no exponen condiciones sin sesión; [tabla de recompensas](https://afiliados.amazon.es/help/operating/promotions?ld=AZXXSOADirect) devuelve «UK Bounties», incluso con ese parámetro. No valida las condiciones españolas ni los importes iniciales.
- Conclusión comprobada: no hay evidencia suficiente para dar por válida una recompensa española con un enlace ordinario de libro. Compatibilidad del tag y plantillas promocionales de la cuenta pendientes de verificar dentro de Central de Afiliados España. No se implementa ni se promete comisión.

Orden restante autorizado: 2 selector dentro de barra; 3 acentos interactivos; 4 botones; 5 carrusel solo en fichas; 6 ensayo medido de cargar más, conservar enlaces. Después 7 enlace a Autores filtrado, 8 decidir rama de wt-textos-meta sin borrar .local, 9 respuesta GPT sobre afiliación sin implementar.

Consulta GPT Instant iniciada en puerto 9263: [conversación](https://chatgpt.com/c/6b1ceb05-17ec-83eb-a3f6-39ccbbdd091c), [respuesta](pulido-gpt-respuesta.txt). Afirmaciones de afiliación pendientes de verificación con fuentes oficiales; no se han usado para cambiar código.

Procesos temporales: los scripts de navegador cierran Edge y el servidor local con `finally`. No se tocan los navegadores del usuario ni los puertos reservados.
