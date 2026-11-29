"""Un despliegue con más de 10.000 URL cambiadas avisa de todas a IndexNow, en lotes; ninguna se recorta.

El máximo es por petición: recortar perdía para siempre las fichas no enviadas y las bajas, que no están en el sitemap."""
import argparse
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('indexnow', ROOT / 'scripts/indexnow.py')
indexnow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(indexnow)
KEY = '0123456789abcdef'


class LotesTest(unittest.TestCase):
    def derive(self, before, after):
        routes = {'before': before, 'after': after}
        with mock.patch.object(indexnow, 'registry_routes', side_effect=lambda p: routes[p.name]), \
             mock.patch.object(indexnow, 'artifact_digest', side_effect=lambda dist, src: f'{dist.name}:{src}'):
            return indexnow.derive_changed_urls(Path('before'), Path('before'), Path('after'), Path('after'))

    def submit(self, n, results):
        with tempfile.TemporaryDirectory() as d:
            urls = [f'{indexnow.ORIGIN}/l{i:05d}/' for i in range(n)]
            (Path(d) / 'urls.json').write_text(json.dumps({'urls': urls}), encoding='utf-8')
            (Path(d) / f'{KEY}.txt').write_text(KEY, encoding='utf-8')
            args = argparse.Namespace(url_file=f'{d}/urls.json', key_file=f'{d}/{KEY}.txt', dry_run=False,
                                      endpoint='https://example.invalid/', retries=0, timeout=1)
            with mock.patch.object(indexnow, 'submit_payload', side_effect=results) as send:
                rc = indexnow.cmd_submit(args)
        return rc, [u for c in send.call_args_list for u in c.args[0]['urlList']], urls, send.call_count

    def test_large_change_set_keeps_every_url_including_deletions(self):
        before = {f'/l{i:05d}/': f'b{i}' for i in range(12000)}
        urls, counts = self.derive(before | {'/borrada/': 'x'}, before | {'/nueva/': 'n'})
        self.assertEqual((len(urls), counts), (12002, {'added': 1, 'modified': 12000, 'deleted': 1}))
        self.assertIn(indexnow.ORIGIN + '/borrada/', urls)

    def test_batches_cover_everything_once(self):
        for n, calls in ((10000, 1), (10001, 2), (20000, 2)):
            with self.subTest(n=n):
                rc, sent, urls, count = self.submit(n, [(200, '')] * calls)
                self.assertEqual((rc, sent, count), (0, urls, calls))

    def test_a_failed_batch_is_red_but_the_rest_are_sent(self):
        for bad in ((429, 'slow'), RuntimeError('red')):
            with self.subTest(bad=bad):
                rc, sent, urls, count = self.submit(20001, [bad, (202, ''), (200, '')])
                self.assertEqual((rc, sent, count), (1, urls, 3))

    def test_small_change_set_is_untouched(self):
        urls, _ = self.derive({'/a/': 'a'}, {'/a/': 'a', '/b/': 'b'})
        self.assertEqual(urls, [indexnow.ORIGIN + '/a/', indexnow.ORIGIN + '/b/'])


if __name__ == '__main__':
    unittest.main()
