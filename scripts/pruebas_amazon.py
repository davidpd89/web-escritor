"""Enlaces de alta en las pruebas gratuitas de Amazon (Audible y Kindle Unlimited): los usan la web y los canales.

Bonus fijo del plan de Afiliados (ratePlan y afiliados.amazon.es/promotion/audible, 20/12/2026): 10 € por alta en la
prueba gratis de Audible y 15 € por suscripción de quien ya la tuvo, una sola vez, si se registra en la sesión de 24 h
abierta por un enlace de estas páginas. General: mdp/discovery (Amazon la redirige a membership/plus y conserva
actionCode y tag, 15/12). Con un audiolibro concreto, la plantilla oficial mfpdp/<ASIN>: «si un usuario elegible se
registra a través del audiolibro conseguirás el bonus»; muestra ese libro con su muestra y el alta (10 ASIN del catálogo
probados en navegador el 20/12, ver .ci/sesion-2026-12-20.md).
"""
from __future__ import annotations

import re
from urllib.parse import quote_plus

AUDIBLE_TRIAL = 'https://www.amazon.es/hz/audible/mlp/mdp/discovery?actionCode=AMSTM1450129210001'
AUDIBLE_TITLE_TRIAL = 'https://www.amazon.es/hz/audible/mlp/mfpdp/{asin}?actionCode=AMSTM1450129210001'
_ASIN_IN_URL = re.compile(r'^https://(?:www\.)?amazon\.es/(?:[^?#]*/)?dp/([A-Z0-9]{10})(?:[/?#]|$)')

# Prueba gratis de Kindle Unlimited: 3 € por alta. La página de la promoción (afiliados.amazon.es/promotion/
# kindleunlimited) da kindle-dbs/hz/signup y avisa de que el alta por otra página no cobra; /kindleunlimited (tabla de
# ayuda) acaba en la misma suscripción pero sin el parámetro de portal de afiliados que añade signup (20/12).
KINDLE_UNLIMITED_TRIAL = 'https://www.amazon.es/kindle-dbs/hz/signup'


def audible_trial_url(o, tag):
    """Alta en Audible desde el audiolibro de la oferta (mfpdp) si su enlace lleva ASIN; si no, la página general."""
    m = _ASIN_IN_URL.match(o.get('url') or '')
    base = AUDIBLE_TITLE_TRIAL.format(asin=m.group(1)) if m else AUDIBLE_TRIAL
    return base + '&tag=' + quote_plus(tag)


def precio_socio(publico):
    """Lo que paga un socio de Audible por el audiolibro que no va incluido: un 30 % menos, al céntimo (15,48 → 10,84 €)."""
    return (publico * 7 + 5) // 10
