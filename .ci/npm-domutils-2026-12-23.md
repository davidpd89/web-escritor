# npm supply-chain watch: domutils 3.2.2 (23/12/2026)

## Problema
`npm supply-chain watch` en rojo en main desde el 23/12 20:49 UTC (`tests/test-npm-supply-chain-baseline.py`):
6 avisos nuevos de domutils 3.2.2 (GHSA-42h4-gpjh-8xhf, qx47-vpjg-465w, f3vc-4w2g-4762, 5pwf-qwq7-cwxj,
pvqx-4ghw-x6gp, 67qx-9g9r-35qr) y GHSA-c6wh-w8c3-cv3g (glob) que npm audit ya no reporta.

## Investigación
- `npm ls cheerio domutils`: solo `pa11y-ci@5.0.0 > cheerio@1.2.0` (> htmlparser2 10.1.0, cheerio-select 2.1.0 > css-select 5.2.2) > domutils 3.2.2.
- No hay subida: pa11y-ci 5.0.0 y cheerio 1.2.0 son lo último (latest) y piden domutils ^3.2.2; cheerio-select 2.1.0 (latest) sigue en domutils ^3.
- pa11y-ci solo usa cheerio en `getUrlsFromSitemap` (opción `--sitemap`). Ningún workflow lo pasa (los `--sitemap` del repo son scripts Python propios). Ningún script de scripts/, qa/ o tests/ importa cheerio.
- Override `domutils: 4.1.2` probado en un directorio temporal (sin tocar el node_modules compartido): npm audit deja de listar domutils, pero cheerio falla con `TypeError: adapter.isTag is not a function` (css-select 5.2.2) en Node 22.24 y en 24.15. Descartado.

## Cambio
- `data/npm-supply-chain-baseline.json`: 6 avisos de domutils añadidos como `accept-temporarily` (transitive-dev, production false, reviewBy 2026-12-29) con su justificación; GHSA-c6wh-w8c3-cv3g movido a `notReportedAdvisories`.

## Verificado (local)
- `NPM_SUPPLY_CHAIN_STRICT=1 python tests/test-npm-supply-chain-baseline.py`: OK (0 avisos de producción; 10 avisos de desarrollo coinciden con npm audit).
- cheerio (CJS, xmlMode con sitemap) y `pa11y-ci --help` cargan bien con el árbol actual.
- pytest rápido (54 ok) y `scripts/puerta_previa.py`: todo en verde.

## Pendiente
- Que el workflow pase a verde en main tras fusionar (lo sigue el jefe).
- reviewBy 2026-12-29 (todo el baseline): revisar si sale cheerio/pa11y-ci con domutils 4 o retirar cheerio con un parche.
