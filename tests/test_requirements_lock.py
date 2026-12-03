"""requirements.lock (con hashes, para regenerar-pr.yml) fija las mismas versiones que requirements.txt (03/12)."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fijadas(texto):
    return {m.group(1).lower().replace('_', '-'): m.group(2)
            for m in re.finditer(r'^([A-Za-z0-9_.-]+)==([^\s;\\]+)', texto, re.M)}


class RequirementsLockTest(unittest.TestCase):
    def test_lock_al_dia_con_requirements(self):
        req = fijadas((ROOT / 'scripts/requirements.txt').read_text(encoding='utf-8'))
        lock_texto = (ROOT / 'scripts/requirements.lock').read_text(encoding='utf-8')
        lock = fijadas(lock_texto)
        for nombre, version in req.items():
            self.assertEqual(lock.get(nombre), version,
                             f'{nombre}: regenera scripts/requirements.lock (comando en su primera línea)')
        self.assertTrue(all('--hash=sha256:' in bloque for bloque in lock_texto.split('==')[1:]))


if __name__ == '__main__':
    unittest.main()
