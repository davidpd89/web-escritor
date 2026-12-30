#!/usr/bin/env bash
# Despacha otra carga (motivo: cadena o reintento) con la App, no con GITHUB_TOKEN: una ejecución despachada con
# GITHUB_TOKEN no emite `workflow_run` al acabar, así que el segador (reading-catalogue-reaper.yml) no la veía: ni
# descongelaba las PR ni recogía la carga muerta (30/11: 46342361306 y 46350679880, 14 PR en borrador).
# Sin App, o si su despacho falla, se despacha igual con GITHUB_TOKEN: perder la carga es peor que perder el evento
# (el repaso por reloj del segador descongela después).
set -euo pipefail
motivo="$1"
aqui="$(dirname "$0")"
# `respaldo` (relojes perdidos, desde el segador) entra como un cron: decide ci_intake_backup.py y nunca repite una carga.
if [ "$motivo" = respaldo ]; then campo='respaldo=true'; else campo="motivo=$motivo"; fi
decir() { echo "$1"; if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then echo "${1#::notice::}" >> "$GITHUB_STEP_SUMMARY"; fi; }
# Cargas pausadas a propósito (workflow desactivado a mano): despachar da HTTP 422 y ponía main en rojo cada hora
# (29/12). Desactivado por inactividad o estado ilegible no es una pausa: se intenta y, si falla, se ve en rojo.
estado="$(timeout 60 gh api "repos/$GITHUB_REPOSITORY/actions/workflows/reading-catalogue-sync.yml" -q .state 2>/dev/null || true)"
if [ "$estado" = disabled_manually ]; then
  decir "::notice::Cargas pausadas (workflow desactivado a mano): no se despacha $motivo."
  exit 0
fi
despachar() { gh workflow run reading-catalogue-sync.yml --repo "$GITHUB_REPOSITORY" --ref main -f "$campo"; }
if [ -n "${REPARADOR_APP_ID:-}" ] && token="$(node "$aqui/app_token.mjs")"; then
  if GH_TOKEN="$token" despachar; then decir "Carga despachada: $motivo."; exit 0; fi
fi
echo '::warning::Carga despachada con GITHUB_TOKEN: su final no avisará al segador'
despachar
decir "Carga despachada: $motivo."
