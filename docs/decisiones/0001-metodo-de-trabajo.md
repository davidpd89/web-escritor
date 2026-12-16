# 0001 — Método de trabajo del agente: lecciones como barreras, no como notas

Estado: Aceptada
Fecha: 2026-12-07

## Contexto

Casi todo el trabajo del repo lo hace un agente (Claude Code) por sesiones. Entre sesiones solo sobrevive lo que
está en ficheros. Síntomas repetidos hasta diciembre de 2026:

- arreglar el caso y no la clase de fallo;
- repetir errores ya resueltos (fusionar durante la carga, PR en borrador que no se fusiona, ensayo dry_run que
  bloquea todas las PR, marcadores de salto de CI);
- lotes de PR que chocan (una regenera requirements y pierde la dependencia que añadió otra);
- listas mantenidas a mano que se desfasan del ruleset de GitHub;
- skills que siguen mandando lo que ya se descartó (revisar-carga pedía local-ci.py y un ensayo dry_run).

David pide un método que se cumpla solo: «no quiero que seas un bebé siempre aprendiendo todo por primera vez».

## Alternativas

1. **Más notas (memoria, AGENTS.md, PENDIENTES).** Coste nulo; es lo que había y no impidió repetir los fallos:
   dependen de que el agente las lea y se acuerde.
2. **Agentes supervisores / revisión obligatoria por GPT en cada cambio.** Caro, lento, y el supervisor tiene el
   mismo problema de memoria.
3. **Lecciones convertidas en controles automáticos** (tests, hooks de Claude Code, checks de CI), con un registro
   que dice qué lección tiene control y cuál no. Es el patrón de «golden rules as linters», los hooks
   PreToolUse/SessionStart de Claude Code y las skills tipo Superpowers (depurar con método, verificar antes de dar
   por terminado).

## Decisión

Opción 3, mínima:

- `config/lecciones/<id>.json`: registro de lecciones (id, clase, invariante, control, adr, estado). Una lección solo está
  **automatica** si un control que existe en el repo detecta que se repite; si no, **revision-manual**.
- `tests/test_lecciones.py`: valida el registro (los controles existen), los ADR (secciones de la plantilla) y que
  AGENTS.md, CLAUDE.md y las skills no contengan instrucciones prohibidas.
- `.claude/settings.json`:
  - **SessionStart** → `scripts/agente/inicio.py`: estado de la carga, ADR vigentes, lecciones sin control,
    pendientes y skills;
  - **PreToolUse** (Bash y PowerShell) → `scripts/agente/guarda.py`: bloquea con código 2 y el motivo las órdenes con
    lección registrada (fusionar durante la carga o una PR vetada, PR en borrador, gh pr ready, ensayo dry_run de la
    carga, saltar hooks, push forzado a main, marcadores de salto de CI).
- Skills `causa-raiz`, `cambio-arquitectura` e `integrar-lote` en `.claude/skills/`.
- ADR en `docs/decisiones/` solo para arquitectura (CI, despliegue, carga, datos, método), con rondas GPT (High y
  búsqueda web) y fuentes.
- Plantilla de PR con causa, ADR, evidencia y lección.

## Motivo

Un hook o un test no olvida. El registro hace visible qué lecciones siguen dependiendo de la memoria: el arranque
de cada sesión las enseña hasta que tengan control.

## Consecuencias

- Cada arreglo de una clase de fallo termina con su control y su entrada en el registro. Si no hay forma
  razonable de automatizarlo, la entrada queda en revision-manual con una nota de qué falta.
- El guardián se equivoca a favor de dejar pasar: un error interno no bloquea.
- No se hace:
  - un ADR por arreglo trivial;
  - una ronda GPT obligatoria por cambio;
  - agentes supervisores;
  - paneles;
  - listas a mano de lo que da la API.
- No hay puerta de CI que exija ADR al tocar workflows: obligaría a escribir ADR triviales. Lo cubre la skill
  cambio-arquitectura. Si se repite un cambio de arquitectura sin ADR, se registra la lección y se reconsidera.
- Merge queue: la nativa de GitHub es solo para organizaciones y el traslado se descartó el 03/12. Mergify se evaluó el
  07/12 y se descarta por ahora: su cola en serie repetiría ~30 jobs por PR y duplica la congelación. La fusión
  automática es el auto-merge nativo (congelar_main lo guarda y lo restaura con `congelada-con-auto-merge`), y la
  puerta exige SonarCloud sin suspender (`scripts/sonar_puerta.py`) para que el auto-merge no fusione PR UNSTABLE.
  Los lotes siguen la skill integrar-lote.
- Métricas (tasa de fallo de cambio, tiempo con main rojo, reintentos, minutos): siguen en
  `scripts/consumo_actions.py` y se ampliarán ahí, sin servicio nuevo.

## Control automático

`tests/test_lecciones.py` y `tests/test_agente_guarda.py` (corren con el resto de contratos en
run-python-contracts.sh).

## Fuentes

- Hooks de Claude Code (SessionStart, PreToolUse con salida 2): https://docs.claude.com/en/docs/claude-code/hooks
- Skills de Claude Code: https://docs.claude.com/en/docs/claude-code/skills
- MADR: https://adr.github.io/madr/
- obra/superpowers (systematic-debugging, verification-before-completion, writing-plans): https://github.com/obra/superpowers
- Ronda GPT A del 07/12/2026 (High y búsqueda web), resumida en .ci/ del día.
