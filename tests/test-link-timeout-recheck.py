#!/usr/bin/env python3
import importlib.util
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('recheck', ROOT/'scripts/recheck-link-timeouts.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
url = 'https://example.org/bases.pdf'
report = f'| Errors | 0 |\n| Unknown | 0 |\n| Unsupported | 0 |\n* [TIMEOUT] <{url}>\n* [TIMEOUT] <{url}>\n'
assert module.timeout_urls(report) == [url]
assert module.timeout_urls('| Errors | 1 |\n## Errors per input\n### Errors in page.html\n* [503] <https://example.org/busy>') == ['https://example.org/busy']
for invalid in ['', '* [404] <https://example.org/missing>', '* [301] <https://example.org/loop>', '* [500] <file:///private>', report+'* [403] <https://example.org/blocked>', report.replace('Errors | 0','Errors | 1')]:
    try:
        module.timeout_urls(invalid)
        raise AssertionError('must not accept non-timeout failures or unknown output')
    except ValueError:
        pass
# Transport [ERROR]s from the 2026-11-02 weekly scan: retried, still need 2xx.
refused = ('| Errors | 2 |\n'
           '* [ERROR] <https://example.org/bases/> (at 924:88) | Connection refused - server may be down or port blocked\n'
           '* [ERROR] <https://example.org/originales/> (at 200:100) | Error (cached)\n')
assert module.timeout_urls(refused) == ['https://example.org/bases/', 'https://example.org/originales/']
assert module.timeout_urls(refused.replace('\n', '\r\n')) == ['https://example.org/bases/', 'https://example.org/originales/']
# lychee's generic connect error (unesco.org, 2026-11-04 full scan).
failed = '| Errors | 1 |\n* [ERROR] <https://www.unesco.org/en/creative-cities> (at 132:3253) | Connection failed. Check network connectivity and firewall settings\n'
assert module.timeout_urls(failed) == ['https://www.unesco.org/en/creative-cities']
for invalid in ['| Errors | 1 |\n* [ERROR] <https://example.org/x> | Failed to resolve DNS name',
                '| Errors | 1 |\n* [ERROR] <https://example.org/x> | TLS handshake failed',
                '| Errors | 1 |\n* [ERROR] <https://example.org/x> | Connection refusedness',
                '| Errors | 1 |\n* [ERROR] <https://example.org/x> | Connection failedover',
                '| Errors | 1 |\n* [ERROR] <https://example.org/x>',
                '| Errors | 1 |\n* [ERROR] <file:///x> | Connection refused',
                refused.replace('Errors | 2', 'Errors | 3')]:
    try:
        module.timeout_urls(invalid)
        raise AssertionError('only transport [ERROR]s may be rechecked')
    except ValueError:
        pass
for code, status, expected in [(0,'200',True),(0,'204',True),(22,'404',False),(0,'301',False),(28,'000',False),(1,'200',False)]:
    with patch.object(module.subprocess, 'run', return_value=SimpleNamespace(returncode=code,stdout=status,stderr='')) as execute:
        assert module.check_url(url)['ok'] is expected
        args = execute.call_args.args[0]
        assert '--fail' in args and '--location' in args and '--ipv4' in args
        assert args[-2:] == ['--url',url]
# Quarantine (2026-11-07): exact host, <=14 days, only unreachable/5xx.
import io, json, os, tempfile
from contextlib import redirect_stdout
from datetime import date
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    def run_with(entries, results, today=date(2026, 11, 10)):
        (tmp/'q.json').write_text(json.dumps(entries), encoding='utf-8')
        report = '| Errors | 0 |\n' + ''.join(f'* [TIMEOUT] <{r["url"]}>\n' for r in results)
        (tmp/'out.md').write_text(report, encoding='utf-8')
        by_url = {r['url']: r for r in results}
        with patch.object(module, 'check_url', side_effect=lambda u: dict(by_url[u])), patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(tmp/'summary.md')}), redirect_stdout(io.StringIO()):
            return module.run(tmp/'out.md', tmp/'res.json', tmp/'q.json', today)
    entry = {'host': 'down.example.org', 'reason': 'TCP sin respuesta', 'added': '2026-11-07', 'expires': '2026-11-21'}
    down = {'url': 'https://down.example.org/manuscritos/', 'ok': False, 'status': '000', 'exit': 28}
    assert run_with([entry], [down]) == 0
    saved = json.loads((tmp/'res.json').read_text(encoding='utf-8'))
    assert saved[0]['quarantine']['host'] == 'down.example.org'
    assert 'down.example.org/manuscritos/' in (tmp/'summary.md').read_text(encoding='utf-8')
    assert run_with([entry], [dict(down, status='503', exit=22)]) == 0
    assert run_with([], [down]) == 1, 'without quarantine an unreachable host fails'
    assert run_with([entry], [down], today=date(2026, 11, 22)) == 1, 'expired quarantine fails again'
    assert run_with([entry], [dict(down, status='404', exit=22)]) == 1, 'a 4xx is never quarantined'
    assert run_with([entry], [dict(down, status='301', exit=47)]) == 1, 'redirect loops are never quarantined'
    assert run_with([entry], [dict(down, url='https://sub.down.example.org/x')]) == 1, 'host must match exactly'
    assert run_with([entry], [dict(down, url='https://down.example.org.evil.test/x')]) == 1
    other = {'url': 'https://other.example.org/', 'ok': False, 'status': '000', 'exit': 28}
    assert run_with([entry], [down, other]) == 1, 'quarantine never covers other hosts'
    for bad in [dict(entry, expires='2026-11-22'), dict(entry, expires='2026-11-06'), dict(entry, host='*.example.org'),
                dict(entry, host='https://down.example.org'), dict(entry, reason=''), dict(entry, added=20261107),
                {k: v for k, v in entry.items() if k != 'expires'}, 'down.example.org']:
        assert run_with([bad], [down]) == 1, f'invalid quarantine must fail: {bad!r}'
    (tmp/'q.json').write_text('{not json', encoding='utf-8')
    with redirect_stdout(io.StringIO()):
        assert module.run(tmp/'out.md', tmp/'res.json', tmp/'q.json') == 1
