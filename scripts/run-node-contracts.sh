#!/usr/bin/env bash
# Contratos Node del repositorio (tests/*.mjs), uno tras otro.
#
# Lo usan la puerta de las PR (required-merge-gate.yml) y main tras cada fusión (main-contratos.yml), como
# run-python-contracts.sh: un tests/*.mjs roto en main por dos PR verdes por separado se ve antes de la carga de la
# noche (R5-02 de la revisión GPT, 25/11). confirmar_fallos.py repite los que fallan e imprime `FALLA: tests/...`.
set -uo pipefail
# Plazo por contrato (CI-024, 06/12), como run-python-contracts.sh: GNU timeout mata el grupo; rc 124 = fallo, se repite.
plazo="${CONTRATO_TIMEOUT_S:-900}"

failed="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/node-failed"; : > "$failed"
for f in tests/*.mjs; do
  [ -e "$f" ] || continue
  echo "::group::$f"
  timeout -k 30 "$plazo" node "$f" || echo "$f" >> "$failed"
  echo "::endgroup::"
done
python scripts/confirmar_fallos.py --modo node "$failed"
