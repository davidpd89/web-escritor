"""El banco de reglas: lo que se devuelve a las IA se guarda y se puede volver a pasar por las reglas."""
import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import banco_reglas_textos as banco  # noqa: E402

spec = importlib.util.spec_from_file_location('reading_texts_banco', ROOT / 'scripts/reading-texts.py')
textos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(textos)

SINOPSIS = ('Dmitry Chasovennikov reúne los escritos de Makárenko en la traducción de J. Rodríguez, revisada por A. López. '
            'El libro repasa los acuerdos del Fondo Monetario Internacional con cada país.')
PAYLOAD = {'id': 'x', 'modulos_permitidos': [{'modulo': 'encaje_documentado'}],
           'evidencias': {'titulo': 'Escritos', 'autores': ['Makárenko'], 'sinopsis_editorial': SINOPSIS}}


def bloque(texto):
    return {'modulo': 'encaje_documentado', 'texto': texto, 'evidencias': ['sinopsis_editorial']}


class ReglasTest(unittest.TestCase):
    def test_las_iniciales_no_cierran_frase(self):
        texto = ('Chasovennikov ordena los escritos. La traducción es de J. Rodríguez y la revisó A. López. Cada texto lleva fecha. '
                 'Sirve de consulta.')
        self.assertNotIn('más de cuatro frases', textos.validate_block(PAYLOAD, bloque(texto)))
        self.assertIn('más de cuatro frases', textos.validate_block(PAYLOAD, bloque(texto + ' Trae notas. Y un índice.')))

    def test_una_sigla_vale_si_su_nombre_esta_en_la_evidencia(self):
        def nombres(sigla):
            texto = f'Chasovennikov dedica una parte a los acuerdos que cada país firma con el {sigla}, con sus fechas y cláusulas.'
            return [e for e in textos.validate_block(PAYLOAD, bloque(texto)) if e.startswith('nombres')]
        self.assertEqual(nombres('FMI'), [])
        self.assertEqual(nombres('BCE'), ['nombres sin respaldo: BCE'])


class BancoTest(unittest.TestCase):
    def test_lo_devuelto_se_guarda_y_se_vuelve_a_medir(self):
        malo, bueno = bloque('Corto.'), bloque('Chasovennikov ordena los escritos de Makárenko por su fecha y explica en qué escuela nació cada uno.')
        with tempfile.TemporaryDirectory() as tmp:
            carpeta = Path(tmp) / 'rechazos'
            textos.apuntar_rechazos(PAYLOAD, {'id': 'x', 'bloques': [malo, bueno, malo]}, carpeta)
            textos.apuntar_rechazos(PAYLOAD, {'id': 'x', 'bloques': [bueno]}, carpeta)
            filas = banco.cargar(carpeta, 1)
        self.assertEqual([f['bloque']['texto'] for f in filas], ['Corto.', 'Corto.'])
        self.assertTrue(filas[0]['motivo'])
        json.dumps(filas)
        recuperados, siguen = banco.repasar(filas, lambda _i: PAYLOAD, textos.errores_del_bloque)
        self.assertEqual((len(recuperados), len(siguen)), (0, 1), 'el repetido se mide una vez')
        self.assertEqual(len(banco.repasar(filas, lambda _i: PAYLOAD, lambda p, x: [])[0]), 1)
        self.assertEqual(banco.repasar(filas, lambda _i: None, textos.errores_del_bloque), ([], []))


if __name__ == '__main__':
    unittest.main()