# Third-party server faults (2026-11-08, akelarreediciones.com certificate expired): external 403 and bad
# certificates are rechecked and, if they persist, only warn. Our own domain and every other error stay fatal.
cert = ('| Errors | 2 |\n'
        '* [ERROR] <https://www.akelarreediciones.com/> (at 200:351) | SSL certificate expired. Site needs to renew certificate\n'
        '* [403] <https://www.maeva.es/> (at 10:5) | Forbidden\n')
assert module.timeout_urls(cert) == ['https://www.akelarreediciones.com/', 'https://www.maeva.es/']
assert module.third_party_faults(cert) == {'https://www.akelarreediciones.com/': 'certificado TLS del sitio caducado o inválido',
                                           'https://www.maeva.es/': 'HTTP 403 al runner'}
for invalid in ['| Errors | 1 |\n* [403] <https://davidportodiaz.com/x/>',
                '| Errors | 1 |\n* [403] <https://www.davidportodiaz.com/x/>',
                '| Errors | 1 |\n* [ERROR] <https://davidportodiaz.com/> | SSL certificate expired. Site needs to renew certificate',
                '| Errors | 1 |\n* [403] <file:///x>',
                '| Errors | 1 |\n* [401] <https://example.org/x>',
                cert.replace('Errors | 2', 'Errors | 3')]:
    try:
        module.timeout_urls(invalid)
        raise AssertionError(f'own-domain faults, other 4xx and unknown counts stay fatal: {invalid!r}')
    except ValueError:
        pass
import io, json, os, tempfile
from contextlib import redirect_stdout
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    def run_report(report, results):
        (tmp/'out.md').write_text(report, encoding='utf-8')
        by_url = {r['url']: r for r in results}
        with patch.object(module, 'check_url', side_effect=lambda u: dict(by_url[u])), patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(tmp/'summary.md')}), redirect_stdout(io.StringIO()):
            return module.run(tmp/'out.md', tmp/'res.json')
    expired = {'url': 'https://www.akelarreediciones.com/', 'ok': False, 'status': '000', 'exit': 60}
    blocked = {'url': 'https://www.maeva.es/', 'ok': False, 'status': '403', 'exit': 22}
    assert run_report(cert, [expired, blocked]) == 0, 'third-party faults warn, never fail'
    saved = {r['url']: r for r in json.loads((tmp/'res.json').read_text(encoding='utf-8'))}
    assert saved['https://www.maeva.es/']['third_party'] == 'HTTP 403 al runner'
    assert 'akelarreediciones.com' in (tmp/'summary.md').read_text(encoding='utf-8')
    assert run_report(cert, [dict(expired, ok=True, status='200', exit=0), dict(blocked, ok=True, status='200', exit=0)]) == 0
    assert run_report(cert, [expired, dict(blocked, status='404')]) == 1, 'a 403 that rechecks as 404 is a gone page'
    assert run_report(cert, [dict(expired, status='404', exit=22), blocked]) == 1, 'a fixed certificate serving 404 fails'
    timeout = '| Errors | 0 |\n* [TIMEOUT] <https://example.org/slow>\n'
    assert run_report(timeout, [{'url': 'https://example.org/slow', 'ok': False, 'status': '404', 'exit': 22}]) == 1, \
        'a timeout that rechecks as 404 still fails'
