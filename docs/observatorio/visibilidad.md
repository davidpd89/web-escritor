# Visibilidad en buscadores e IA: qué se mide y cómo leerlo

El informe sale cada lunes en la issue con la etiqueta `visibilidad`. El histórico está en `visibilidad.json`, en la
rama de datos `catalogo-estado`. Lo hacen `scripts/visibilidad.py` y el workflow `gsc-sitemaps.yml`.

## Cinco hechos distintos que no se suman

| Hecho | Fuente | Qué demuestra | Qué no demuestra |
|---|---|---|---|
| Rastreo | Cloudflare, bots verificados | Un bot pidió páginas y qué respuesta recibió | Que las indexe, las cite o las recomiende |
| Indexación | Search Console, inspección de URL | El estado en Google de una muestra repartida por tipo | El total de páginas indexadas |
| Aparición | Search Console: Google Search (`web`) y sus funciones de IA generativa (`generativeAi`) | Impresiones y clics en Google | Nada sobre ChatGPT, Copilot, Claude o Perplexity |
| Cita | Bing AI Performance, exportado a mano | Veces que Copilot y las respuestas de Bing citaron una página | Clics |
| Visita | GoatCounter, por referente | Llegadas desde ChatGPT, Gemini, Copilot, Claude o Perplexity, y a qué página | El total: muchas aplicaciones no envían referente |

**Recomendación**: ninguna fuente oficial dice si un asistente recomienda un libro o la web. No se estima. El corpus
manual `data/ai-discoverability-benchmark.json` sirve para comprobarlo con preguntas fijas, y su resultado es una
observación puntual, no un indicador.

## Reglas para no engañarse

- Las semanas van de sábado a viernes y solo se guardan cerradas. Search Console se espera 3 días; las demás, 1.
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
| Acceso de los bots | El mismo workflow, con `robots_politica.py --produccion` | robots.txt servido y respuesta a cada user-agent |

Cada pasada rellena solo las semanas que falten o quedaran a medias; `recoger --rehacer` vuelve a medir las ya guardadas. La tarea se instala con `scripts/install-visibilidad-task.ps1` y su
registro queda en `%LOCALAPPDATA%\web-escritor\visibilidad\visibilidad.log`. Si una fuente deja de llegar, el informe
lo dice en «Qué mirar esta semana».

Rellenar semanas antiguas de Search Console: `gh workflow run gsc-sitemaps.yml -f enviar=false -f semanas=30`.

## Importar las citas de Bing

Bing no documenta una API para AI Performance. En Bing Webmaster Tools, abrir **AI Performance**, elegir el periodo,
exportar el CSV y ejecutar:

```
python scripts/visibilidad.py importar-bing citas.csv --desde 2026-12-01 --hasta 2026-12-28
```

De las consultas solo se guardan los totales, nunca los textos. Un CSV con columnas desconocidas se rechaza. El
importador se ha probado con ficheros sintéticos, todavía no con una exportación real.

## Documentación oficial

- [Search Analytics: query](https://developers.google.com/webmaster-tools/v1/searchanalytics/query)
- [URL Inspection API](https://developers.google.com/webmaster-tools/v1/urlInspection.index/inspect)
- [Cloudflare GraphQL Analytics](https://developers.cloudflare.com/analytics/graphql-api/)
- [Cloudflare: bots verificados](https://developers.cloudflare.com/bots/concepts/bot/verified-bots/)
- [Bing Webmaster API](https://learn.microsoft.com/en-us/bingwebmaster/)
- [Rastreadores de OpenAI](https://developers.openai.com/api/docs/bots)
- [GoatCounter API](https://www.goatcounter.com/help/api)
