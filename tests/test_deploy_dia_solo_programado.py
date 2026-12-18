"""Deploy Pages: el job `dia` solo corre en el disparo programado (08/12).

En push esperaba 4,4 min en cola por 2 s de trabajo antes de que `build` pidiera runner. Omitido, la cadena tiene
que seguir: `build` acepta `dia` omitido y calcula el día, y quien depende de `build` pide su éxito explícito, porque
si no heredaría el «skipped» y no se publicaría nada.
"""
from pathlib import Path
import unittest

import yaml

RAIZ = Path(__file__).resolve().parents[1]


class DiaSoloProgramado(unittest.TestCase):
    def setUp(self):
        self.jobs = yaml.safe_load((RAIZ / '.github/workflows/deploy-pages.yml').read_text(encoding='utf-8'))['jobs']

    def test_dia_solo_en_schedule(self):
        self.assertEqual(self.jobs['dia']['if'], "github.event_name == 'schedule'")

    def test_build_publica_con_dia_omitido_y_respeta_el_descarte(self):
        cond = self.jobs['build']['if']
        self.assertIn('!cancelled()', cond)
        self.assertIn("needs.dia.result == 'skipped'", cond)
        self.assertIn("needs.dia.outputs.seguir == 'true'", cond)

    def test_el_dia_sale_de_dia_o_se_calcula_en_madrid(self):
        pasos = self.jobs['build']['steps']
        hoy = next(p for p in pasos if p.get('id') == 'hoy')
        self.assertIn('needs.dia.outputs.hoy', hoy['env']['DIA_HOY'])
        self.assertIn('TZ=Europe/Madrid date +%F', hoy['run'])
        texto = yaml.safe_dump(self.jobs['build'])
        self.assertNotIn('needs.dia.outputs.hoy }}', texto.replace(hoy['env']['DIA_HOY'], ''))

    def test_un_push_superado_se_cancela_antes_de_construir(self):
        """18/12: un despliegue viejo en cola volvía a publicar un commit anterior tras el más nuevo."""
        build = self.jobs['build']
        pasos = build['steps']
        nombres = [p.get('name') for p in pasos]
        i = nombres.index('Un push superado por otro no publica')
        paso = pasos[i]
        self.assertEqual(paso['if'], "github.event_name == 'push'")
        self.assertIn('merge-base --is-ancestor "$GITHUB_SHA"', paso['run'])
        self.assertIn('gh run cancel "$GITHUB_RUN_ID"', paso['run'])
        self.assertLess(i, next(j for j, p in enumerate(pasos) if p.get('id') == 'hoy'))
        self.assertEqual(build['permissions']['actions'], 'write')

    def test_quien_depende_de_build_no_hereda_el_skipped(self):
        for nombre, job in self.jobs.items():
            if 'build' in ([job['needs']] if isinstance(job.get('needs'), str) else job.get('needs') or []):
                with self.subTest(nombre):
                    self.assertIn("needs.build.result == 'success'", str(job.get('if')))
                    self.assertIn('!cancelled()', str(job.get('if')))


if __name__ == '__main__':
    unittest.main()