# Lychee's "Network error:" wording (2026-11-23): a reset is transport, a refused TLS handshake is the site's fault.
net = ('| Errors | 2 |\n'
       '* [ERROR] <https://hplovecraft.com/> (at 183:2167) | Network error: Connection reset by peer (os error 104)\n'
       '* [ERROR] <https://www2.philosophy.su.se/wikforss/> (at 183:1597) | Network error: received fatal alert: HandshakeFailure\n')
assert module.timeout_urls(net) == ['https://hplovecraft.com/', 'https://www2.philosophy.su.se/wikforss/']
assert module.third_party_faults(net) == {'https://www2.philosophy.su.se/wikforss/': 'certificado TLS del sitio caducado o inválido'}
for invalid in ['| Errors | 1 |\n* [ERROR] <https://example.org/> | Network error: dns error: failed to lookup address',
                '| Errors | 1 |\n* [ERROR] <https://davidportodiaz.com/> | Network error: received fatal alert: HandshakeFailure']:
    try:
        module.timeout_urls(invalid)
        raise AssertionError(f'DNS and own-domain TLS stay fatal: {invalid!r}')
    except ValueError:
        pass
# Pre-existing links: on a PR, a down external host whose URL is already in the base tree only warns.
import subprocess
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    git = lambda *a: subprocess.run(['git', '-C', str(tmp), *a], check=True, capture_output=True)
    git('init', '-q'); git('config', 'user.email', 't@t'); git('config', 'user.name', 't')
    (tmp/'page.html').write_text('<a href="https://www.umbrieleditores.com/">U</a>'
                                 '<a href="https://x.example/q?a=1&amp;b=2">Q</a>', encoding='utf-8')
    git('add', '.'); git('commit', '-qm', 'base'); git('branch', 'base')
    report = '\n'.join(['| Errors | 3 |', '* [503] <https://www.umbrieleditores.com/>',
                        '* [503] <https://x.example/q?a=1&b=2>', '* [503] <https://nuevo.example/>', ''])
    (tmp/'out.md').write_text(report, encoding='utf-8')
    down = lambda u: {'url': u, 'ok': False, 'status': '503', 'exit': 22}
    def run_pr(base, results=None):
        by_url = results or {}
        cwd = os.getcwd(); os.chdir(tmp)
        try:
            with patch.object(module, 'check_url', side_effect=lambda u: dict(by_url.get(u) or down(u))), \
                 patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(tmp/'summary.md')}), redirect_stdout(io.StringIO()):
                return module.run(tmp/'out.md', tmp/'res.json', base=base)
        finally:
            os.chdir(cwd)
    assert run_pr('base') == 1, 'a down host the PR adds still fails'
    saved = {r['url']: r for r in json.loads((tmp/'res.json').read_text(encoding='utf-8'))}
    assert saved['https://www.umbrieleditores.com/']['preexisting'] == 'base'
    assert saved['https://x.example/q?a=1&b=2']['preexisting'] == 'base', 'HTML-escaped hrefs count as present'
    assert 'preexisting' not in saved['https://nuevo.example/']
    ok = {'https://nuevo.example/': {'url': 'https://nuevo.example/', 'ok': True, 'status': '200', 'exit': 0}}
    assert run_pr('base', ok) == 0, 'only pre-existing links down: the PR (the nightly load) is not blocked'
    assert run_pr(None, ok) == 1, 'without a base (push/schedule on main) a down host stays fatal'
    gone = dict(ok, **{'https://www.umbrieleditores.com/': {'url': 'https://www.umbrieleditores.com/', 'ok': False,
                                                           'status': '404', 'exit': 22}})
    # 03/12: el radar cayó tres noches por fuentes 404 de convocatorias cerradas que ya estaban en main.
    assert run_pr('base', gone) == 0, 'a pre-existing link that answers 404 only warns on a PR that does not add it'
    assert run_pr(None, gone) == 1, 'without a base a 404 stays fatal'
    # El informe de lychee con un 404 ya presente en la base llega a recomprobarse; uno nuevo sigue siendo fatal.
    (tmp/'out.md').write_text('| Errors | 1 |\n* [404] <https://www.umbrieleditores.com/> | Rejected status code: 404\n',
                              encoding='utf-8')
    assert run_pr('base', gone) == 0, 'a 404 already in the base is rechecked, not rejected as unrecheckable'
    (tmp/'out.md').write_text('| Errors | 1 |\n* [404] <https://nuevo.example/> | Rejected status code: 404\n',
                              encoding='utf-8')
    assert run_pr('base', {'https://nuevo.example/': {'url': 'https://nuevo.example/', 'ok': False, 'status': '404',
                                                      'exit': 22}}) == 1, 'a 404 the PR adds fails'
