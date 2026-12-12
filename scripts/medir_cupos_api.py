"""Pasada real con fichas del catálogo; evidencia saneada, sin publicar ni abrir navegador.

No estima un cupo diario a partir de un 429 por minuto. Continúa tras Retry-After
hasta un límite diario explícito, un error o el agotamiento de candidatos.
"""
import argparse
import importlib.util
import json
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import texto_proveedores as api

ROOT = Path(__file__).resolve().parents[1]


def utc():
    return datetime.now(timezone.utc).isoformat()


def quota_evidence(provider, headers, body):
    """Extrae solo campos de cuota conocidos; nunca conserva el cuerpo ni mensajes."""
    result = {'headers': {k.lower(): v for k, v in headers.items()
                          if k.lower().startswith('x-ratelimit-') or k.lower() == 'retry-after'},
              'daily': False, 'violations': []}
    try:
        error = json.loads(body).get('error', {})
    except (ValueError, AttributeError):
        error = {}
    if not isinstance(error, dict):
        error = {}
    if provider == 'gemini':
        for detail in error.get('details', []):
            if not isinstance(detail, dict):
                continue
            if detail.get('@type', '').endswith('QuotaFailure'):
                for violation in detail.get('violations', []):
                    safe = {k: violation[k] for k in ('quotaMetric', 'quotaId', 'quotaValue') if k in violation}
                    result['violations'].append(safe)
                    # El identificador de cuota es estructurado y distingue minuto/día.
                    result['daily'] |= bool(re.search(r'per.?day', str(safe), re.I))
    if provider == 'groq':
        # Groq expresa la dimensión únicamente en message. Extraer la etiqueta
        # documenta la evidencia; ningún texto arbitrario decide una espera.
        message = error.get('message', '')
        match = re.search(r'(tokens|requests) per day \((TPD|RPD)\)', message, re.I)
        if match:
            result['daily'] = True
            result['dimension'] = match[2].upper()
            for name in ('Limit', 'Used', 'Requested'):
                number = re.search(r'\b' + name + r'\s*[:=]?\s*(\d+)', message, re.I)
                if number:
                    result[name.lower()] = int(number[1])
    return result


class StopMeasurement(Exception):
    pass


