import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import lote_union as lu  # noqa: E402

DIFF_A = """diff --git a/scripts/requirements.txt b/scripts/requirements.txt
--- a/scripts/requirements.txt
+++ b/scripts/requirements.txt
@@ -1,2 +1,3 @@
 requests==2.32.3
+httpx==0.28.1
-lxml==5.2
+lxml==5.3
"""

DIFF_B = """--- a/package.json
+++ b/package.json
@@ -3,3 +3,4 @@
   "devDependencies": {
-    "pa11y": "^8.0.0"
+    "pa11y": "^8.0.0",
+    "playwright": "^1.50.0"
   }
"""


class LoteUnion(unittest.TestCase):
    def test_added_lines_ignore_headers_braces_and_trailing_comma(self):
        self.assertEqual(lu.anadidas(DIFF_A), {'httpx==0.28.1', 'lxml==5.3'})
        self.assertEqual(lu.anadidas(DIFF_B), {'"pa11y": "^8.0.0"', '"playwright": "^1.50.0"'})

    def test_lote_that_regenerated_requirements_loses_a_dependency(self):
        por_pr = {1: {'scripts/requirements.txt': lu.anadidas(DIFF_A)},
                  2: {'package.json': lu.anadidas(DIFF_B)}}
        lote = {'scripts/requirements.txt': 'requests==2.32.3\nlxml==5.3\n',
                'package.json': '{\n  "devDependencies": {\n    "pa11y": "^8.0.0",\n'
                                '    "playwright": "^1.50.0"\n  }\n}\n'}
        self.assertEqual(lu.perdidas(por_pr, lote), [(1, 'scripts/requirements.txt', 'httpx==0.28.1')])

    def test_complete_union_passes(self):
        por_pr = {1: {'scripts/requirements.txt': lu.anadidas(DIFF_A)}}
        lote = {'scripts/requirements.txt': 'requests==2.32.3\nhttpx==0.28.1\nlxml==5.3\n'}
        self.assertEqual(lu.perdidas(por_pr, lote), [])

    def test_hash_pinned_lote_keeps_dependency_and_comments_do_not_count(self):
        diff = '+# pytest: contratos\n+pytest==9.0.3\n+-r base.txt\n'
        self.assertEqual(lu.anadidas(diff), {'pytest==9.0.3'})
        lote = {'scripts/requirements.txt': 'pytest==9.0.3 \\\n    --hash=sha256:abc\n    # via -r x.in\n'}
        self.assertEqual(lu.perdidas({1: {'scripts/requirements.txt': lu.anadidas(diff)}}, lote), [])

    def test_dependency_file_pattern(self):
        for f in ('scripts/requirements.txt', 'scripts/requirements-telegram.in', 'package.json'):
            self.assertTrue(lu.ES_DEPENDENCIAS.search(f), f)
        for f in ('scripts/requirements_check.py', 'docs/package.json.md'):
            self.assertFalse(lu.ES_DEPENDENCIAS.search(f), f)

    def test_stale_asset_version_in_committed_page(self):
        declaradas, regex = lu._check_versiones()
        css = 'reading-catalogue.css'
        actual = declaradas[css]
        vieja = str(int(actual) - 1)
        paginas = {'atlas-literario/index.html': f'<link rel="stylesheet" href="/assets/{css}?v={vieja}">',
                   'ok/index.html': f'<link rel="stylesheet" href="/assets/{css}?v={actual}">',
                   'sin/index.html': f'<link rel="stylesheet" href="/assets/{css}">'}
        self.assertEqual(lu.versiones_desfasadas(declaradas, regex, paginas),
                         [('atlas-literario/index.html', css, vieja, actual)])

    def test_declared_versions_read_from_ref_text(self):
        texto = (Path(__file__).resolve().parents[1] / 'scripts' / 'check-asset-versions.py').read_text(encoding='utf-8')
        self.assertEqual(lu.declaradas_en(texto), lu._check_versiones()[0])
        self.assertEqual(lu.declaradas_en('x = 0'), {})

    def test_refs_reject_options_and_ranges(self):
        for ref in ('HEAD', 'origin/main', 'origin/lote/ci-auditoria-2026-12-07', 'HEAD~1', 'main@{1}'):
            self.assertEqual(lu.ref_git(ref), ref)
        for ref in ('--upload-pack=x', '-n', 'a..b', 'a b', '', 'x;rm'):
            with self.assertRaises(lu.argparse.ArgumentTypeError, msg=ref):
                lu.ref_git(ref)

    def test_git_rejects_arguments_outside_the_closed_alphabet(self):
        for arg in ('a b', 'x;rm', '$(id)', 'a\nb', ''):
            with self.assertRaises(ValueError):
                lu._git('show', arg)


if __name__ == '__main__':
    unittest.main()
