# 0013 — La puerta de la PR corre solo los contratos que su diff puede romper

Estado: Aceptada
Fecha: 2026-12-23

## Contexto

La puerta obligatoria (Required merge gate) corría los ~1.020 contratos Python en 3 trozos de ~12 min en cada push de
cada PR. Medido el 23/12 (.ci/optimizar-actions-2026-12-23.md): 6.469 min de runner al día solo en la puerta, más
1.754 min/día en runs cancelados, con ~20 jobs de cupo. Las PR esperaban 1-3 h en cola y el despliegue de main se
quedaba sin runner. Desde el ADR 0010, main-contratos.yml ya corre la suite completa tras cada fusión: en la PR era un
duplicado. Decisión de David (23/12): checks al mínimo en las PR y probar lo ya fusionado.

## Alternativas

1. No hacer nada: la cola sigue siendo el cuello de botella.
2. Quitar los contratos de la PR: un fallo directo del cambio solo se vería en main.
3. Selección por diff (práctica común: pytest-testmon, Bazel «affected targets», nx affected), con la regla que ya
   existía y se usaba en local (scripts/puerta_previa.py, elegir): tocados, los que nombran o importan lo tocado, los
   que recorren su carpeta y los de workflows.

## Decisión

La 3. En pull_request, cada trozo «Contratos Python (N/3)» genera la lista con scripts/contratos_relevantes.py (diff
del merge commit contra su primer padre) y run-python-contracts.sh filtra por ella antes de repartir. Suite completa
si se toca un fichero transversal, si la lista pasa del 60 % del total, si el título lleva [contratos-completos] o si
no se puede calcular el diff. main-contratos.yml y workflow_dispatch siguen con la suite entera.

## Motivo

Reutiliza una regla probada en local, no cambia los nombres de los checks (contextos del ruleset) y falla hacia la
suite completa ante la duda. Lo que la selección no vea lo atrapa main-contratos tras fusionar, con su aviso y
autorreparación de siempre.

## Consecuencias

- Una PR típica pasa de ~1.020 contratos a ~15-60: cada trozo baja de ~12 min a 1-3 min.
- Riesgo: un contrato que dependa de lo tocado sin nombrarlo puede fallar ya en main. Si pasa, se corrige la regla
  de selección (puerta_previa.elegir) o se añade el fichero a TRANSVERSALES, no se vuelve a la suite entera.

## Control automático

tests/test_contratos_relevantes.py (transversal y etiqueta piden todo, núcleo siempre, umbral, diff imposible, los
tres trozos solo en pull_request, main-contratos sin filtro) y tests/test-required-merge-gate-coverage.py.

## Fuentes

- .ci/optimizar-actions-2026-12-23.md (medida de runners del 23/12).
- ADR 0010 (main-contratos tras cada fusión) y ADR 0009 (puerta rápida, QA pesada tras fusionar).
