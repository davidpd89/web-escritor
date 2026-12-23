#!/usr/bin/env bash
# Contratos Python del repositorio, en paralelo (4 a la vez: los vCPU del runner).
#
#   bash scripts/run-python-contracts.sh guion      # tests/test-*.py, un proceso por fichero
#   bash scripts/run-python-contracts.sh guion 1/2  # solo la mitad 1 de 2 de los guiones
#   bash scripts/run-python-contracts.sh subrayado  # tests/test_*.py vía unittest discover (solo rc 0)
#   bash scripts/run-python-contracts.sh todos 2/3  # los dos juntos, trozo 2 de 3 (la puerta: 3 runners equilibrados)
#
# Lo usan la puerta de las PR (required-merge-gate.yml) y main tras cada fusión (main-contratos.yml): las dos corren
# lo mismo, así un main roto por dos PR verdes por separado se ve igual que en la puerta. La línea `FALLA: tests/...`
# (la imprime confirmar_fallos.py) la leen publish-radar-refresh.py (fallo_determinista) y night-autorepair.py: no cambiar su forma.
set -uo pipefail

modo="${1:?uso: run-python-contracts.sh guion|subrayado|todos [N/M]}"
# Trozo opcional N/M (04/12): guion tardaba 26 min frente a ~15 de los demás jobs de la puerta. Se reparte la lista
# ya ordenada por lentitud en serpiente (1, 2, 2, 1, 1, 2...): alterno, el trozo 1 recibía siempre el más lento de
# cada pareja y, con solo 8 lentos conocidos, la mitad 1 tardó 1154 s y la 2 535 s (05/12). La lista completa sale
# de `python scripts/contratos_lentos.py`, que lee los tiempos de todos los contratos de los últimos runs.
trozo="${2:-1/1}"
n_trozo=${trozo%%/*}; m_trozo=${trozo#*/}
case "$n_trozo/$m_trozo" in
  "$trozo") ;;
  *) n_trozo=x ;;           # sin barra
esac
case "$n_trozo" in [1-9]*) ;; *) n_trozo=x ;; esac
case "$m_trozo" in [1-9]*) ;; *) m_trozo=x ;; esac
case "$n_trozo$m_trozo" in
  *[!0-9]*) echo "trozo inválido: $trozo (N/M con 1 <= N <= M)" >&2; exit 2 ;;
esac
if [ "$n_trozo" -gt "$m_trozo" ]; then
  echo "trozo inválido: $trozo (N/M con 1 <= N <= M)" >&2; exit 2
fi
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

# 129 contratos recorren todas las páginas con HTMLParser y casi todo su tiempo era tokenizar la misma página una vez
# por test (05/12: 7.441 s de 9.651 s). Se tokeniza una vez por job, en paralelo, y los tests reproducen los eventos
# (scripts/html_eventos.py, paridad en tests/test_html_eventos.py). En local, solo si se define HTML_EVENTOS_DIR.
if [[ -z "${HTML_EVENTOS_DIR:-}" && -n "${RUNNER_TEMP:-}" ]]; then export HTML_EVENTOS_DIR="$RUNNER_TEMP/html-eventos"; fi
if [[ -n "${HTML_EVENTOS_DIR:-}" ]]; then
  python scripts/html_eventos.py --calentar -j 4 || echo "::warning::html_eventos: sin caché previa; cada test tokeniza"
fi

# Plazo por contrato (CI-024, 06/12): antes solo lo tenía el reintento (confirmar_fallos.py) y un contrato colgado en el
# primer intento se comía el job hasta su timeout-minutes. 900 s = 3 veces la mediana del más lento (299 s,
# scripts/contratos_lentos.py). GNU timeout señala al grupo entero (también a los nietos); rc 124 = fallo, se repite.
plazo="${CONTRATO_TIMEOUT_S:-900}"