class Meter:
    def __init__(self, provider, directory):
        self.provider, self.directory = provider, directory
        self.env = api.cargar_env()
        self.report = {'provider': provider, 'started_utc': utc(), 'requests_ok': 0,
                       'model': self.env.get(provider.upper() + '_MODEL',
                                             'gemini-flash-latest' if provider == 'gemini' else 'openai/gpt-oss-120b'),
                       'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0,
                       'useful_completion_tokens': 0, 'saved': 0, 'rejected': 0,
                       'http_429': 0, 'first_429': None, 'daily_429': None,
                       'token_usefulness': 'completion_tokens de respuestas con al menos un bloque validado; no tokens de bloques aislados',
                       'status': 'running'}
        self.original_post = api._post
        self.last_usage = {}

    def persist(self):
        api_path = self.directory / 'summary.json'
        api_path.parent.mkdir(parents=True, exist_ok=True)
        api_path.write_text(json.dumps(self.report, ensure_ascii=False, indent=2), encoding='utf-8')

    def post(self, url, body, headers, timeout=180):
        while True:
            req = urllib.request.Request(url, json.dumps(body).encode(),
                                         {'Content-Type': 'application/json', 'User-Agent': 'texto-proveedores/1.0', **headers})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    data, cab = json.load(response), dict(response.headers)
                usage = data.get('usageMetadata') if self.provider == 'gemini' else data.get('usage')
                usage = usage or {}
                self.last_usage = {
                    'prompt_tokens': usage.get('promptTokenCount', 0) if self.provider == 'gemini' else usage.get('prompt_tokens', 0),
                    'completion_tokens': usage.get('candidatesTokenCount', 0) if self.provider == 'gemini' else usage.get('completion_tokens', 0),
                    'total_tokens': usage.get('totalTokenCount', 0) if self.provider == 'gemini' else usage.get('total_tokens', 0)}
                self.last_usage = {k: v or 0 for k, v in self.last_usage.items()}
                self.report['requests_ok'] += 1
                for key, value in self.last_usage.items():
                    self.report[key] += value
                self.report['last_headers'] = quota_evidence(self.provider, cab, '')['headers']
                self.persist()
                return data, cab
            except urllib.error.HTTPError as error:
                raw, cab = error.read().decode(errors='replace'), dict(error.headers)
                if error.code != 429:
                    self.report.update(status='http_error', http_status=error.code)
                    self.report['error_flags'] = {name: marker in raw.lower() for name, marker in
                                                  [('cloudflare', 'cloudflare'), ('blocked', 'blocked'),
                                                   ('invalid_key', 'invalid api key'), ('access_denied', 'access denied')]}
                    raise StopMeasurement() from None
                event = {'utc': utc(), **quota_evidence(self.provider, cab, raw),
                         'wait_seconds': api._espera(cab, raw),
                         'requests_ok': self.report['requests_ok'],
                         'total_tokens': self.report['total_tokens'],
                         'useful_completion_tokens': self.report['useful_completion_tokens']}
                self.report['http_429'] += 1
                if self.report['first_429'] is None:
                    self.report['first_429'] = event
                if event['daily']:
                    self.report.update(status='daily_429', daily_429=event)
                    self.persist()
                    raise StopMeasurement() from None
                self.report['last_429'] = event
                self.persist()
                print(f"{self.provider}: 429 transitorio/no clasificado; espera {event['wait_seconds']:.1f}s", flush=True)
                time.sleep(event['wait_seconds'])

    def run(self):
        self.persist()
        spec = importlib.util.spec_from_file_location('reading_texts_measure', ROOT / 'scripts/reading-texts.py')
        reading = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reading)
        data = reading.catalogue_store.load(ROOT / 'data/reading-catalogue.json')
        out = self.directory / 'out'
        state = {}
        api._post = self.post
        try:
            # Candidatos de la pasada fijados una vez: no repetir libros para gastar cuota.
            reading.catalogue.index_categories(data)
            candidates = list(reading.published(data))
            while candidates:
                books = reading.next_batch(candidates, set(), 1, out=out)
                if not books:
                    self.report['status'] = 'reserved_candidates'
                    break
                ids = {book['id'] for book in books}
                candidates = [b for b in candidates if b['id'] not in ids]
                try:
                    with reading.mantener_reservas(out, ids):
                        payloads = [reading.payload(data, b) for b in books]
                        payloads = [p for p in payloads if p['modulos_permitidos']]
                        if not payloads:
                            continue
                        by_id = {p['id']: p for p in payloads}

                        def send(question, _port, _wait, follow_up):
                            message, transcript, turn = question, '', 0
                            while message:
                                try:
                                    answer, _usage, _headers = api.PROVEEDORES[self.provider][0](self.env, transcript + message, 8192)
                                except StopMeasurement:
                                    return  # conserva las fichas ya absorbidas antes del límite
                                rows = reading.extract_json(answer) or []
                                accepted = any(reading.validate_text(by_id[r['id']], r)[0]
                                               for r in rows if isinstance(r, dict) and r.get('id') in by_id)
                                if accepted:
                                    self.report['useful_completion_tokens'] += self.last_usage['completion_tokens']
                                turn += 1
                                transcript = question + '\nÚltima respuesta:\n' + answer + '\n'
                                message = follow_up(answer, turn)
                                self.persist()

                        rows = reading.converse(payloads, state, 0, 3, send=send)
                        saved, rejected = reading.save_results(payloads, rows, state, out=out,
                                                               origen=f'{self.provider}-api-medicion')
                        self.report['saved'] += saved
                        self.report['rejected'] += rejected
                        reading.write_json(self.directory / 'state.json', state)
                        print(f'{self.provider}: lote {saved} guardados, {rejected} rechazados', flush=True)
                        self.persist()
                        if self.report['status'] != 'running':
                            break
                finally:
                    reading.liberar(out, ids)
            else:
                self.report['status'] = 'candidates_exhausted'
        except StopMeasurement:
            pass
        except Exception as error:
            self.report.update(status='error', error_type=type(error).__name__)
        finally:
            api._post = self.original_post
            self.report['ended_utc'] = utc()
            self.persist()
        print(json.dumps(self.report, ensure_ascii=False), flush=True)
        return 0 if self.report['status'] == 'daily_429' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider', choices=['groq', 'gemini'])
    parser.add_argument('--run', default='initial', help='identificador local de intento; no sobrescribe evidencia')
    args = parser.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+', args.run):
        parser.error('--run solo admite letras, números, guion y guion bajo')
    directory = ROOT / '.local/cupos-api' / args.provider / args.run
    if (directory / 'summary.json').exists():
        parser.error('ese intento ya existe; usa un --run nuevo para conservarlo')
    raise SystemExit(Meter(args.provider, directory).run())
