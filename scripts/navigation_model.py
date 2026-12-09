#!/usr/bin/env python3
"""Modelo de navegación por territorios (`territories` en data/navigation.json).

Ampliación aditiva (ronda GPT r2 de menús, 10/12/2026): `territories` es la fuente
canónica de la navegación global nueva (Libros, Escritores, El autor, Comunidad) y
convive con las claves antiguas (`header`, `menu`, `exploreTerritories`, `footer`)
hasta que cada uno de sus 11 consumidores migre; entonces se sube `schema_version`
a 2 y se borran. Las URL y títulos siguen saliendo solo de data/content-registry.json:
aquí únicamente hay `targetId`.

Un item con `"status": "planned"` es una página que aún no existe: no exige entrada en
el registro y no genera enlace en ningún sitio. Cualquier otro estado distinto de
`published` (o ausente) es un error de contrato.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAV_PATH = Path(os.environ.get("NAV_MODEL_NAVIGATION", ROOT / "data" / "navigation.json"))
REGISTRY_PATH = Path(os.environ.get("NAV_MODEL_REGISTRY", ROOT / "data" / "content-registry.json"))

STATUSES = {"published", "planned"}
# Presupuestos de arquitectura (GPT r2): avisan de que un menú crece sin diseño.
MAX_TERRITORIES = 4
MAX_GROUPS_PER_TERRITORY = 3
MAX_ITEMS_PER_GROUP = 8
MAX_ITEMS_PER_TERRITORY = 14
MAX_LABEL_CHARS = 34


def load_json(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_navigation(path: Path | None = None) -> dict:
    nav = load_json(path or NAV_PATH)
    if nav.get("schema_version") not in (1, 2):
        raise ValueError(f"schema_version desconocida: {nav.get('schema_version')!r}")
    return nav


def registry_ids(path: Path | None = None) -> set[str]:
    raw = load_json(path or REGISTRY_PATH)
    return {entry["id"] for entry in raw.get("entries", []) if isinstance(entry, dict) and "id" in entry}


def is_published(item: dict) -> bool:
    return item.get("status", "published") == "published"


def published_items(territory: dict) -> list[dict]:
    return [item for group in territory.get("groups", []) for item in group.get("items", []) if is_published(item)]


def project_header(nav: dict) -> list[str]:
    """targetId de primer nivel, en orden (la cabecera nueva)."""
    return [t["targetId"] for t in nav.get("territories", [])]


def project_menu(nav: dict) -> dict[str, list[dict]]:
    """Misma forma que la clave antigua `menu`: {targetId del territorio: [{label, targetId}]}."""
    return {
        t["targetId"]: [{"label": i["label"], "targetId": i["targetId"]} for i in published_items(t)]
        for t in nav.get("territories", [])
    }


def validate(nav: dict, known_ids: set[str]) -> list[str]:
    """Errores del contrato de `territories` (lista vacía = válido)."""
    errors: list[str] = []
    territories = nav.get("territories")
    if not isinstance(territories, list) or not territories:
        return ["territories: falta o está vacío"]
    if len(territories) > MAX_TERRITORIES:
        errors.append(f"territories: {len(territories)} > {MAX_TERRITORIES}")

    structural: list[str] = []
    for t in territories:
        tid = t.get("id", "")
        structural.append(tid)
        for key in ("id", "label", "targetId", "groups"):
            if not t.get(key):
                errors.append(f"territorio {tid or '?'}: falta {key}")
        if t.get("targetId") and t["targetId"] not in known_ids:
            errors.append(f"territorio {tid}: targetId {t['targetId']!r} no está en el registro")
        groups = t.get("groups") or []
        if len(groups) > MAX_GROUPS_PER_TERRITORY:
            errors.append(f"territorio {tid}: {len(groups)} grupos > {MAX_GROUPS_PER_TERRITORY}")
        seen_targets: set[str] = set()
        for g in groups:
            gid = g.get("id", "")
            structural.append(gid)
            items = g.get("items") or []
            if not gid or not g.get("label") or not items:
                errors.append(f"territorio {tid}: grupo {gid or '?'} sin id, label o items")
            if len(items) > MAX_ITEMS_PER_GROUP:
                errors.append(f"grupo {gid}: {len(items)} items > {MAX_ITEMS_PER_GROUP}")
            for item in items:
                label, target = item.get("label", ""), item.get("targetId", "")
                status = item.get("status", "published")
                if status not in STATUSES:
                    errors.append(f"grupo {gid}: estado {status!r} no permitido en {target or label}")
                if not label or not target:
                    errors.append(f"grupo {gid}: item sin label o targetId")
                    continue
                if label != label.strip() or len(label) > MAX_LABEL_CHARS:
                    errors.append(f"grupo {gid}: etiqueta {label!r} con espacios o > {MAX_LABEL_CHARS} caracteres")
                if status == "published" and target not in known_ids:
                    errors.append(f"grupo {gid}: {target!r} publicado pero no está en el registro")
                if target in seen_targets:
                    errors.append(f"territorio {tid}: {target!r} repetido")
                seen_targets.add(target)
        if len(published_items(t)) > MAX_ITEMS_PER_TERRITORY:
            errors.append(f"territorio {tid}: más de {MAX_ITEMS_PER_TERRITORY} enlaces")

    dupes = sorted({x for x in structural if x and structural.count(x) > 1})
    if dupes:
        errors.append(f"ids estructurales repetidos: {dupes}")

    for util in nav.get("globalUtilities", []):
        if util.get("targetId") not in known_ids:
            errors.append(f"globalUtilities: {util.get('targetId')!r} no está en el registro")
    return errors


def main() -> int:
    errors = validate(load_navigation(), registry_ids())
    for error in errors:
        print(f"FAIL: {error}")
    if not errors:
        print("OK territories")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
