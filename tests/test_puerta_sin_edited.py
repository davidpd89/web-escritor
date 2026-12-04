"""Editar título o cuerpo no relanza la puerta obligatoria; los marcadores de salto de CI se vigilan aparte.

La puerta escuchaba `edited` y, con la misma concurrency, cancelaba la ejecución en curso y la repetía entera
(~115 min) por retocar el título. Un job saltado dentro de la puerta no vale: un obligatorio saltado cuenta como
aprobado. Por eso la comprobación de título/cuerpo va en su propio workflow, que sí escucha `edited`.
"""
import unittest
from pathlib import Path

import yaml

WF = Path(__file__).resolve().parents[1] / '.github' / 'workflows'


def _tipos(nombre):
    datos = yaml.safe_load((WF / nombre).read_text(encoding='utf-8'))
    on = datos.get('on', datos.get(True))
    return set(on['pull_request']['types']), datos


class PuertaSinEdited(unittest.TestCase):
    def test_la_puerta_no_escucha_edited(self):
        tipos, _ = _tipos('required-merge-gate.yml')
        self.assertNotIn('edited', tipos)
        self.assertTrue({'opened', 'synchronize', 'reopened'} <= tipos)

    def test_los_marcadores_escuchan_edited_y_usan_el_mismo_script(self):
        tipos, datos = _tipos('pr-marcadores.yml')
        self.assertTrue({'opened', 'synchronize', 'reopened', 'edited'} <= tipos)
        pasos = [p.get('run', '') for job in datos['jobs'].values() for p in job['steps']]
        self.assertTrue(any('scripts/check-no-skip-ci-markers.py' in r for r in pasos))
        self.assertEqual(datos['concurrency']['cancel-in-progress'], True)

    def test_el_agregador_corre_siempre(self):
        _, datos = _tipos('required-merge-gate.yml')
        agregador = datos['jobs']['required-merge-gate']
        # `!cancelled()` lo deja saltado al cancelar el run, y un obligatorio saltado cuenta como aprobado.
        self.assertEqual(agregador['if'].replace(' ', ''), '${{always()}}')
        exigidos = ' '.join(str(v) for p in agregador['steps'] for v in p.get('env', {}).values())
        for job in agregador['needs']:
            self.assertIn(f'needs.{job}.result', exigidos, f'el agregador no exige el resultado de {job}')


if __name__ == '__main__':
    unittest.main()
