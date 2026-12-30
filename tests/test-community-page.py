#!/usr/bin/env python3
"""Contrato de /comunidad/: página al día, sin enlaces ficticios y enlazada desde pie, redes y catálogo."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path
import sys as _sys
_sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import sitemap_urls  # noqa: E402  (lector único: sigue el índice sitemap.xml -> hijos)

ROOT = Path(__file__).resolve().parents[1]


def load_builder(nombre="build-community-page"):
    spec = importlib.util.spec_from_file_location(nombre.replace("-", "_"), ROOT / "scripts" / f"{nombre}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    builder = load_builder()
    config = builder.load(ROOT)
    failures: list[str] = list(builder.validate(config))

    # Un grupo sin enlace no puede tener botón de unión; uno previsto no puede tener enlace.
    bad = dict(config, groups=[dict(config["groups"][0], invite="https://ejemplo.com/x")])
    if not builder.validate(bad):
        failures.append("validate acepta un enlace fuera de t.me")
    planned = dict(config, groups=[dict(config["groups"][1], status="planned", invite="https://t.me/x")])
    if not builder.validate(planned):
        failures.append("validate acepta un grupo previsto con enlace")

    page = (ROOT / "comunidad" / "index.html").read_text(encoding="utf-8")
    if page != builder.render(config):
        failures.append("comunidad/index.html desactualizado")
    # Lo comprobaba solo main, con la web ya publicada (30/12: h2 -> h4 en WhatsApp).
    failures += load_builder("check-heading-structure").audit(ROOT / "comunidad" / "index.html", ROOT)
    invites = [g for g in config["groups"] if g.get("invite")]
    # Un botón por grupo con enlace, otro de Discord por grupo activo con discord_invite y uno por plataforma.
    discord_extra = sum(1 for g in invites if g.get("discord_invite") and g.get("status", "active") == "active")
    if page.count('class="community-join ') != len(invites) + discord_extra + sum(
        1 for p in config["platforms"].values() if p.get("invite")
    ):
        failures.append("hay botones de unión sin enlace público")
    for anchor in ("whatsapp", "telegram", "discord"):
        if f'id="{anchor}"' not in page:
            failures.append(f"falta el ancla #{anchor}")
    for group in config["groups"]:
        if f'id="{group["id"]}"' not in page:
            failures.append(f"falta la tarjeta {group['id']}")
    if '<link rel="canonical" href="https://davidportodiaz.com/comunidad/" />' not in page:
        failures.append("canonical incorrecto")
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S):
        json.loads(block)

    checks = {
        "redes-sociales/index.html": ['href="/comunidad/#telegram"', 'href="/comunidad/#discord"',
                                      "Comunidad de Telegram", "Comunidad de Discord"],
        "recomendaciones/index.html": ['class="catalogue-shortcuts"', 'title="Seguir en Telegram"',
                                       'title="Seguir en Discord"', 'data-catalogue-daily', 'href="' + config["platforms"]["discord"]["invite"] + '"'],
        "index.html": ['class="ft-social" href="/comunidad/#telegram"', 'class="ft-social" href="/comunidad/#discord"'],
        "mapa-del-sitio/index.html": ['href="/comunidad/"'],
    }
    for rel, needles in checks.items():
        text = (ROOT / rel).read_text(encoding="utf-8")
        failures += [f"{rel}: falta {n}" for n in needles if n not in text]

    if "https://davidportodiaz.com/comunidad/" not in sitemap_urls.locs(ROOT):
        failures.append("sitemap.xml no incluye /comunidad/")

    for failure in failures:
        print("FAIL " + failure)
    print("PASS: comunidad" if not failures else f"{len(failures)} fallos")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
