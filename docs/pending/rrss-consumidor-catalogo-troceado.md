# Consumidor externo del catálogo: RRSS_DavidPorto (5/12/2026)

La novedad diaria de Pinterest y las redes (repo `rrss-davidporto-CODE`) leen el catálogo de lecturas desde raw GitHub
de `main`. El 5/12 cayeron con 404 porque #1702 trocea `data/reading-catalogue.json` y nadie avisó a ese lector.

**Qué hacer cuando cambie el formato del catálogo** (carpeta, `meta.json`/`troceado`, número o reparto de trozos,
`libro-categorias.json`, vuelta al fichero único): actualizar también
`SISTEMA_DIARIO_PINTEREST/plan/prototipos/catalogo_web.py` en RRSS y su `test_catalogo_web.py`.

`tests/test_catalogo_contrato_rrss.py` fija ese contrato: si falla al cambiar el formato, es el recordatorio.
Pendiente aparte: `tools/pinterest_book_covers.py` (sistema antiguo pausado de RRSS) aún lee el JSON único.
