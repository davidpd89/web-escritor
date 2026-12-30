# Visibilidad en buscadores e IA: qué se mide y cómo leerlo

El informe sale cada lunes en la issue con la etiqueta `visibilidad`. El histórico está en `visibilidad.json`, en la
rama de datos `catalogo-estado`. Lo hacen `scripts/visibilidad.py` y el workflow `gsc-sitemaps.yml`.

## Cinco hechos distintos que no se suman

| Hecho | Fuente | Qué demuestra | Qué no demuestra |
|---|---|---|---|
| Rastreo | Cloudflare, bots verificados | Un bot pidió páginas y qué respuesta recibió | Que las indexe, las cite o las recomiende |
| Indexación | Search Console, inspección de URL | El estado en Google de una muestra repartida por tipo | El total de páginas indexadas |
| Aparición | Search Console: Google Search (`web`) y sus funciones de IA generativa (`generativeAi`) | Impresiones y clics en Google | Nada sobre ChatGPT, Copilot, Claude o Perplexity |
| Aparición | Bing Webmaster API | Impresiones, clics y páginas en el índice de Bing | Qué parte viene de Copilot |
| Cita | Bing AI Performance, descargado de la web | Veces que Copilot y las respuestas de Bing citaron una página | Clics |
| Visita | GoatCounter, por referente | Llegadas desde ChatGPT, Gemini, Copilot, Claude o Perplexity, y a qué página | El total: muchas aplicaciones no envían referente |

**Recomendación**: ninguna fuente oficial dice si un asistente recomienda un libro o la web. No se estima. El corpus
manual `data/ai-discoverability-benchmark.json` sirve para comprobarlo con preguntas fijas, y su resultado es una
observación puntual, no un indicador.

## Reglas para no engañarse

- Las semanas van de sábado a viernes y solo se guardan cerradas. Search Console se espera 3 días; Bing, 2;
  las demás, 1.
- Cada fuente corta el día en su zona: Search Console en la del Pacífico, Cloudflare en UTC y GoatCounter en la de su
  configuración (Madrid). Se comparan semanas de una misma fuente, no días entre fuentes.
- Los datos de IA de Search Console empiezan el 18/05/2026 y no incluyen posición.
- Search Console no devuelve todas las filas por página. El informe da la cobertura del reparto por tipo.
- Cloudflare guarda unos 31 días y muestrea las semanas antiguas. El informe avisa si el muestreo es alto.
- «Verificado» lo decide Cloudflare. PerplexityBot llega sin verificar, así que se cuenta aparte.
- Un porcentaje con menos base de la mínima sale como «poca base». Los avisos de caída necesitan 4 semanas previas.
- Una subida o bajada no demuestra su causa.

## Quién recoge cada cosa

| Fuente | Dónde se ejecuta | Por qué |
|---|---|---|
| Search Console | `gsc-sitemaps.yml`, lunes 5:17 UTC | La credencial `GSC_SA_JSON` ya está ahí |
| Cloudflare y GoatCounter | Tarea de Windows `WEB_Visibilidad`, cada 12 horas | Sus credenciales viven en el equipo |
| Bing | La misma tarea, con la clave `BING_WEBMASTER_API_KEY` de `.env.local` | La clave vive en el equipo |
| Citas de Copilot | La misma tarea, con `scripts/bing_web.py` | Necesita la sesión iniciada en el Edge 9221 |
| Acceso de los bots | El mismo workflow, con `robots_politica.py --produccion` | robots.txt servido y respuesta a cada user-agent |

Cada pasada rellena solo las semanas que falten o quedaran a medias; `recoger --rehacer` vuelve a medir las ya guardadas. La tarea se instala con `scripts/install-visibilidad-task.ps1` y su
registro queda en `%LOCALAPPDATA%\web-escritor\visibilidad\visibilidad.log`. Si una fuente deja de llegar, el informe
lo dice en «Qué mirar esta semana».

Rellenar semanas antiguas de Search Console: `gh workflow run gsc-sitemaps.yml -f enviar=false -f semanas=30`.

## De la señal al arreglo

Nadie tiene que acordarse de leer el informe. `scripts/visibilidad_encargos.py` abre una issue por problema (etiqueta
`visibilidad-encargo`) y la sigue hasta cerrarla:

1. **Lunes, en `gsc-sitemaps.yml`** (`sincronizar`): abre las nuevas, pone al día las abiertas, cierra las que se han
   arreglado solas y mide el efecto de lo ya hecho. Añade al informe la lista de encargos.
2. **Cada 12 horas, en `WEB_Visibilidad`** (`encolar`): deja a la cola de trabajadores un solo encargo, el más grave.
3. **El trabajador** investiga, arregla y deja constancia con `registrar`: una PR, una acción sin PR, «sin causa que
   arreglar» con su evidencia, o una propuesta para David si es un cambio de diseño visible.
4. **Semanas después** se compara con el valor anterior, solo con semanas completas posteriores a la fusión. Si no llega
   al objetivo se reabre con lo intentado; a la tercera acción sin éxito se cierra como agotada.

Lo que aprende: cada encargo lleva lo ya probado con ese problema y su resultado; lo que no tenía causa se calla 8
semanas (16 y hasta 26 si se repite), salvo que empeore un 25 %; y cada 6 cierres se encarga revisar los umbrales.

| Para | Qué hacer |
|---|---|
| Aprobar o rechazar una propuesta de diseño | Quitar la etiqueta `diseño-david` (sigue) o cerrar la issue (no se hace) |
| Que deje de insistir con algo | Cerrar su issue a mano: cuenta como «sin causa» |
| Que vuelva a intentarlo | Reabrir la issue |

Si tres encargos seguidos mueren sin registrar nada, el caso queda «atascado» y avisa a la bandeja. `config/pulso.json`
vigila que la tarea y el workflow sigan corriendo.

## Las citas de Copilot

Bing no documenta una API para AI Performance. `scripts/bing_web.py` abre el Edge del puerto 9221, descarga los CSV
por día y por página, guarda las semanas completas y cierra el navegador. Solo lo abre si falta la última semana
cerrada. Cada descarga cubre tres meses, así que una semana perdida se recupera en la siguiente.

- **Sesión caducada**: envía un aviso por ntfy (uno al día como mucho), deja la pestaña abierta y espera unos minutos.
  Si nadie entra, lo intenta en la pasada siguiente.
- **Bing cambia la página o el CSV**: no guarda nada y el informe dice que faltan datos de `copilot`. Mientras se
  arregla, se pueden descargar a mano los dos CSV: `python scripts/visibilidad.py importar-bing por-dia.csv por-pagina.csv`.
- La lista de consultas no se descarga.

De la API de Bing no se usa `GetPageStats`: agrupa por fechas sin documentar y solo explica una parte de las
impresiones (175 de 444 en la semana del 19/12/2026).

Rellenar semanas antiguas de Bing: `python scripts/visibilidad.py recoger --fuentes bing --semanas 28`.

## Documentación oficial

- [Search Analytics: query](https://developers.google.com/webmaster-tools/v1/searchanalytics/query)
- [URL Inspection API](https://developers.google.com/webmaster-tools/v1/urlInspection.index/inspect)
- [Cloudflare GraphQL Analytics](https://developers.cloudflare.com/analytics/graphql-api/)
- [Cloudflare: bots verificados](https://developers.cloudflare.com/bots/concepts/bot/verified-bots/)
- [Bing Webmaster API](https://learn.microsoft.com/en-us/bingwebmaster/)
- [Rastreadores de OpenAI](https://developers.openai.com/api/docs/bots)
- [GoatCounter API](https://www.goatcounter.com/help/api)
