"""check-editorial-facts recorre los ficheros seguidos por git, no el disco entero (05/12)."""
import importlib.util
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ef", ROOT / "scripts/check-editorial-facts.py")
ef = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ef)


class Recorrido(unittest.TestCase):
    def test_con_git_no_baja_por_el_disco(self):
        with mock.patch.object(ef, "git_tracked_files", return_value={"editorial-facts.json", "no-existe.html"}), \
             mock.patch.object(Path, "rglob", side_effect=AssertionError("rglob con git")):
            rels = [rel for rel, _text in ef.public_text_files()]
        self.assertEqual(rels, ["editorial-facts.json"])

    def test_sin_git_recorre_el_disco(self):
        with mock.patch.object(ef, "git_tracked_files", return_value=set()), \
             mock.patch.object(Path, "rglob", return_value=iter([ef.ROOT / "editorial-facts.json"])) as rg:
            rels = [rel for rel, _text in ef.public_text_files()]
        rg.assert_called_once_with("*")
        self.assertEqual(rels, ["editorial-facts.json"])


if __name__ == "__main__":
    unittest.main()
