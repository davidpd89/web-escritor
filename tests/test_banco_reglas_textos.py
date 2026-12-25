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


class RechazosRealesTest(unittest.TestCase):
    """Textos devueltos el 25/12 que estaban bien, y al lado lo que la regla tiene que seguir parando."""

    def errores(self, texto, sinopsis=SINOPSIS, modulo='encaje_documentado', titulo='Escritos'):
        p = {'id': 'x', 'modulos_permitidos': [{'modulo': modulo}],
             'evidencias': {'titulo': titulo, 'autores': ['Makárenko'], 'sinopsis_editorial': sinopsis}}
        return textos.errores_del_bloque(p, {'modulo': modulo, 'texto': texto, 'evidencias': ['sinopsis_editorial']})

    def test_la_palabra_dentro_de_otra(self):
        self.assertEqual(self.errores('La premisa gira en torno a unos anillos que consumen al príncipe y le obligan a buscar una aliada.'), [])
        self.assertEqual(self.errores('Combina zoología del océano, volcanes y los restos sumergidos de varios barcos hundidos en la guerra.'), [])
        self.assertEqual(self.errores('Solapa a solapa se descubre cómo trabaja el cuerpo, con una pregunta distinta en cada apertura.'), [])
        self.assertTrue(self.errores('Es una novela premiada que cuenta el regreso de dos hermanas a la casa donde nacieron las dos.'))
        self.assertTrue(self.errores('Descubre los secretos de una familia que vuelve cada verano a la casa donde empezó su historia.'))
        self.assertTrue(self.errores('La historia te sumerge en una casa donde dos hermanas vuelven a verse después de muchos años.'))

    def test_los_datos_no_son_copia_y_la_prosa_si(self):
        sinopsis = ('La antología reúne a más de 17 autores de Francia, España, Alemania e Italia. La vieja casera guarda en silencio '
                    'todas las cartas que nadie quiso abrir nunca. Ocurre en Rio de Janeiro.')
        self.assertEqual(self.errores('Reúne en un tomo a más de 17 autores de Francia, España, Alemania e Italia, con historias cortas.', sinopsis), [])
        self.assertEqual(self.errores('Once relatos llevan al lector por las calles de Río de Janeiro entre partidos de fútbol y exilio.', sinopsis), [])
        self.assertEqual(self.errores('Trae 34 mapas del siglo XX y un cuaderno con las rutas que siguieron los primeros viajeros.',
                                      'Con treinta y cuatro mapas y un cuaderno del siglo pasado.'), [])
        self.assertTrue(self.errores('Trae 35 mapas del siglo XX y un cuaderno con las rutas que siguieron los primeros viajeros.',
                                     'Con treinta y cuatro mapas y un cuaderno del siglo pasado.'))
        copia = self.errores('En esta novela la vieja casera guarda en silencio todas las cartas que nadie quiso abrir nunca, y ahí empieza.', sinopsis)
        self.assertTrue(copia[0].startswith('copia'))

    def test_lo_que_dice_la_sinopsis_no_es_una_opinion(self):
        texto = 'El texto adopta la forma de una conversación magistral entre maestro y discípula sobre el origen de los mitos.'
        self.assertEqual(self.errores(texto, 'Una conversación magistral entre maestro y discípula.'), [])
        self.assertTrue(self.errores(texto, 'Una conversación entre maestro y discípula.'))

    def test_quien_lee_tambien_es_un_cuento_infantil(self):
        self.assertEqual(self.errores('Rojo y Verde protagonizan un cuento infantil sobre las discusiones que nacen cuando todos quieren destacar.',
                                      'Rojo y Verde discuten.', 'para_quien'), [])
        self.assertEqual(self.errores('Empresarios y autónomos que deciden sobre impuestos fuera de su país tienen aquí un manual directo y breve.',
                                      'Manual de impuestos.', 'para_quien'), [])
        self.assertTrue(self.errores('Desde los 12 años, la ansiedad de Vero por no decepcionar marca esta historia que pasa en pleno curso.',
                                     'Vero no quiere decepcionar.', 'para_quien'))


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
        recuperados, siguen = banco.repasar(filas, lambda _i, _afines: PAYLOAD, textos.errores_del_bloque)
        self.assertEqual((len(recuperados), len(siguen)), (0, 1), 'el repetido se mide una vez')
        self.assertEqual(len(banco.repasar(filas, lambda _i, _afines: PAYLOAD, lambda p, x: [])[0]), 1)
        self.assertEqual(banco.repasar(filas, lambda _i, _afines: None, textos.errores_del_bloque), ([], []))


if __name__ == '__main__':
    unittest.main()