# Second pass: an external host the runner could not reach is checked once more before it counts (main, 18/11).
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    report = '| Errors | 0 |\n* [TIMEOUT] <https://www.bibalex.org/>\n'
    (tmp/'out.md').write_text(report, encoding='utf-8')
    def run_seq(*answers):
        calls = []
        def fake(url):
            calls.append(url)
            return dict(answers[min(len(calls), len(answers)) - 1], url=url)
        with patch.object(module, 'check_url', side_effect=fake), patch.object(module.time, 'sleep') as nap, \
                patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(tmp/'summary.md'), 'RECHECK_PAUSE': '120'}), \
                redirect_stdout(io.StringIO()) as out:
            code = module.run(tmp/'out.md', tmp/'res.json')
        return code, len(calls), nap.call_args_list, out.getvalue()
    down, up = {'ok': False, 'status': '000', 'exit': 28}, {'ok': True, 'status': '200', 'exit': 0}
    code, calls, naps, out = run_seq(down, up)
    assert (code, calls) == (0, 2) and naps[0].args == (120.0,), 'a blip of the runner network clears on the second pass'
    assert 'primer intento HTTP 000' in out
    assert run_seq(down, down)[:2] == (1, 2), 'a host still down after the pause stays fatal on main'
    assert run_seq({'ok': False, 'status': '503', 'exit': 22}, up)[:2] == (0, 2), '5xx gets the second pass too'
    assert run_seq({'ok': False, 'status': '404', 'exit': 22}, up)[:2] == (1, 1), 'a 404 is never retried'
# After merge (push to main): the PR already checked its links; an unreachable/5xx host only warns (05/12, seicho-mm.jp).
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    (tmp/'out.md').write_text('| Errors | 0 |\n* [TIMEOUT] <https://new.example/>\n', encoding='utf-8')
    def run_am(answer, after_merge):
        with patch.object(module, 'check_url', side_effect=lambda u: dict(answer, url=u)), \
                patch.object(module.time, 'sleep'), \
                patch.dict(os.environ, {'GITHUB_STEP_SUMMARY': str(tmp/'summary.md')}), \
                redirect_stdout(io.StringIO()) as out:
            code = module.run(tmp/'out.md', tmp/'res.json', after_merge=after_merge)
        return code, out.getvalue()
    unreachable = {'ok': False, 'status': '000', 'exit': 28}
    code, out = run_am(unreachable, True)
    assert code == 0 and 'after-merge' in out, 'after merge an unreachable external host only warns'
    assert run_am({'ok': False, 'status': '503', 'exit': 22}, True)[0] == 0, 'a 5xx after merge only warns'
    assert run_am({'ok': False, 'status': '404', 'exit': 22}, True)[0] == 1, 'a 404 stays fatal after merge'
    assert run_am(unreachable, False)[0] == 1, 'without --after-merge (weekly scan) an unreachable host stays fatal'
# The committed quarantine itself must be valid.
module.load_quarantine(ROOT/'.linkcheck-quarantine.json', date.today())
print('PASS link timeout recheck: only actual 2xx clears timeout/transport errors; HTTP errors, loops and unknown reports stay fatal; quarantine only excuses listed unreachable hosts until it expires')
