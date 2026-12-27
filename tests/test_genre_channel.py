"""Canal de Telegram por género en fichas y páginas de género (GPT Telegram r1, P0).

Un solo bloque por página, elegido de forma determinista desde data/communities.json: el género del libro manda
sobre la temática, el orden del JSON desempata y un canal inactivo o sin invitación válida no aparece."""
from __future__ import annotations

import html.parser
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
_spec = importlib.util.spec_from_file_location("build_reading_catalogue_gc", ROOT / "scripts" / "build-reading-catalogue.py")
B = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(B)

CONFIG = json.loads((ROOT / "data" / "communities.json").read_text(encoding="utf-8"))


def cat(cid, tipo="genero"):
    return {"id": cid, "tipo": tipo, "nombre": cid, "orden": 0}


def test_genre_beats_theme():
    # La temática «novela negra» va antes en la lista, pero el género (fantasía) manda.
    got = B.genre_channel([cat("tema-novela-negra", "tematica"), cat("fantasia")], CONFIG)
    assert got["id"] == "fantasia"


def test_web_category_decides_the_channel():
    # La ficha enlaza el canal donde el bot publica el libro: el de su categoría de la web, aunque el género propio diga otra cosa.
    rutas = [("novela", "terror", "")]
    assert B.genre_channel([cat("fantasia"), cat("terror")], CONFIG, rutas=rutas)["id"] == "terror"
    assert B.genre_channel([cat("fantasia")], CONFIG, rutas=rutas)["id"] == "terror"


def test_order_of_genres_decides_and_is_stable():
    a = B.genre_channel([cat("romance"), cat("fantasia")], CONFIG)
    assert a["id"] == "romantica"
    # Reordenar el JSON no cambia el resultado para un género que solo está en un canal.
    shuffled = dict(CONFIG, groups=list(reversed(CONFIG["groups"])))
    assert B.genre_channel([cat("misterio-y-thriller")], shuffled)["id"] == "thriller"


def test_shared_category_resolves_by_json_order():
    # romantasy está en romántica y en fantasía: gana la primera del JSON, siempre la misma.
    first = next(g["id"] for g in CONFIG["groups"] if g.get("section") == "temas" and "romantasy" in g.get("categories", ()))
    assert B.genre_channel([cat("romantasy")], CONFIG)["id"] == first


def test_empty_and_unknown():
    assert B.genre_channel([], CONFIG) is None
    assert B.genre_channel([cat("no-existe")], CONFIG) is None
    assert B.genre_channel_cta(None, "book", CONFIG) == ""


def test_inactive_or_bad_invite_is_skipped():
    groups = []
    for g in CONFIG["groups"]:
        if g["id"] == "thriller":
            groups.append(dict(g, status="planned"))
        elif g["id"] == "romantica":
            groups.append(dict(g, invite="https://ejemplo.com/x"))
        else:
            groups.append(g)
    cfg = dict(CONFIG, groups=groups)
    assert B.genre_channel([cat("misterio-y-thriller")], cfg) is None
    assert B.genre_channel([cat("romance")], cfg) is None


def test_only_daily_digest_never_chosen():
    for g in CONFIG["groups"]:
        if g.get("section") != "temas":
            for c in g.get("categories", ()):
                got = B.genre_channel([cat(c)], CONFIG)
                assert got is None or got.get("section") == "temas"


