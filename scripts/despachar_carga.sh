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
despachar() { gh workflow run reading-catalogue-sync.yml --repo "$GITHUB_REPOSITORY" --ref main -f "$campo"; }
if [ -n "${REPARADOR_APP_ID:-}" ] && token="$(node "$aqui/app_token.mjs")"; then
  if GH_TOKEN="$token" despachar; then exit 0; fi
fi
echo '::warning::Carga despachada con GITHUB_TOKEN: su final no avisará al segador'
despachar
