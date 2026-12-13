"""Lectura local de uso; no modifica cuentas, sesiones ni ia.ps1. Salida sin prompts."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import re


def instant(value):
    try:
        return datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(timezone.utc)
    except (ValueError, AttributeError, TypeError):
        return None


def rows(path):
    with path.open(encoding='utf-8', errors='replace') as stream:
        for line in stream:
            try:
                yield json.loads(line)
            except ValueError:
                errors['lineas_incompletas'] += 1


def text_content(message):
    content = message.get('content', '')
    if isinstance(content, str):
        return content
    return '\n'.join(c.get('text', '') for c in content if isinstance(c, dict) and c.get('type') in ('text', 'input_text', 'output_text'))


def signature(text):
    # Algunos JSONL ya contienen U+FFFD donde el log UTF-16 conserva la tilde.
    return re.sub(r'[^\x00-\x7f]', '?', ' '.join(text.split()))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--since', default='2026-12-10T23:00:00Z')
parser.add_argument('--until', default=datetime.now(timezone.utc).isoformat())
parser.add_argument('--out', default='.ci/cuota-medicion-2026-12-12.json')
args = parser.parse_args()
start, end = instant(args.since), instant(args.until)
assert start and end and start < end
home = Path('C:/Users/pblac')
errors = Counter()
accounts = [('samuel', '.claude-samuel/projects'), ('cuenta2', '.claude-cuenta2/projects'), ('codex', '.codex/sessions')]
logs = {}
for path in (home / 'ia/logs').glob('*.log'):
    if path.stat().st_mtime >= start.timestamp():
        raw = path.read_bytes()
        encoding = 'utf-16' if raw.startswith((b'\xff\xfe', b'\xfe\xff')) else 'utf-8-sig'
        logs[path.name] = signature(raw.decode(encoding, errors='replace'))
sessions = []
seen = set()
for account, rel in accounts:
    paths = sorted(p for p in (home / rel).rglob('*.jsonl') if p.stat().st_mtime >= start.timestamp())
    for path in paths:
        data = list(rows(path))
        meta = next((r.get('payload', {}) for r in data if r.get('type') == 'session_meta'), {})
        cwd = meta.get('cwd') or next((r.get('cwd') for r in data if r.get('cwd')), '')
        if 'web-escritor' not in cwd.lower() and 'web-escritor' not in str(path).lower():
            continue
        sid = meta.get('id') or path.stem
        title = next((r.get('aiTitle') for r in reversed(data) if r.get('aiTitle')), '')
        stats = Counter()
        calls = Counter()
        messages = {}
        request_ids = set()
        matches = set()
        times = []
        context_sizes = []
        command_counts = Counter()
        command_classes = Counter()
        models = Counter()
        for row in data:
            when = instant(row.get('timestamp'))
            if not when or not start <= when <= end:
                continue
            kind = row.get('type')
            payload = row.get('payload', {})
            msg = row.get('message', {})
            if kind == 'api-request':
                request_ids.add(row.get('id'))
            if kind == 'assistant' and msg.get('usage'):
                mid = msg.get('id')
                if not mid:
                    errors['mensaje_sin_id'] += 1
                    continue
                u = msg['usage']
                models[msg.get('model', '?')] += 1
                current = messages.setdefault(mid, Counter())
                for field in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens', 'output_tokens'):
                    current[field] = max(current[field], u.get(field, 0))
                for block in msg.get('content', []):
                    if isinstance(block, dict) and block.get('type') == 'tool_use':
                        calls[block.get('name', '?')] += 1
                        command = (block.get('input') or {}).get('command', '')
                        if command:
                            command_counts[command] += 1
                            for label, pattern in [('checks_github', r'gh\s+(pr\s+(checks|view)|run\s+(list|view)|api)'), ('esperas', r'\bsleep\b|Start-Sleep'), ('navegador', r'playwright|msedge|connectOverCDP'), ('git', r'\bgit\s')]:
                                if re.search(pattern, command):
                                    command_classes[label] += 1
                text = text_content(msg).strip()
                if len(text) > 100:
                    for log, body in logs.items():
                        if signature(text)[:100] in body:
                            matches.add(log)
                times.append(when.isoformat())
            if kind == 'token_usage_record':
                rid = payload.get('response_id')
                if not rid:
                    errors['codex_sin_response_id'] += 1
                    continue
                if rid in seen:
                    errors['respuestas_codex_duplicadas_omitidas'] += 1
                    continue
                seen.add(rid)
                u = payload['usage']
                stats['requests'] += 1
                stats['fresh_input'] += u.get('input_tokens', 0) - u.get('cached_input_tokens', 0)
                stats['cache_read'] += u.get('cached_input_tokens', 0)
                stats['cache_write'] += u.get('cache_write_input_tokens', 0)
                stats['output'] += u.get('output_tokens', 0)
                stats['reasoning_in_output'] += u.get('reasoning_output_tokens', 0)
                context_sizes.append(u.get('input_tokens', 0))
                times.append(when.isoformat())
            if kind == 'response_item' and payload.get('type') in ('function_call', 'custom_tool_call'):
                calls[payload.get('name', '?')] += 1
                command = payload.get('input') or payload.get('arguments') or ''
                if isinstance(command, str):
                    command_counts[command] += 1
                    for label, pattern in [('checks_github', r'gh\s+(pr\s+(checks|view)|run\s+(list|view)|api)'), ('esperas', r'\bsleep\b|Start-Sleep'), ('navegador', r'playwright|msedge|connectOverCDP'), ('git', r'\bgit\s')]:
                        if re.search(pattern, command):
                            command_classes[label] += 1
            if kind == 'response_item' and payload.get('role') == 'assistant':
                text = text_content(payload).strip()
                if len(text) > 100:
                    for log, body in logs.items():
                        if signature(text)[:100] in body:
                            matches.add(log)
        for mid, u in messages.items():
            if mid in seen:
                errors['mensajes_claude_duplicados_omitidos'] += 1
                continue
            seen.add(mid)
            stats['requests'] += 1
            stats['fresh_input'] += u['input_tokens']
            stats['cache_write'] += u['cache_creation_input_tokens']
            stats['cache_read'] += u['cache_read_input_tokens']
            stats['output'] += u['output_tokens']
            context_sizes.append(sum(u[k] for k in ('input_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')))
        if not stats['requests']:
            continue
        stats['total'] = sum(stats[k] for k in ('fresh_input', 'cache_write', 'cache_read', 'output'))
        sessions.append({'account': account, 'session': sid, 'title': title, 'cwd': cwd,
                         'parent_session': meta.get('parent_thread_id'), 'thread_source': meta.get('thread_source'),
                         'source': str(path.relative_to(home)), 'first': min(times), 'last': max(times),
                         'stats': dict(stats), 'api_request_records': len(request_ids),
                         'tools': dict(calls), 'logs': sorted(matches), 'models': dict(models),
                         'context_mean': round(sum(context_sizes) / len(context_sizes)), 'context_max': max(context_sizes),
                         'commands_repeated_exactly': sum(n - 1 for n in command_counts.values()),
                         'command_classes': dict(command_classes)})
sessions.sort(key=lambda r: r['stats']['total'], reverse=True)
result = {'since_utc': start.isoformat(), 'until_utc': end.isoformat(), 'sessions': sessions,
          'logs_examined': sorted(logs), 'diagnostics': dict(errors),
          'method': 'Claude: max por campo y message.id, suma de ids unicos; Codex: usage por response_id unico, sin sumar token_count acumulados. Peticiones = respuestas con uso, no todos los intentos HTTP. Tokens de razonamiento ya incluidos en output. Sin tarifas ni conversion a porcentaje de cuota.'}
Path(args.out).write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
for row in sessions[:18]:
    s = row['stats']
    print(json.dumps({'account': row['account'], 'session': row['session'], 'title': row['title'], 'stats': s, 'context_mean': row['context_mean'], 'repeated': row['commands_repeated_exactly'], 'command_classes': row['command_classes'], 'logs': row['logs']}, ensure_ascii=False))
print(json.dumps({'sessions': len(sessions), 'logs': len(logs), 'diagnostics': errors}, ensure_ascii=False))
