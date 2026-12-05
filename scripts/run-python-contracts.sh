#!/usr/bin/env bash
# Contratos Python del repositorio, en paralelo (4 a la vez: los vCPU del runner).
#
#   bash scripts/run-python-contracts.sh guion      # tests/test-*.py, un proceso por fichero
#   bash scripts/run-python-contracts.sh guion 1/2  # solo la mitad 1 de 2 (la puerta lo parte en dos runners)
#   bash scripts/run-python-contracts.sh subrayado  # tests/test_*.py vía unittest discover (rc 5 = sin tests, vale)
#
# Lo usan la puerta de las PR (required-merge-gate.yml) y main tras cada fusión (main-contratos.yml): las dos corren
# lo mismo, así un main roto por dos PR verdes por separado se ve igual que en la puerta. La línea `FALLA: tests/...`
# (la imprime confirmar_fallos.py) la leen publish-radar-refresh.py (fallo_determinista) y night-autorepair.py: no cambiar su forma.
set -uo pipefail

modo="${1:?uso: run-python-contracts.sh guion|subrayado [N/M]}"
# Trozo opcional N/M (04/12): guion tardaba 26 min frente a ~15 de los demás jobs de la puerta. Se reparte la lista
# ya ordenada por lentitud en serpiente (1, 2, 2, 1, 1, 2...): alterno, el trozo 1 recibía siempre el más lento de
# cada pareja y, con solo 8 lentos conocidos, la mitad 1 tardó 1154 s y la 2 535 s (05/12). La lista completa sale
# de `python scripts/contratos_lentos.py`, que lee los tiempos de todos los contratos de los últimos runs.
trozo="${2:-1/1}"
[[ "$trozo" =~ ^([1-9][0-9]*)/([1-9][0-9]*)$ ]] && (( BASH_REMATCH[1] <= BASH_REMATCH[2] ))   || { echo "trozo inválido: $trozo (N/M con 1 <= N <= M)" >&2; exit 2; }
n_trozo=${BASH_REMATCH[1]}; m_trozo=${BASH_REMATCH[2]}
logs="${RUNNER_TEMP:-${TMPDIR:-/tmp}}/contracts-$modo-$n_trozo-de-$m_trozo"
rm -rf "$logs"; mkdir -p "$logs"
# Sin red (05/12): tests/sin_red/sitecustomize.py corta toda conexión fuera de la máquina; un contrato que dependa de un
# servidor externo fallaba según el día y la carga lo tomaba por código roto. Quien lo intente queda en $logs/red.
# CONTRATOS_SIN_RED=0 lo desactiva para diagnosticar en local.
export CONTRATOS_SIN_RED="${CONTRATOS_SIN_RED:-1}" CONTRATOS_RED_LOG="$logs/red"
export PYTHONPATH="$PWD/tests/sin_red${PYTHONPATH:+:$PYTHONPATH}"
# Los datos versionados (data/) no los puede tocar ningún test: corren en paralelo y uno que escriba el catálogo real
# rompe a todos los demás con errores sin relación (04/12, #1795: assemble con read_json falseado reescribía
# data/reading-catalogue.json como {'libros': [...]}). Se compara el estado de git antes y después.
datos_antes=$(git status --porcelain=v1 -uno -- data 2>/dev/null)

# Los más lentos van primero (tests/contratos-lentos.txt, de la línea «Contratos más lentos»): en orden alfabético
# uno de 15 min podía empezar el último y alargar la puerta; así el total se acerca a max(el más lento, suma/4).
ordenados() {
  local lista=tests/contratos-lentos.txt
  { [[ -f "$lista" ]] && grep -v '^#' "$lista" | while read -r f; do [[ -n "$f" && -e "$f" ]] || continue
      # $1 es un patrón glob a propósito (tests/test_*.py): case lo compara como patrón sin el aviso de [[ == ]].
      case "$f" in $1) echo "$f" ;; esac; done
    for f in $1; do [[ -e "$f" ]] && echo "$f"; done; } | awk '!visto[$0]++'
}

case "$modo" in
  guion)
    mios=$(ordenados 'tests/test-*.py' | awk -v n="$n_trozo" -v m="$m_trozo" '{ i = NR - 1; p = i % m; if (int(i / m) % 2) p = m - 1 - p } p == n - 1')
    for f in $mios; do
      { export CONTRATO_ACTUAL="$f"; t=$SECONDS; python "$f" > "$logs/${f##*/}.log" 2>&1 || echo "$f" >> "$logs/failed"; echo "$((SECONDS - t)) s $f" >> "$logs/tiempos"; } &
      while [[ "$(jobs -rp | wc -l)" -ge 4 ]]; do wait -n; done
    done
    wait
    for f in $(sort <<< "$mios"); do
      echo "::group::$f"; cat "$logs/${f##*/}.log"; echo "::endgroup::"
    done
    ;;
  subrayado)
    for f in $(ordenados 'tests/test_*.py'); do
      { export CONTRATO_ACTUAL="$f"; t=$SECONDS; rc=0; python -m unittest discover -s tests -p "${f##*/}" > "$logs/${f##*/}.log" 2>&1 || rc=$?; [ "$rc" -eq 0 ] || [ "$rc" -eq 5 ] || echo "$f" >> "$logs/failed"; echo "$((SECONDS - t)) s $f" >> "$logs/tiempos"; } &
      while [[ "$(jobs -rp | wc -l)" -ge 4 ]]; do wait -n; done
    done
    wait
    if [ -s "$logs/failed" ]; then
      while read -r f; do echo "::group::$f"; cat "$logs/${f##*/}.log"; echo "::endgroup::"; done < "$logs/failed"
    fi
    ;;
  *) echo "modo desconocido: $modo" >&2; exit 2 ;;
esac

datos_despues=$(git status --porcelain=v1 -uno -- data 2>/dev/null)
if [ "$datos_antes" != "$datos_despues" ]; then
  echo "::error::Un test ($modo) escribió en los datos versionados del repo; debe usar un directorio temporal:"
  diff <(echo "$datos_antes") <(echo "$datos_despues") | sed -n '/^>/p'
  exit 1
fi

if [[ -s "$logs/red" ]]; then
  echo "::warning title=Contratos sin red::$(cut -f1 "$logs/red" | sort -u | wc -l) contrato(s) intentaron salir a la red (bloqueado):"
  sort "$logs/red" | uniq -c | sort -rn | sed -n '1,40p'
fi

# Las más lentas: crecen con el catálogo y sin esto no se ve cuál se lleva la puerta.
if [[ -s "$logs/tiempos" ]]; then
  echo 'Contratos más lentos:'; sort -rn "$logs/tiempos" | sed -n '1,15p'
  # Todos, plegados: de aquí saca scripts/contratos_lentos.py el orden de tests/contratos-lentos.txt.
  echo '::group::Tiempos de todos los contratos'; sort -rn "$logs/tiempos"; echo '::endgroup::'
fi

# Solo es FALLA (fallo determinista: la carga para sin reintentar la puerta) lo que falla dos veces seguidas sobre
# la misma revisión; lo que pasa a la segunda sale como INESTABLE y no tumba el paso (scripts/confirmar_fallos.py).
if [ -s "$logs/failed" ]; then
  [ "$modo" = guion ] && tipo=script || tipo=unittest
  python scripts/confirmar_fallos.py --modo "$tipo" "$logs/failed" || exit 1
fi
echo "$(find "$logs" -maxdepth 1 -name '*.log' | wc -l) ficheros de contratos ($modo, trozo $trozo) OK"
