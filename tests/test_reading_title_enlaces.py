"""«Harry Potter Y La Piedra Filosofal» → «Harry Potter y la Piedra Filosofal» (25/12/2026, 1.079 fichas publicadas)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_titles import enlaces_en_minuscula, key, tidy_title  # noqa: E402

CASOS = (
    ('Harry Potter Y La Piedra Filosofal', 'Harry Potter y la Piedra Filosofal'),
    ('La Tragedia Del Cristo', 'La Tragedia del Cristo'),
    ('Señales Y Muestras: Prólogo de Manuel Rico (POESIA)', 'Señales y Muestras: Prólogo de Manuel Rico (POESIA)'),
    ('Mi Vida En La Escuela (El Diario de Wiska)', 'Mi Vida en la Escuela (El Diario de Wiska)'),
    ('Historia De La Habana Colonial', 'Historia de La Habana Colonial'),
    ('Vivir Sin Miedo: El Arte De Decir No', 'Vivir sin Miedo: El Arte de Decir No'),
)
IGUALES = (
    'El joven que soñaba con ser El Cid Campeador: 1 (Novela Negra)', 'Generación Y', 'LUA Y KAEL: El valor de elegir',
    'Saga La Catedral del Mar', 'El nombre del viento', 'Robert De Niro', 'Viaje a La Rioja', 'ESTHER Y SU MUNDO vol. 9',
    'Fiesta en Las Vegas', 'La La Land', '',
)


class EnlacesEnMinuscula(unittest.TestCase):
    def test_baja_solo_los_enlaces(self):
        for titulo, limpio in CASOS:
            self.assertEqual(enlaces_en_minuscula(titulo), limpio)
            self.assertEqual(enlaces_en_minuscula(limpio), limpio, 'idempotente')
            self.assertEqual(tidy_title(titulo), limpio)
            self.assertEqual(key(titulo), key(limpio), 'la dirección de la ficha y la obra no cambian')

    def test_no_toca_lo_que_ya_esta_bien_ni_los_nombres(self):
        for titulo in IGUALES:
            self.assertEqual(enlaces_en_minuscula(titulo), titulo)


if __name__ == '__main__':
    unittest.main()