# Los más lentos van primero (tests/contratos-lentos.txt, de la línea «Contratos más lentos»): en orden alfabético
# uno de 15 min podía empezar el último y alargar la puerta; así el total se acerca a max(el más lento, suma/4).
ordenados() {
  local lista=tests/contratos-lentos.txt
  { [[ -f "$lista" ]] && grep -v '^#' "$lista" | while read -r f; do [[ -n "$f" && -e "$f" ]] || continue
      # $1 es un patrón glob a propósito (tests/test_*.py): case lo compara como patrón sin el aviso de [[ == ]].
      # shellcheck disable=SC2254
      case "$f" in $1) echo "$f" ;; esac; done
    for f in $1; do [[ -e "$f" ]] && echo "$f"; done; } | awk '!visto[$0]++'
}

case "$modo" in
  guion) patron='tests/test-*.py' ;;
  subrayado) patron='tests/test_*.py' ;;
  # todos (05/12): la puerta reparte guion y subrayado juntos en M trozos equilibrados; con subrayado entero en un
  # solo job (18 min de mediana) ese job era la ruta crítica de la puerta mientras los dos de guion tardaban 12.
  todos) patron='tests/test[-_]*.py' ;;
  *) echo "modo desconocido: $modo" >&2; exit 2 ;;
esac

# Cada fichero según su forma: test-*.py es un guion (python f); test_*.py va por run-unittest-contract.py, que
# solo da 0 si pasó (un setUpClass roto ya no sale verde con el rc 5 de unittest, CPython #136442). Los fallos se apuntan por forma, porque confirmar_fallos.py los repite con la misma orden.
correr() {
  local f="$1" t=$SECONDS rc=0
  case "${f##*/}" in
    test-*) env CONTRATO_ACTUAL="$f" timeout -k 30 "$plazo" python "$f" > "$logs/${f##*/}.log" 2>&1 || echo "$f" >> "$logs/failed-script" ;;
    *) env CONTRATO_ACTUAL="$f" timeout -k 30 "$plazo" python scripts/run-unittest-contract.py "$f" > "$logs/${f##*/}.log" 2>&1 || rc=$?
       [[ "$rc" -eq 0 ]] || echo "$f" >> "$logs/failed-unittest" ;;
  esac
  echo "$((SECONDS - t)) s $f" >> "$logs/tiempos"
}

# Solo lo relevante para el diff (ADR 0013, 23/12): en pull_request la puerta deja en CONTRATOS_LISTA la salida de
# scripts/contratos_relevantes.py (una ruta por línea, o TODOS). Se filtra ANTES de repartir, así los tres trozos
# se equilibran sobre la lista corta. Sin variable, o con TODOS, la suite entera (main-contratos.yml, dispatch).
seleccion() {
  if [[ -n "${CONTRATOS_LISTA:-}" && -s "$CONTRATOS_LISTA" ]] && ! grep -qx 'TODOS' "$CONTRATOS_LISTA"; then
    grep -Fxf "$CONTRATOS_LISTA" || true
  else
    cat
  fi
}
mios=$(ordenados "$patron" | seleccion | awk -v n="$n_trozo" -v m="$m_trozo" '{ i = NR - 1; p = i % m; if (int(i / m) % 2) p = m - 1 - p } p == n - 1')
for f in $mios; do
  correr "$f" &
  while [[ "$(jobs -rp | wc -l)" -ge 4 ]]; do wait -n; done
done
wait
# Solo se despliegan los logs de lo que falló: con ~770 ficheros, desplegarlos todos hacía ilegible el job.
cat "$logs"/failed-* 2>/dev/null | sort | while read -r f; do echo "::group::$f"; cat "$logs/${f##*/}.log"; echo "::endgroup::"; done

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
# la misma revisión; lo que pasa a la segunda sale como INESTABLE, que en una PR de código es rojo salvo que esté
# en tests/flaky-permitidos.json con caducidad vigente (CI-028; scripts/confirmar_fallos.py).
rc_final=0
for tipo in script unittest; do
  [[ -s "$logs/failed-$tipo" ]] || continue
  python scripts/confirmar_fallos.py --modo "$tipo" --logs "$logs" "$logs/failed-$tipo" || rc_final=1
done
[[ "$rc_final" -eq 0 ]] || exit 1
echo "$(find "$logs" -maxdepth 1 -name '*.log' | wc -l) ficheros de contratos ($modo, trozo $trozo) OK"
