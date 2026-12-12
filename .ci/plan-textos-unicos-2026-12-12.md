# Plan: fichas de libro y autor con contenido propio y sin duplicado (12/12/2026)

Medido con datos del repo (origen/main del 12/12). Script: `scripts/textos_casi_duplicados.py` (nuevo, informativo).
ChatGPT no usado (bloqueado). Sin búsquedas web: la parte 2 es de conocimiento propio, sin verificar en línea.

## 1. Cifras

**Libros publicados: 24.135** (88 en borrador aparte).

| Qué tiene la ficha | Fichas | % |
|---|---|---|
| Sinopsis propia (`resumen_propio`) | 1 | 0,004 |
| Solo sinopsis editorial copiada (`extracto_editorial`) | 4.858 | 20,1 |
| Ninguna sinopsis | 19.276 | 79,9 |

Los bloques propios (`data/reading-texts`, 12.062 ficheros, 40.249 bloques, 2-6 por ficha; 11.991 fichas publicadas con texto = 49,7 %, 12.144 sin):
- Origen: chatgpt-web 10.269, meta-web 1.660, Groq 91, Gemini 24, Perplexity 18.
- Son bloques de encaje (para_quién, formato, lecturas afines), no una sinopsis: no sustituyen a la sinopsis.
- Fichas sin texto propio **y** sin sinopsis: **12.106** (las más débiles). Con texto y sinopsis editorial: 4.821.

**Duplicado** (shingles de 5 palabras, Jaccard ≥ 0,5):
- Sinopsis editorial: 93 parejas, 109 fichas (ediciones de la misma obra); 16 grupos idénticos (32 fichas).
- Bloques propios: casi limpios: para_quién 0, que_formato_elegir 2 parejas, lecturas_afines 1. Repetición exacta de bloques: 0 de 40.249.
- Pero lo copiado de editorial es duplicado externo (misma sinopsis que Amazon/editorial): ese riesgo no lo mide un detector interno.

**Autores:** 3.513 con ficha (todas con `descripcion`, sin descripciones repetidas); foto 501 (14,3 %); biografía breve 492; texto propio largo (`reading-author-texts`) 725 (20,6 %).
- Autores distintos en libros: 21.782. Sin ficha: ~18.280 (cifra por slug normalizado; incluye ilustradores/traductores y variantes de nombre, hay que depurarla antes de usarla como objetivo).
- Autores con ≥ 3 libros: 1.452; sin texto propio 1.027, sin foto 1.155. Es el primer objetivo razonable.

**noindex:** no encontré en el generador de fichas una regla que ponga noindex a libros/autores flojos (solo en la redirección de género vacío). No comprobado en el sitio desplegado.

## 2. Técnicas y repos (sin verificar en línea)

- Plantilla + datos propios: ya es lo que hacen los bloques actuales (título, formato, páginas, categorías). Alto cobertura, riesgo de «granja de plantillas»; con bloques de 2-6 por ficha y 0 repetidos va bien.
- Deduplicación: `datasketch` (MinHash/LSH), `text-dedup`, `datatrove`. A 24 mil textos no compensa: el índice invertido exacto de `textos_casi_duplicados.py` tarda ~12 s sin dependencias. MinHash solo si se pasa de ~500 mil textos.
- Parafraseo con modelo de una sinopsis editorial: reduce el duplicado literal, pero sigue siendo obra derivada con los mismos hechos; calidad media y derechos dudosos. Es opción de último recurso, nunca sobre el texto íntegro.
- Sinopsis propia sin copiar: solo cabe a partir de datos bibliográficos reales (categorías, serie, época, formato, premios, relación con otros libros). Si la única fuente es el título, no hay contenido que añadir; inventarlo es riesgo de falsedad.

**Comparación de canales** (cifras de producción reales solo para Meta):
- `bucle_meta` (Meta AI, Edge 9265): ~1.000 textos/día (1.048 el 10/12). 12.539 ficheros guardados en la carpeta de salida. Coste cero de cuota, depende de sesión y Edge. Es el canal base.
- Gemini/Groq: 24 y 91 textos en el repo; volumen demostrado bajo. Cuotas no consultadas (`.env.local` no se abrió).
- ChatGPT web: 10.269 textos, hoy bloqueado.

## 3. Plan con cifras

1. **Medir y proteger (hecho en este PR):** `textos_casi_duplicados.py` en informe; luego, si David quiere, gate en CI (descongelada el 18/12) con umbral 0,8.
2. **Duplicados ya existentes:** revisar las 16 grupos idénticos y 93 parejas de sinopsis editorial (≈110 fichas): fusionar en una ficha de obra o escribir texto propio. Tiempo: 1 día.
3. **Sinopsis para 12.106 fichas sin nada:** bloque nuevo `sinopsis_propia` generado desde datos bibliográficos (categoría, serie, año, páginas, editorial, relaciones) por Meta; a ~1.000/día son ~12 días. Calidad: revisar muestra de 200 con el detector y una lectura. Riesgo: contenido genérico; mitigar exigiendo ≥ 2 datos propios por texto y rechazando con el detector.
4. **Extractos editoriales (4.858):** sustituir por texto propio; ~5 días a mismo ritmo. Dejar el extracto como cita corta con fuente.
5. **Autores:** primero los 1.027 con ≥ 3 libros sin texto (~1 día de bucle) y fotos con licencia abierta (Wikidata/Commons: 1.155 sin foto en ese grupo; el cuello es la licencia, no el tiempo).
6. **noindex:** decidir regla solo después de 3: noindex temporal para ficha sin texto propio ni sinopsis hasta que se rellene; hoy no se aplica.

Total estimado: ~20 días de bucle continuo para cobertura completa de libros; cobertura de la meta «TODAS» depende de la cuota/sesión de Meta (no probado más allá de 1.000/día).

## Verificado / pendiente
- Verificado: cifras (script local), 7 tests nuevos pasan.
- No verificado: repos externos y cuotas Gemini/Groq; noindex en producción; recuento de autores sin ficha depurado.
