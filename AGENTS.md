# Preferencias de trabajo

- Trabajar por tareas concretas y completar las comprobaciones necesarias; evitar auditorías, relecturas y relanzamientos duplicados sin cambios ni motivos nuevos.
- Al terminar cada tarea, cerrar los procesos temporales locales creados por el agente que ya no sean necesarios. Conservar los servicios del usuario y las ejecuciones remotas autorizadas, indicando qué sigue activo.
- Guardar un informe breve de continuidad en `.ci/` con fecha, cambios, verificaciones, fallos, pendientes y enlaces relevantes. No incluir secretos.
- Terminar con un resumen conciso, el enlace al informe y un prompt breve para continuar en un chat nuevo sin copiar el historial completo.
- Distinguir siempre lo comprobado de lo pendiente; una ejecución lanzada no equivale a una prueba aprobada.
- Preferir scripts y resultados resumidos para trabajo repetitivo. Mostrar solo los registros necesarios para diagnosticar fallos.
- En Windows (Git Bash) no escribir ficheros con heredoc (`<<EOF`) ni `sed` si el texto lleva barras invertidas: el
  shell las colapsa o reinterpreta (`\n`, `\d`, rutas `C:\`) y el fichero sale corrupto sin aviso. Usar la
  herramienta de edición del agente, o un script que lea el texto de un fichero ya escrito. En Claude Code lo
  bloquea un hook de usuario (`~/.claude/hooks/heredoc_barras.py`).

## Método

- Decisiones de arquitectura en `docs/decisiones/` (ADR); lecciones con su control en `config/lecciones/<id>.json`.
  Ante un fallo: skill `causa-raiz`; ante un cambio de arquitectura: `cambio-arquitectura`; lotes: `integrar-lote`.
- En Claude Code, `.claude/settings.json` carga el estado al empezar (`scripts/agente/inicio.py`) y bloquea las
  órdenes con lección registrada (`scripts/agente/guarda.py`). PR vetadas: `config/agente.json`.

## Review guidelines

- Cambios en la carga nocturna de libros (`scripts/refresh-reading-catalogue.py`, `scripts/reading_*`,
  `scripts/materializar*`, `scripts/git_estado.py`, `scripts/check-reading-data.py`,
  `.github/workflows/reading-*`): tratar como P1 cualquier camino en el que un solo libro defectuoso tumbe el
  lote entero, se pierda el punto de control `automation/reading-datos-*` o se publique dos veces.
- Toda comprobación de datos que corra en la CI de la PR debe tener su contrato previo a la PR
  (`tests/test_*_smoke.py`) que nombre los ids de los libros afectados. Señalar las que falten.
- Preferir correcciones por clase de fallo; señalar parches para un libro o una fecha concretos.
- Señalar lecturas de logs o textos de error como mecanismo de control: son frágiles.
- Seguir la skill `.claude/skills/revisar-carga/SKILL.md` antes de fusionar.

## Mientras corre la carga nocturna de libros

- Fusionar no espera a la carga. Desde el corte del HTML (#1934, ADR 0002) lo generado no va en git y la PR de
  datos solo toca `data/`: un avance de main ya no la deja desfasada (`main_cambio_entradas` devuelve `[]`). La
  regla anterior (mirar si había carga antes de cada fusión, 23/11; el script se quitó el 08/12) frenaba todas las PR sin evitar nada.
- Fusionar en cuanto lo obligatorio del ruleset esté verde: `python scripts/esperar_requeridos.py <PR> --fusionar`.
  Un check no obligatorio en rojo se arregla después en main, sin retener la PR (07/12: #1934 esperó horas a ellos).
- Ante el primer rojo, buscar la clase entera antes de subir: el mismo patrón en todos los workflows y tests, con
  un contrato que lo impida (`tests/test_navegador_tras_materializar.py` es el ejemplo).
- Una PR de datos atascada o en conflicto no se parchea a mano: se lanza la carga (`gh workflow run reading-catalogue-sync.yml --ref main`), que traslada sus datos al main actual sin consultar de nuevo las fuentes. Regenerar fichas a mano dejó Pagefind desactualizado y el gate en rojo (#1540).
