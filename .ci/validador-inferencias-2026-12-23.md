# Validador de frases inferidas y genéricas (plan D4, tarea 3), 23/12/2026

Origen: plan D4 de posicionamiento (PR #2727, `.ci/posicionamiento-d4-2026-12-23.md` en `docs/posicionamiento-rondas-gpt`).
Rama `feat/validador-inferencias`. Solo validador y auditoría: no se ha regenerado, retirado ni reescrito ningún texto.
Los procesos de fichas siguen desactivados.

## Cambios

- `scripts/reading-texts.py`:
  - `INFERENCIAS` (cinco tipos) y `inferencia(texto)`, que devuelve `(tipo, frase)` o None:
    - **título**: «el/su título identifica/sugiere/anuncia/apunta/sitúa/plantea…», «como/que anuncia el título»,
      «según/desde/por el título».
    - **subtítulo**: cualquier mención a «el subtítulo».
    - **formato**: «la tapa dura/blanda/cubierta rígida protege/permite/facilita/ofrece/aguanta…», «el formato/la
      versión Kindle permite/facilita…», «Kindle/el audiolibro permite…».
    - **consenso**: «los lectores destacan», «muchos opinan», «la crítica coincide», «ha sido elogiada»,
      «según muchos»…
    - **experiencia**: «tras leerlo», «nos ha parecido», «me gustó», «hemos leído», «en nuestra opinión»…
  - `validate_text` rechaza el bloque nuevo que cae, con el motivo para reparar (o dejar el módulo vacío).
  - Va en `validate_text` y **no** en `validate_block`, igual que `APERTURA_GASTADA` e `INTERCAMBIABLE`:
    `publishable_blocks` → `valid_blocks` → `validate_block` filtra lo publicado al generar la web, así que meterlo
    ahí retiraría de golpe los bloques de 8.458 fichas. El plan prohíbe esa retirada de golpe: la tarea 2 la hace por
    fases y con control. Un test vigila que `validate_block` no aplique la regla.
  - Subcomando `auditar-inferencias` (solo mide). `--como-web` cuenta solo los bloques que hoy se publican
    (`publishable_blocks`; tarda unos 8,5 min frente a los 12 s del modo normal).
  - `auditar_inferencias(registros)`: recuento por módulo y tipo, fichas afectadas, fichas que se quedarían sin
    bloques y un ejemplo por tipo.
- `tests/test_reading_texts.py`: dos tests nuevos.
  - Las tres frases reales del informe y los ejemplos de sus normas 2-4 se rechazan con el tipo correcto, y seis
    frases neutras pasan («ganó el título de liga», «está en tapa dura y en Kindle», «la crítica literaria del siglo
    XIX», «guardarlo tras terminarlo»…). `validate_text` rechaza el bloque, `validate_block` no.
  - La auditoría sobre registros sintéticos: cifras exactas y sin modificar la entrada.

## Auditoría del corpus (`data/reading-texts`, libros publicados, 23/12)

`python scripts/reading-texts.py auditar-inferencias`: **28.156 fichas con texto; 8.458 (30 %) tienen algún bloque que
cae; 43 se quedarían sin ninguno.**

| Módulo | Caen | Total | % |
|---|---:|---:|---:|
| para_quien | 4.252 | 28.156 | 15,1 |
| que_formato_elegir | 2.835 | 27.945 | 10,1 |
| lecturas_afines | 1.952 | 28.151 | 6,9 |
| temas_y_enfoque | 252 | 2.989 | 8,4 |
| esta_edicion | 104 | 1.073 | 9,7 |
| encaje_documentado | 101 | 2.329 | 4,3 |
| como_se_utiliza | 34 | 563 | 6,0 |
| contenido_y_uso | 32 | 452 | 7,1 |
| edad_y_formato | 9 | 75 | 12,0 |
| edad_y_sensibilidad | 0 | 49 | 0 |

Por tipo: título 5.526, formato 2.511, subtítulo 1.534, consenso 0, experiencia 0. Las más repetidas: «el título lo
identifica» 2.370, «el subtítulo» 1.534, «Kindle permite» 404, «Kindle ofrece» 374, «el título identifica» 366,
«desde el título» 335, «tapa blanda permite» 221, «que anuncia el título» 206, «tapa dura protege» 164.

Con `--como-web` (solo lo que hoy pasa `valid_blocks`, medido antes de quitar un falso positivo de «tras
terminarla»): 28.115 fichas, 8.408 con algún bloque que cae y 46 sin ninguno. El reparto por módulo es casi igual
(para_quien 4.250, que_formato_elegir 2.827, lecturas_afines 1.896).

Lectura: es un 30 % de las fichas, por debajo del 100 % que sugería el informe D4. El resto de los módulos de
metadatos no dice «el título» de forma explícita, aunque puede seguir sin aportar nada: eso lo mide la tarea 1
(evidencia) y la 4 (intercambiabilidad). No hay consensos ni primera persona en el corpus, porque `CLAIMS` y
`OPINION` ya los frenaban. La regla queda para lo nuevo.

## Verificaciones

- He revisado a mano las 45 frases más repetidas, con su contexto. Todas son inferencias del título o del formato
  menos «tras terminarla», que hablaba del lector y no de una lectura propia: la quité del patrón. «Kindle ofrece
  la alternativa electrónica» y «468 páginas en tapa blanda ofrece Legare Street Press» casan por la forma. Son
  genéricas, pero no inferidas: hay que tenerlas en cuenta si la tarea 2 usa este recuento para retirar bloques.
- `pytest tests/test_reading_texts.py tests/test_reading_textos_marcado_smoke.py tests/test_resumenes_propios.py`:
  87 passed. La primera vez dio un PermissionError en `%TEMP%\pytest-of-DP` (entorno, no código); con `--basetemp`
  propio pasó.
- Contratos de «antes de cada push»: 54 passed.
- `python scripts/puerta_previa.py`: verde, 37 contratos en local y 178 delegados a Actions.

## Pendiente

- CI de la PR: no la he esperado (la sigue el jefe).
- Tarea 2 del plan: retirar de la web los bloques que caen, por fases y con control, usando `inferencia()`.
- La auditoría no quita los títulos citados (no tiene payload), así que un título que contenga «subtítulo» o «el
  título sugiere» contaría de más. No he visto ningún caso en la revisión.
