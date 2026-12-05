#!/usr/bin/env python3
"""Recheck Lychee timeouts/transient 5xx/transport errors independently; require actual HTTP 2xx.

Third-party server faults on external hosts (expired/invalid TLS certificate, 403 to the runner) are rechecked too,
but if they persist they are reported as warnings instead of failing the job: they say nothing about our data and
kept every PR red (Coruña, Apeiron, Maeva 403s; akelarreediciones.com certificate expired on 2026-11-08)."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import json
import os
from pathlib import Path
import re
import subprocess
import time
from html import escape
from urllib.parse import urlsplit

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36'


OWN_HOSTS = ('davidportodiaz.com',)
# Lychee's wording for a certificate the site itself must renew or fix ("SSL certificate expired. Site needs to
# renew certificate"). A generic "TLS handshake failed" is not included: it stays fatal like DNS errors.
# A bad certificate, or a TLS handshake the site refuses to lychee's rustls (old ciphers; su.se on
# 2026-11-23): the other server's fault, rechecked with curl and only a warning if it persists.
CERTIFICATE = re.compile(r'\|\s*(?:SSL certificate\b|Network error: received fatal alert: HandshakeFailure\b)', re.I)


def report_lines(report: str) -> list[tuple[str, str, str]]:
    return re.findall(r'^\* \[([^\]]+)\] <([^>]+)>(.*)$', report, re.M)


def own_url(url: str) -> bool:
    host = (urlsplit(url).hostname or '').lower()
    return any(host == own or host.endswith('.' + own) for own in OWN_HOSTS)


def third_party_faults(report: str) -> dict[str, str]:
    """External URLs whose failure is the other server's fault: 403 to the runner or a bad certificate.

    Our own domain never qualifies: a 403 or an expired certificate there is our problem."""
    faults = {}
    for status, url, detail in report_lines(report):
        if not url.startswith(('https://', 'http://')) or own_url(url):
            continue
        if status == '403':
            faults[url] = 'HTTP 403 al runner'
        elif status == 'ERROR' and CERTIFICATE.search(detail):
            faults[url] = 'certificado TLS del sitio caducado o inválido'
    return faults


def timeout_urls(report: str, preexisting=lambda url: False) -> list[str]:  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    """`preexisting(url)`: enlace externo que ya estaba en la base de la PR; se recomprueba con cualquier estado (03/12)."""
    lines = report_lines(report)
    third_party = third_party_faults(report)
    # Never hide HTTP errors, unsupported URLs or an unexpected report format.
    retryable = {'TIMEOUT', '500', '502', '503', '504'}
    # Lychee reports transport failures as [ERROR] with no HTTP status. Only
    # these are as transient as a timeout (a refused/reset connection, or the
    # cached copy of an earlier one; lychee's generic "Connection failed" is the
    # connect error unesco.org gave on 2026-11-04 while serving 200 to curl);
    # the recheck still demands a real 2xx, so a host that stays down keeps
    # failing. Other [ERROR]s (DNS, TLS handshake, invalid URL) are not retried;
    # third_party_faults() above lets external 403s and certificate errors through.
    # Newer lychee prefixes them with "Network error: " (hplovecraft.com reset on 2026-11-23).
    transport = re.compile(r'\|\s*(?:Network error:\s*)?(?:Connection (?:refused|reset|closed|failed)\b|Error \(cached\)\s*$)', re.I)
    failures = [(status, url) for status, url, _ in lines]
    if not lines or any(
        not url.startswith(('https://', 'http://'))
        or (status not in retryable and not (status == 'ERROR' and transport.search(detail)) and url not in third_party
             and not preexisting(url))
        for status, url, detail in lines
    ):
        raise ValueError('Only timeout, transient 5xx or transport failures can be rechecked')
    for line in report.splitlines():
        if line.lstrip().startswith('|') and re.search(r'\b(?:Errors|Unknown|Unsupported)\b', line):
            cells = line.split('|')
            if len(cells) < 3 or not cells[2].strip().isdigit():
                raise ValueError('Unknown failure summary format')
            count = int(cells[2])
            expected = sum(status != 'TIMEOUT' for status, _ in failures) if 'Errors' in line else 0
            if count != expected:
                raise ValueError('Report contains failures not covered by the parsed transient URLs')
    return sorted({url for _, url in failures})


def check_url(url: str) -> dict:
    # A second network stack and IPv4 route, not another scan of 1,495 URLs.
    # Keep HTTP failures/redirect loops fatal; no accepted status expansion.
    result = subprocess.run([  # skipcq: BAN-B607 - curl del runner, URL como argumento
        'curl', '--ipv4', '--location', '--max-redirs', '10', '--fail',
        '--silent', '--show-error', '--connect-timeout', '10', '--max-time', '45',
        '--retry', '1', '--retry-delay', '2', '--user-agent', UA,
        '--output', os.devnull, '--write-out', '%{http_code}', '--url', url,
    ], capture_output=True, text=True, check=False, timeout=110)
    status = result.stdout.strip()
    ok = result.returncode == 0 and bool(re.fullmatch(r'2\d\d', status))
    return {'url': url, 'ok': ok, 'status': status, 'exit': result.returncode,
            'error': result.stderr.strip()[:300] if not ok else ''}


# Quarantine (2026-11-07): an external host that stays unreachable (TCP never
# answers, like uzanzaeditorial.com since 2026-11-07) kept check-links red on
# main and on every PR. Copied from lychee-action's non-blocking report
# pattern, but scoped: only exact hosts listed in .linkcheck-quarantine.json,
# reviewed by PR, for at most MAX_DAYS, and only for an unreachable host or a
# 5xx. Any HTTP 404/3xx from the curl recheck stays fatal, and so does every
# DNS/TLS-handshake/invalid-URL error (timeout_urls never lets them through);
# external 403s and bad certificates are warnings via third_party_faults. When the
# entry expires the failure is fatal again: fix the data (website_url,
# submission_url...) or renew it explicitly in a PR.
MAX_DAYS = 14


def load_quarantine(path: Path, today: date) -> dict[str, dict]:
    if not path.exists():
        return {}
    entries = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(entries, list):
        raise ValueError('Quarantine must be a JSON list')
    active = {}
    for entry in entries:
        host = entry.get('host') if isinstance(entry, dict) else None
        reason = entry.get('reason') if isinstance(entry, dict) else None
        if not isinstance(host, str) or not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', host) or not reason:
            raise ValueError(f'Invalid quarantine entry: {entry!r}')
        added, expires = date.fromisoformat(entry['added']), date.fromisoformat(entry['expires'])
        if not 0 <= (expires - added).days <= MAX_DAYS:
            raise ValueError(f'Quarantine for {host} must expire within {MAX_DAYS} days of being added')
        if added <= today <= expires:
            active[host] = entry
    return active


def quarantined(result: dict, active: dict[str, dict]) -> dict | None:
    status = str(result.get('status', ''))
    unreachable = status in ('', '000') or re.fullmatch(r'5\d\d', status)
    return active.get((urlsplit(result['url']).hostname or '').lower()) if unreachable else None


# Pre-existing links (2026-11-17): the nightly catalogue PR regenerates pages
# that already carried external links, and umbrieleditores.com (503) plus
# reddebibliotecas.castillalamancha.es (000) going down that morning left the
# whole load unpublished. A host that is down says nothing about a PR that did
# not add the link, so on a PR an unreachable/5xx external URL that already
# exists in the base tree is a warning. Links the PR introduces, our own
# domain, 404s and DNS/TLS errors stay fatal. A push to main compares with the
# previous commit (18/11: random 000s on hosts the push never touched), and the
# weekly schedule (no base ref) keeps failing, so a host that stays down is caught.
def in_base(url: str, base: str) -> bool:
    for needle in dict.fromkeys((url, escape(url, quote=False))):
        found = subprocess.run(['git', 'grep', '-q', '-F', '-e', needle, base, '--'],  # skipcq: BAN-B607 - git del runner
                               capture_output=True, check=False)
        if found.returncode == 0:
            return True
    return False


def run(report: Path, output: Path, quarantine: Path | None = None, today: date | None = None,  # skipcq: PY-R1000 heredada (P2-1)
        base: str | None = None, after_merge: bool = False) -> int:
    try:
        text = report.read_text(encoding='utf-8')
        urls = timeout_urls(text, lambda url: bool(base) and not own_url(url) and in_base(url, base or ''))
        third_party = third_party_faults(text)
        active = load_quarantine(quarantine, today or date.today()) if quarantine else {}
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f'FAIL: {error}')
        return 1

    def guarded(url):
        try:
            return check_url(url)
        except (OSError, subprocess.TimeoutExpired) as error:
            return {'url': url, 'ok': False, 'error': str(error)}

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(guarded, urls))
    # Second pass (2026-11-18): every red scan of main that morning failed on two *different* external hosts
    # answering 000 (sansilvestresalmantina, lanota-latina, fivebooks, bibalex, insolitaeditorial), all reachable
    # minutes later. That is the runner's network, not the data. An external unreachable/5xx URL gets one more
    # check after RECHECK_PAUSE seconds; only one that is still down counts. 404s, 403s and own URLs are not retried.
    pause = float(os.environ.get('RECHECK_PAUSE') or 0)
    retry = [i for i, result in enumerate(results) if not result['ok'] and not own_url(result['url'])
             and re.fullmatch(r'(?:000|5\d\d)?', str(result.get('status') or ''))]
    if retry:
        time.sleep(pause)
        with ThreadPoolExecutor(max_workers=4) as pool:
            again = list(pool.map(guarded, [results[i]['url'] for i in retry]))
        for i, result in zip(retry, again):
            if result['ok']:
                result['intermittent'] = results[i].get('status') or '000'
                results[i] = result
    warnings = []
    for result in results:
        entry = None if result['ok'] else quarantined(result, active)
        if entry:
            result['quarantine'] = entry
            warnings.append(f'- `{result["url"]}` HTTP {result.get("status") or "000"}: '
                            f'{entry["reason"]} (cuarentena hasta {entry["expires"]})')
    # 03/12: también un 404/410. El radar regenera la página de convocatorias, cuyas cerradas se conservan un año con
    # su fuente; esa fuente desaparece al cerrar el concurso (fmdva.org, 404) y el radar cayó en rojo tres noches
    # seguidas (46984378968, 46994240359, 47031173218) por enlaces que ya estaban en main y que su PR no añadía. Una
    # PR que no trae el enlace no lo arregla quedándose en rojo; el escaneo semanal (sin base) sigue siendo estricto.
    preexisting = []
    for result in results:
        if (base and not result['ok'] and 'quarantine' not in result
                and not own_url(result['url']) and in_base(result['url'], base)):
            result['preexisting'] = base
            preexisting.append(f'- `{result["url"]}` HTTP {result.get("status") or "000"}: '
                               f'el enlace ya estaba en {base}; esta PR no lo añade')
    # 05/12 (run 47498860104): www.seicho-mm.jp agotaba el tiempo desde el runner y respondía 200 en 4 s desde
    # España; el push a main quedó rojo por un enlace que su PR ya había revisado. Tras fusionar, un externo
    # inalcanzable o 5xx es la red del runner o del tercero y ponerse rojo no arregla nada: avisa. 404, DNS, TLS y
    # lo propio siguen siendo fatales, y el escaneo semanal (sin base) exige el enlace vivo.
    merged = []
    if after_merge:
        for result in results:
            if (not result['ok'] and 'quarantine' not in result and 'preexisting' not in result
                    and not own_url(result['url']) and re.fullmatch(r'(?:000|5\d\d)?', str(result.get('status') or ''))):
                result['after_merge'] = True
                merged.append(f'- `{result["url"]}` HTTP {result.get("status") or "000"}: inalcanzable desde el runner '
                              'tras fusionar; su PR ya lo revisó y el escaneo semanal lo exige')
    external = []
    for result in results:
        status = str(result.get('status') or '000')
        # The curl recheck must confirm the same fault: a 403 that now answers 404 is a gone page, not a block.
        confirmed = status == '403' if third_party.get(result['url'], '').startswith('HTTP 403') else status == '000'
        if (not result['ok'] and 'quarantine' not in result and 'preexisting' not in result
                and 'after_merge' not in result and result['url'] in third_party and confirmed):
            result['third_party'] = third_party[result['url']]
            external.append(f'- `{result["url"]}`: {result["third_party"]} (recomprobado: HTTP '
                            f'{result.get("status") or "000"})')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(results, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    for result in results:
        label = ('PASS' if result['ok'] else 'WARN quarantined' if 'quarantine' in result
                 else 'WARN preexisting' if 'preexisting' in result
                 else 'WARN after-merge' if 'after_merge' in result
                 else 'WARN third-party' if 'third_party' in result else 'FAIL')
        note = f' (primer intento HTTP {result["intermittent"]})' if 'intermittent' in result else ''
        print(f'{label} native recheck: {result["url"]} HTTP {result.get("status", "unavailable")}{note}')
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary and (warnings or external or preexisting or merged):
        with open(summary, 'a', encoding='utf-8') as handle:
            if warnings:
                handle.write('## Hosts externos en cuarentena (no bloquean hasta que caduque)\n\n' + '\n'.join(warnings) + '\n')
            if external:
                handle.write('\n## Fallos del servidor de un tercero (no bloquean; revisar el dato si persiste)\n\n'
                             + '\n'.join(external) + '\n')
            if preexisting:
                handle.write('\n## Enlaces externos caídos que ya estaban en la base (no bloquean esta PR; '
                             'el escaneo semanal los exige)\n\n' + '\n'.join(preexisting) + '\n')
            if merged:
                handle.write('\n## Externos inalcanzables tras fusionar (no bloquean main; el escaneo semanal los exige)\n\n'
                             + '\n'.join(merged) + '\n')
    for line in warnings + external + preexisting + merged:
        print(f'::warning::{line}')
    return 0 if all(result['ok'] or 'quarantine' in result or 'preexisting' in result or 'third_party' in result
                    or 'after_merge' in result for result in results) else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--report', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--quarantine', type=Path)
    parser.add_argument('--base-ref', default='', help='PR base (origin/main): links already there only warn when down')
    parser.add_argument('--after-merge', action='store_true',
                        help='push a main: un externo inalcanzable/5xx solo avisa (su PR ya lo revisó)')
    args = parser.parse_args()
    raise SystemExit(run(args.report, args.output, args.quarantine, base=args.base_ref or None,
                         after_merge=args.after_merge))
