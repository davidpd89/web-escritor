"""Una persona, una firma: «Sr Edel Díaz Llerena» y «Dr. Gareth Moore» (25/12/2026)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from reading_intake_core import split_authors  # noqa: E402


class FirmasConTratamiento(unittest.TestCase):
    def test_se_quita_el_senor_y_se_une_el_doctor_conocido(self):
        for firma, limpia in (('Sr Edel Díaz Llerena', 'Edel Díaz Llerena'), ('Sra. Catalina Carrasco', 'Catalina Carrasco'),
                              ('Dr. Gareth Moore', 'Gareth Moore'), ('Guy Winch Ph.D.', 'Guy Winch')):
            self.assertEqual(split_authors([firma]), [limpia])

    def test_no_toca_nombres_ni_seudonimos(self):
        for firma in ('Dr. Manuel Sans Segarra', 'Sr. Potato', 'Sri Aurobindo Ghose', 'Mr. Ed', 'Don Winslow', 'Srinivasa Rao Kumar'):
            self.assertEqual(split_authors([firma]), [firma])


if __name__ == '__main__':
    unittest.main()
