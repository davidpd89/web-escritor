"""Regresión (17/12/2026): una convocatoria cuyo plazo acabó ayer no puede seguir publicada hoy.

«Post-deploy deep audit» falló con «diversidad-entre-piratas-2026: expired 2026-12-17»: el despliegue de las 00:05 de
Madrid no rehacía el radar (solo lo regeneraba radar-clock-refresh, con PR y CI de por medio) y publicaba el JSON/ICS/HTML
del commit. Aquí, con fechas fijas (nada lee el reloj real):
  1. el builder deja fuera de la lista activa, del JSON y del calendario toda convocatoria con plazo anterior al día;
  2. el plazo «hoy» sigue vigente;
  3. la cadena de materializado (la del despliegue y la de la auditoría) incluye el radar y le da el día por CATALOGO_HOY.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import materializar_generados as mat  # noqa: E402

_spec = importlib.util.spec_from_file_location('radar_builder_dia', ROOT / 'scripts' / 'build-radar-opportunities.py')
builder = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = builder
_spec.loader.exec_module(builder)

DATOS = ROOT / 'data' / 'radar-opportunities.json'


def _item(plazo: str, verificada: str) -> dict:
    fuente = json.loads(DATOS.read_text(encoding='utf-8'))
    base = dict(fuente['items'][0])
    base.update(id='caduca-ayer-2026', published=True, deadline=plazo, verified_at=verificada)
    return base


class PlazoAnteriorAlDia(unittest.TestCase):
    def test_plazo_de_ayer_sale_de_activas_json_e_ics(self):
        item = _item('2026-12-17', '2026-12-10')
        ayer, hoy = date(2026, 12, 17), date(2026, 12, 18)
        self.assertEqual([i['id'] for i in builder.active_items([item], ayer)], ['caduca-ayer-2026'])
        self.assertEqual(builder.active_items([item], hoy), [])
        publico = json.loads(builder.public_json([item], hoy, []))
        self.assertEqual(publico['generated_for'], '2026-12-18')
        self.assertEqual(publico['items'], [])
        self.assertEqual([i['id'] for i in publico['expired']], ['caduca-ayer-2026'])
        self.assertNotIn('caduca-ayer-2026@', builder.build_ics([item], hoy))
        self.assertIn('caduca-ayer-2026@', builder.build_ics([item], ayer))

    def test_el_dia_del_plazo_sigue_vigente(self):
        item = _item('2026-12-18', '2026-12-10')
        self.assertEqual([i['id'] for i in builder.active_items([item], date(2026, 12, 18))], ['caduca-ayer-2026'])
        self.assertEqual(builder.active_items([item], date(2026, 12, 19)), [])

    def test_ninguna_convocatoria_real_sobrevive_a_su_plazo(self):
        """Vale para todas, no solo para la de hoy: cada día caduca otra."""
        fuente = json.loads(DATOS.read_text(encoding='utf-8'))
        items = fuente['items']
        self.assertTrue(items)
        for item in items:
            plazo = date.fromisoformat(item['deadline'])
            dia_despues = plazo + timedelta(days=1)
            # verified_at no puede ser futuro respecto al día probado: se ajusta para aislar la regla del plazo.
            copia = {**item, 'published': True, 'verified_at': plazo.isoformat()}
            self.assertNotIn(copia['id'], [i['id'] for i in builder.active_items([copia], dia_despues)], copia['id'])
            self.assertNotIn(f"{copia['id']}@", builder.build_ics([copia], dia_despues), copia['id'])
            self.assertIn(copia['id'], [i['id'] for i in builder.active_items([copia], plazo)], copia['id'])


class CadenaDelDespliegue(unittest.TestCase):
    def test_materializar_incluye_el_radar_antes_de_indexar(self):
        pasos = [paso for paso in mat.CREAN_RUTAS if paso[0] == 'build-radar-opportunities.py']
        self.assertEqual(len(pasos), 1, 'el despliegue debe rehacer el radar con el día de Madrid')
        args = pasos[0]
        self.assertNotIn('--today', args, 'el día lo da site_today()/CATALOGO_HOY, no una fecha propia del paso')
        self.assertEqual(args[args.index('--out') + 1], 'convocatorias-escritores')
        self.assertNotIn('build-radar-opportunities.py', [paso[0] for paso in mat.INDEXAN])

    def test_catalogo_hoy_fija_el_dia_del_radar_publicado(self):
        entorno = {**os.environ, 'CATALOGO_HOY': '2026-12-18'}
        entorno.pop('RELOJ_ESTRICTO', None)
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run([sys.executable, str(ROOT / 'scripts' / 'build-radar-opportunities.py'), '--data', str(DATOS),
                            '--out', tmp], cwd=ROOT, env=entorno, check=True, capture_output=True, text=True, encoding='utf-8')
            publico = json.loads((Path(tmp) / 'opportunities.json').read_text(encoding='utf-8'))
            ics = (Path(tmp) / 'deadlines.ics').read_text(encoding='utf-8').replace('\r\n ', '').replace('\n ', '')
        self.assertEqual(publico['generated_for'], '2026-12-18')
        self.assertTrue(all(i['deadline'] >= '2026-12-18' for i in publico['items']))
        self.assertEqual(ics.count('BEGIN:VEVENT'), len(publico['items']))
        self.assertNotIn('diversidad-entre-piratas-2026@', ics, 'su plazo acabó el 17/12')


if __name__ == '__main__':
    unittest.main()
