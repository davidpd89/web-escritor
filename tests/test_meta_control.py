"""Contratos de concurrencia con procesos reales, sin navegador ni servicio externo."""
import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from meta_control import Control, file_lock, merge_json, retry_after, worker_state


def hold_lease(root, ready, stop):
    with Control(19283, root).worker():
        ready.set()
        stop.wait(20)


def write_opinions(path, start, prefix):
    start.wait(20)
    for i in range(20):
        merge_json(Path(path), {f'{prefix}-{i}': i})


class Concurrency(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.control = Control(19283, self.root)

    def test_worker_state_does_not_overwrite_another_worker_or_legacy(self):
        base = self.root / 'state.json'
        a = worker_state(base, 'meta', 1)
        b = worker_state(base, 'meta', 2)
        merge_json(base, {'legacy': 1})
        merge_json(a, {'a': 1})
        merge_json(b, {'b': 1})
        self.assertEqual(json.loads(base.read_text()), {'legacy': 1})
        self.assertEqual(json.loads(a.read_text()), {'a': 1})
        self.assertEqual(json.loads(b.read_text()), {'b': 1})

    def test_two_processes_merge_all_opinions_without_lost_updates(self):
        start = multiprocessing.Event()
        path = self.root / 'opinions'
        processes = [multiprocessing.Process(target=write_opinions, args=(str(path), start, prefix))
                     for prefix in ('a', 'b')]
        for process in processes:
            process.start()
            self.addCleanup(self.stop_process, process)
        start.set()
        for process in processes:
            process.join(20)
            self.assertEqual(process.exitcode, 0)
        self.assertEqual(len(json.loads(path.read_text())), 40)
        self.assertFalse(list(self.root.glob('*.tmp')))

    @staticmethod
    def stop_process(process):
        if process.is_alive():
            process.terminate()
        process.join(5)

    def test_foreign_active_worker_blocks_restart_idle_close_and_watchdog(self):
        ready, stop = multiprocessing.Event(), multiprocessing.Event()
        process = multiprocessing.Process(target=hold_lease, args=(str(self.root), ready, stop))
        process.start()
        self.addCleanup(self.stop_process, process)
        self.assertTrue(ready.wait(15))
        close = mock.Mock(return_value=True)
        with self.control.worker() as own:
            self.assertFalse(self.control.when_idle(close, exclude=own))
            self.assertFalse(self.control.when_idle(close))
            close.assert_not_called()
        stop.set()
        process.join(10)
        self.assertTrue(self.control.when_idle(close))

    def test_killed_worker_releases_lease_without_waiting_for_expiry(self):
        ready, stop = multiprocessing.Event(), multiprocessing.Event()
        process = multiprocessing.Process(target=hold_lease, args=(str(self.root), ready, stop))
        process.start()
        self.addCleanup(self.stop_process, process)
        self.assertTrue(ready.wait(15))
        process.terminate()
        process.join(10)
        self.assertTrue(self.control.when_idle(lambda: True))
        self.assertFalse(list(self.control.browser.glob('*.lease')))

    def test_global_pause_reaches_other_ports_and_cannot_be_shortened(self):
        other = Control(19284, self.root)
        self.control.pause(7200, clock=lambda: 100)
        other.pause(10, clock=lambda: 101)
        self.assertEqual(other.remaining(clock=lambda: 200), 7100)
        self.assertEqual(other.remaining(clock=lambda: 7301), 0)

    def test_retry_after_seconds_http_date_and_fallback(self):
        self.assertEqual(retry_after('7200', now=0), 7200)
        self.assertEqual(retry_after('Thu, 01 Jan 1970 02:00:00 GMT', now=10), 7190)
        self.assertEqual(retry_after('bad'), 10800)

    def test_http_429_is_recorded_and_blocks_before_opening_browser(self):
        import meta_web
        response = mock.Mock(status=429)
        response.all_headers.return_value = {'retry-after': '7200'}
        with mock.patch.dict(os.environ, {'META_CONTROL_DIR': str(self.root)}):
            meta_web._limite_http(response, self.control)
            with mock.patch.object(meta_web, 'abrir_edge') as open_browser:
                # Sin Playwright instalado en CI: no debe llegar a conectarse.
                import types
                module = types.ModuleType('playwright.sync_api')
                module.sync_playwright = mock.Mock()
                with mock.patch.dict(sys.modules, {'playwright.sync_api': module}):
                    send = meta_web.make_send(19284)
                with self.assertRaises(meta_web.SinCupo):
                    send('test', None, 1, lambda *_: None)
                open_browser.assert_not_called()


class ReplaceRetryTest(unittest.TestCase):
    def test_transient_access_denied_is_retried_and_persistent_one_raises(self):
        import meta_control
        real = os.replace
        calls = []

        def flaky(src, dst):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(5, 'Acceso denegado')
            return real(src, dst)

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / 'cache.json'
            with mock.patch.object(meta_control.os, 'replace', flaky), mock.patch.object(meta_control.time, 'sleep'):
                meta_control.atomic_json(target, {'a': 1})
            self.assertEqual(json.loads(target.read_text(encoding='utf-8')), {'a': 1})
            self.assertEqual(len(calls), 3)
            denied = mock.Mock(side_effect=PermissionError(5, 'Acceso denegado'))
            with mock.patch.object(meta_control.os, 'replace', denied), mock.patch.object(meta_control.time, 'sleep'):
                with self.assertRaises(PermissionError):
                    meta_control.atomic_json(target, {'a': 2})
            self.assertEqual(denied.call_count, 8)
            self.assertEqual(list(Path(tmp).glob('*.tmp')), [])


if __name__ == '__main__':
    unittest.main()
