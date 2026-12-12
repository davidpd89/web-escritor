# Enrutador bajo reservas — 12/12/2026

## Cambios

Tarea concreta de esta sesión: punto 1 del encadenado. Worktree propio `C:/GIT/web-escritor/.worktrees/proveedores-seguros-1212`, rama `codex/proveedores-seguros-1212`, desde `origin/main`. Leídos norma corta e informe previo; memoria sin consultar ni editar. Sin ChatGPT, navegación ni cambios en workflows.

Adaptación de #2155 (`96faecc3e604a19a15157763793a85878e378b04`): reclamación SQLite transaccional antes de red, aislamiento por conversación/turno, pausa 429 sin acortar otra ya observada, rechazo de ids reutilizados con distinto prompt. No se recuperan automáticamente trabajos en curso tras caídas; requieren revisión del resultado desconocido. El adaptador cancela turnos pendientes antes de devolver SinCupo y liberar libros.

`reading-texts.py run --proveedor enrutador` permite uso directo. `--respaldo-proveedores` activa respaldo solo tras fallo de la consulta principal; los rechazos del validador no lo disparan. Ambos son optativos. Se mantienen selección, validación y guardado existentes, con origen `enrutador-api` y estado separado para el nuevo proveedor. Cola en `<out>/.proveedores/cola.sqlite3`; los servicios que comparten salida comparten reservas.

El bucle renueva las reservas durante consulta/guardado, termina el hilo antes de liberarlas y vuelve a comprobar los candidatos bajo reserva para evitar consultar un libro guardado después de calcular la cola. También libera reservas si falla la preparación del payload o el guardado.

## Comprobado

- Primera versión: 50 pruebas dirigidas aprobadas, 36 ajenas deseleccionadas. Revisión remota detectó dos casos no cubiertos; no se solicitó fusión de esa versión.
- Versión corregida: 57 pruebas dirigidas aprobadas, 36 ajenas deseleccionadas: dos conexiones concurrentes, reinicio, turnos ajenos, rotación y 429, cancelación atómica, turnos privados antes de reclamar, metadatos estructurados, JSON malformado, diagnóstico saneado, flags, respaldo bajo reservas hasta guardar, liberación tras error, renovación sin hilo residual y selección desfasada. Incluye transporte → converse → validador real → guardado con payload del catálogo y origen correcto. Sin llamadas reales.
- `python tests/test_lecciones.py`: 47 lecciones y 7 ADR, aprobado. `git diff --check`: aprobado. Decisión: `docs/decisiones/0007-respaldo-textos-bajo-reserva.md`.
- Revisión local del flujo: la transacción termina antes de red, el respaldo conserva reservas y no mezcla respuestas parciales. Ningún cambio en datos o prompts; los cuerpos de errores HTTP no se registran.

## Fallos y límites

- Codex revisó `10c0deb3433` en [#2175](https://github.com/davidpd89/web-escritor/pull/2175): P1 por control mediante prosa de error y P2 por ventana reclamable entre aparcado y cancelación. Ambas reproducidas contra ese commit: **2 fallos antes** (`.local/repro_revision_proveedores.py`). Corrección por clase: Retry-After/RetryInfo estructurado con fallback explícito de 60 s; turnos privados y transición directa a cancelado dentro de la reclamación. Lección y ADR actualizados. Se siguió la skill local `causa-raiz`; sin ChatGPT por prohibición de la tarea.
- CodeRabbit añadió dos observaciones menores: JSON malformado interrumpía rotación y se perdía el diagnóstico del fallo principal. **3 fallos mínimos reproducidos antes**. Se validan estructuras Gemini/Ollama y uso OpenAI, convirtiéndolas en Fallo para continuar rotación. El respaldo conserva solo tipos de excepción y código HTTP, sin cuerpo ni mensaje arbitrario; las excepciones esperadas no generan diagnóstico adicional. Control en `tests/test_texto_proveedores_integracion.py`.
- gh/Python no disponibles dentro del aislamiento: ejecutados fuera mediante escalaciones autorizadas.
- Primera prueba pytest: permisos denegados en temporales del usuario. Resuelta usando `.local/pytest-proveedores-*` dentro del worktree. Un segundo intento necesitó crear antes `.local/`.
- Se lanzó el comprobador general `check-reading-data.py`; falló por portadas/páginas generadas ausentes en el checkout parcial. Se detuvo su árbol, sin repetirlo ni modificar artefactos. **No se presenta el contrato general como aprobado**. La CI de PR deberá verificar el árbol preparado; la prueba dirigida con validador real sí pasó.
- No se ha medido cupo diario, ni activado el tercer carril, ni actualizado/reiniciado Meta. Las cifras previas del informe de integración se aceptan sin repetirlas.

## Pendiente al abrir la PR

CI obligatoria, revisión remota y auto-merge. Después: comprobar si `bucle_meta.log` productivo tiene un lote guardado posterior a la fusión, sin conectar con Edge. El registro conocido por el informe previo está en `C:/GIT/wt-textos-meta/.local/reading-texts/bucle_meta.log`, fuera del directorio de trabajo autorizado para esta sesión: solo lectura si se verifica.

No se abrió Edge ni se tocaron 9224, 9240, 9261, 9263, 9265 o 9229. No se imprimieron ni copiaron claves. Los proveedores reales siguen sin activación nueva.

Continuar: «Lee norma-corta.md y este informe. Con la PR del enrutador fusionada y comprobada, realiza solo el punto 2: pasada real Groq/Gemini hasta su primer 429 diario, con reservas y sin tocar navegadores ni usar ChatGPT. Distingue límite diario de transitorio y tokens útiles de tokens consumidos».
