#!/usr/bin/env python3
"""Día del catálogo de un job de CI (acción materializar): lo imprime para fijarlo en CATALOGO_HOY.

Clase de fallo (23/12, run 51192023806): la huella de la caché lleva el día de Madrid y cada job lo calculaba con su
propio reloj. Una PR empujada a las 23:58 tenía jobs a ambos lados de la medianoche, cada uno fallaba la caché del
productor y reconstruía el sitio (12-23 min por job). Todos los workflows de un mismo push comparten el evento
(`pull_request.updated_at`), así que su día de Madrid es el mismo en todos los jobs.

Orden: CATALOGO_HOY ya fijado > día del evento si es reciente (≤ 12 h; relanzar días después usa hoy, no un día
caducado) > hoy (site_clock.site_today, el reloj canónico).
"""
from __future__ import annotations

import os
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_clock  # noqa: E402

EVENTO_RECIENTE = timedelta(hours=12)


def dia_de_ci(evento_en: str = "", ahora: datetime | None = None, entorno=None) -> date:
    fijado = site_clock.dia_fijado(entorno)
    if fijado:
        return fijado
    ahora = ahora or datetime.now(timezone.utc)
    if evento_en:
        try:
            evento = datetime.fromisoformat(evento_en.replace("Z", "+00:00"))
        except ValueError:
            evento = None
        if evento and evento.tzinfo and timedelta(0) <= ahora - evento <= EVENTO_RECIENTE:
            return site_clock.site_today(evento)
    return site_clock.site_today(ahora)


if __name__ == "__main__":
    print(dia_de_ci(os.environ.get("EVENTO_EN", "")).isoformat())
