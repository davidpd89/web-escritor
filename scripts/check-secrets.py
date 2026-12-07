#!/usr/bin/env python3
"""Lightweight secret scanner for tracked files.

Scans tracked files for patterns likely to be API keys (sk-..., sk-proj-...)
and reports redacted matches. Intended for manual use before commits.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..', 'scripts'))
import arbol_publicado  # noqa: E402  (árbol publicado: versionado + generado en disco)
import re
import subprocess
import sys
from pathlib import Path

# The (?<![A-Za-z0-9_-]) guard makes "sk-" match only at a token boundary. Without
# it the pattern fired inside ordinary words and URLs: a Codrops link containing
# "svg-mask-transitions-...-scrolltrigger" matched on the "sk-" of "mask", which
# left the scanner failing on a false positive and therefore unusable in CI.
patterns = [
    re.compile(r'(?<![A-Za-z0-9_-])sk-[A-Za-z0-9_-]{20,}'),
    re.compile(r'(?<![A-Za-z0-9_-])sk-proj-[A-Za-z0-9_-]{10,}'),
    # Brevo (newsletter) issues keys with this prefix; the site uses Brevo.
    re.compile(r'(?<![A-Za-z0-9_-])xkeysib-[A-Za-z0-9_-]{32,}'),
    # match only if OPENAI_API_KEY has a value (non-empty) to avoid false positives in .env.example
    re.compile(r'OPENAI_API_KEY\s*=\s*\S+')
]

def git_tracked_files():
    try:
        return arbol_publicado.listar(Path('.'))
    except (OSError, subprocess.CalledProcessError):
        return []

def scan_file(path):
    try:
        with open(path, 'r', encoding='utf-8', errors='ignore') as f:
            for i, line in enumerate(f, start=1):
                for pat in patterns:
                    m = pat.search(line)
                    if m:
                        s = m.group(0)
                        redacted = s[:6] + '...' + s[-4:]
                        print(f"POSSIBLE SECRET: {path}:{i}: {redacted}")
                        return 1
    except Exception:
        return 0
    return 0

def main():
    files = git_tracked_files()
    found = 0
    for f in files:
        found += scan_file(f)
    if found:
        print('\nSecrets scanning failed.')
        sys.exit(2)
    print('No obvious secrets found in tracked files.')

if __name__ == '__main__':
    main()
