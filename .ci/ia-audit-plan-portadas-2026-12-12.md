# Plan de migración de portadas provisionales al diseño crema A

## 1. Alcance y decisión
Inventario local a 12/12/2026: 24.223 libros, 2.029 portadas provisionales, 2.027 publicadas y 1.937 provisionales con imagen principal registrada en alguno de los dos almacenes. Son candidatos potenciales, no portadas pendientes de regeneración confirmadas. No se han comparado las imágenes ni determinado cuántas utilizan ya el diseño crema.

Por decisión del usuario y debido al volumen, dejar únicamente el plan documentado en .ci. No ejecutar la regeneración.

## 2. Componente compartido
- Centralizar el renderizado, la elegibilidad y el versionado en scripts/portada_provisional.py, que contiene el diseño crema A aprobado.
- Mantener la exclusión de portada_sustituida mediante es_provisional.
- Conservar la delegación de reading_ttl_source.typographic_cover en el renderizador compartido.
- Localizar el componente responsable de las portadas web antes de implementar. portada_web.py no existe en este checkout; no inventar un sustituto ni una ruta de descarga.
- Mantener la coherencia de Telegram y OG, que consumen portada_local mediante reading_cover_store. Telegram utiliza reading_telegram.cover_url.

## 3. Ejecución futura por lotes
1. Identificar las portadas elegibles y distinguir las que ya utilizan el diseño aprobado.
2. Definir nombres versionados compatibles con el manifiesto y conservar los objetos anteriores. Cada URL del almacén es inmutable.
3. Preparar un lote piloto pequeño con imágenes principales y miniaturas.
4. Publicar primero los nuevos objetos y comprobar respuesta HTTP satisfactoria y coincidencia SHA-256.
5. Abrir después la PR de datos y manifiesto, únicamente con referencias verificadas.
6. Validar el consumo desde web, Telegram y OG antes de continuar con los siguientes lotes.
7. Registrar un checkpoint por lote con identificadores, referencias anteriores y nuevas, hashes y estado de validación.
8. Ante un fallo, detener la migración y restaurar las referencias anteriores de datos y manifiesto. Conservar los objetos originales para permitir el rollback.

## 4. Condiciones de cierre
No modificar workflows ni realizar descargas fuera del punto autorizado. No prometer la actualización de cachés de mensajes antiguos de Telegram. El número definitivo de portadas que necesitan regeneración queda pendiente de comprobación. Plan no ejecutado.

Repositorio de referencia: https://github.com/davidpd89/web-escritor