class _Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.asides, self.h2 = [], [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self.links.append(a)
        if tag == "aside":
            self.asides.append(a)
        if tag == "h2":
            self.h2 += 1


def test_cta_markup():
    group = B.genre_channel([cat("fantasia")], CONFIG)
    out = B.genre_channel_cta(group, "book", CONFIG)
    p = _Links()
    p.feed(out)
    assert len(p.asides) == 1 and p.asides[0]["data-pagefind-ignore"] == "all"
    assert p.h2 == 1
    hrefs = [a["href"] for a in p.links]
    assert hrefs[0] == group["invite"] and hrefs[0].startswith("https://t.me/")
    assert group["discord_invite"] in hrefs and "/comunidad/" in hrefs
    assert all("target" not in a for a in p.links)
    assert "tg://" not in out and "ejemplo" not in out.lower() and "TODO" not in out


def test_css_injected_once():
    page = "<html><head></head><body>" + B.genre_channel_cta(B.genre_channel([cat("terror")], CONFIG), "genre", CONFIG) + "</body></html>"
    once = B.with_community_css(page)
    assert once.count(B.COMMUNITY_CSS) == 1
    assert B.with_community_css(once).count(B.COMMUNITY_CSS) == 1
    assert B.with_community_css("<html><head></head></html>") == "<html><head></head></html>"


def test_every_theme_channel_reachable():
    # Cada canal temático activo responde al menos a una de sus categorías (si no, nadie lo vería).
    for g in CONFIG["groups"]:
        if g.get("section") == "temas" and g.get("status") == "active" and g.get("invite"):
            assert any(B.genre_channel([cat(c)], CONFIG)["id"] == g["id"] for c in g["categories"]), g["id"]


def _group(gid="fantasia"):
    return next(x for x in CONFIG["groups"] if x["id"] == gid)


def test_invite_validation():
    for ok in ("https://t.me/+AbC_1-x", "https://t.me/joinchat/AbC", "https://t.me/canal_1"):
        assert B.valid_telegram_invite(ok), ok
    for bad in ("https://t.me/", "http://t.me/x", "https://t.me/x?start=1", "tg://join?invite=x",
                "https://t.me/x/../y", "https://t.me.evil.com/x", "", None):
        assert not B.valid_telegram_invite(bad), bad


def test_empty_config_is_respected():
    # {} no debe caer en la configuración real (config is None, no «or»).
    assert B.genre_channel([cat("fantasia")], {}) is None


def test_incomplete_group_skipped_and_discord_optional():
    g = _group()
    assert B.genre_channel([cat("fantasia")], {"groups": [dict(g, name="")]}) is None
    sin = {k: v for k, v in g.items() if k != "discord_invite"}
    out = B.genre_channel_cta(sin, "book", {"groups": [sin]})
    assert out and "discord" not in out.lower() and "/comunidad/" in out


def test_discord_channel_per_genre_with_server_fallback():
    g = _group()
    assert g["discord_invite"].startswith("https://discord.gg/")
    out = B.genre_channel_cta(g, "book", CONFIG)
    assert f'href="{g["discord_invite"]}"' in out and "Mismo canal en Discord" in out
    sin = {k: v for k, v in g.items() if k != "discord_invite"}
    server = CONFIG["platforms"]["discord"]["invite"]
    out2 = B.genre_channel_cta(sin, "book", CONFIG)
    assert f'href="{server}"' in out2 and "Comunidad en Discord" in out2


def test_every_genre_group_has_its_own_discord_channel():
    temas = [g for g in CONFIG["groups"] if g.get("section") == "temas"]
    assert temas
    invites = [g.get("discord_invite", "") for g in temas]
    assert all(i.startswith("https://discord.gg/") for i in invites), [g["id"] for g in temas if not g.get("discord_invite")]
    assert len(set(invites)) == len(invites)


def test_texts_and_cadence():
    g = _group()
    out = B.genre_channel_cta(dict(g, cadence="Todos los días 11:30", topic_label="fantasía"), "book", CONFIG)
    assert "No te pierdas las novedades de fantasía" in out
    assert "Novedades de fantasía en Telegram" in B.genre_channel_cta(dict(g, topic_label="fantasía"), "genre", CONFIG)
    assert "cada día a las 11:30" in out and "Unirme en Telegram" in out
    out2 = B.genre_channel_cta(dict(g, cadence="cuando haya"), "book", CONFIG)
    assert "Recibe avisos de nuevos libros en Telegram" in out2 and "cuando haya" not in out2


def test_invite_by_source_with_fallback():
    g = _group()
    g2 = dict(g, invites={"genre": "https://t.me/+genero1", "book": "mala"})
    assert 'href="https://t.me/+genero1"' in B.genre_channel_cta(g2, "genre", CONFIG)
    assert 'href="' + g["invite"] + '"' in B.genre_channel_cta(g2, "book", CONFIG)


def test_id_is_escaped():
    out = B.genre_channel_cta(dict(_group(), id='a"b<'), "book", CONFIG)
    assert 'a"b<' not in out


def test_config_cache_clear():
    B._community_config.cache_clear()
    assert B._community_config() == CONFIG
