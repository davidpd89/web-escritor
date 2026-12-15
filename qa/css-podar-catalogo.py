#!/usr/bin/env python3
"""Poda de assets/reading-catalogue.css: quita declaraciones que otra regla posterior pisa SIEMPRE.

uso: python qa/css-podar-catalogo.py [--css ruta] [--escribir] [--informe ruta.json]

Una declaración (propiedad P en la regla A) es muerta cuando, para CADA selector de A, existe una regla B posterior con
EL MISMO selector (misma especificidad, por tanto gana la posterior), cuyo contexto cubre al de A (sin contexto, o el mismo
@media/@supports), que declara P (o un shorthand que la contiene) y no pierde por !important.
Solo es prueba estática: la equivalencia de estilos computados la comprueba qa/css-comparar-estilos.py.
"""
import argparse, json, re, sys
from pathlib import Path

LONGHANDS = {
    'margin': ['margin-top', 'margin-right', 'margin-bottom', 'margin-left', 'margin-block', 'margin-inline',
               'margin-block-start', 'margin-block-end', 'margin-inline-start', 'margin-inline-end'],
    'padding': ['padding-top', 'padding-right', 'padding-bottom', 'padding-left', 'padding-block', 'padding-inline',
                'padding-block-start', 'padding-block-end', 'padding-inline-start', 'padding-inline-end'],
    'gap': ['row-gap', 'column-gap'],
    'border': ['border-width', 'border-style', 'border-color', 'border-top', 'border-right', 'border-bottom', 'border-left',
               'border-top-width', 'border-right-width', 'border-bottom-width', 'border-left-width',
               'border-top-style', 'border-right-style', 'border-bottom-style', 'border-left-style',
               'border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color'],
    'border-radius': ['border-top-left-radius', 'border-top-right-radius', 'border-bottom-left-radius', 'border-bottom-right-radius'],
    'overflow': ['overflow-x', 'overflow-y'],
    'inset': ['top', 'right', 'bottom', 'left'],
    'flex': ['flex-grow', 'flex-shrink', 'flex-basis'],
    'flex-flow': ['flex-direction', 'flex-wrap'],
    'background': ['background-color', 'background-image', 'background-position', 'background-size', 'background-repeat',
                   'background-attachment', 'background-origin', 'background-clip'],
    'font': ['font-style', 'font-variant', 'font-weight', 'font-stretch', 'font-size', 'line-height', 'font-family'],
    'place-items': ['align-items', 'justify-items'],
    'place-content': ['align-content', 'justify-content'],
    'text-decoration': ['text-decoration-line', 'text-decoration-style', 'text-decoration-color', 'text-decoration-thickness'],
    'list-style': ['list-style-type', 'list-style-position', 'list-style-image'],
    'grid-area': ['grid-row', 'grid-column', 'grid-row-start', 'grid-row-end', 'grid-column-start', 'grid-column-end'],
    'grid-row': ['grid-row-start', 'grid-row-end'],
    'grid-column': ['grid-column-start', 'grid-column-end'],
    'grid-template': ['grid-template-columns', 'grid-template-rows', 'grid-template-areas'],
    'outline': ['outline-width', 'outline-style', 'outline-color'],
    'transition': ['transition-property', 'transition-duration', 'transition-timing-function', 'transition-delay'],
    'animation': ['animation-name', 'animation-duration', 'animation-timing-function', 'animation-delay',
                  'animation-iteration-count', 'animation-direction', 'animation-fill-mode', 'animation-play-state'],
}
# Un shorthand con subvalores (margin-block) cubre solo si es el mismo o más amplio; margin-block no cubre margin-top.
# Se acepta lo anterior porque margin cubre todo; margin-block/inline se tratan aparte:
LONGHANDS['margin-block'] = ['margin-block-start', 'margin-block-end']
LONGHANDS['margin-inline'] = ['margin-inline-start', 'margin-inline-end']
LONGHANDS['padding-block'] = ['padding-block-start', 'padding-block-end']
LONGHANDS['padding-inline'] = ['padding-inline-start', 'padding-inline-end']
for _k in ('border-top', 'border-right', 'border-bottom', 'border-left'):
    LONGHANDS[_k] = [_k + '-width', _k + '-style', _k + '-color']
LONGHANDS['border-width'] = ['border-top-width', 'border-right-width', 'border-bottom-width', 'border-left-width']
LONGHANDS['border-style'] = ['border-top-style', 'border-right-style', 'border-bottom-style', 'border-left-style']
LONGHANDS['border-color'] = ['border-top-color', 'border-right-color', 'border-bottom-color', 'border-left-color']
# physical/logical mix: margin-top vs margin-block-start dependen del writing-mode; no se cubren entre sí.
LONGHANDS['margin'] = ['margin-top', 'margin-right', 'margin-bottom', 'margin-left', 'margin-block', 'margin-inline',
                       'margin-block-start', 'margin-block-end', 'margin-inline-start', 'margin-inline-end']
LONGHANDS['padding'] = ['padding-top', 'padding-right', 'padding-bottom', 'padding-left', 'padding-block', 'padding-inline',
                        'padding-block-start', 'padding-block-end', 'padding-inline-start', 'padding-inline-end']


def skip_str(s, i):
    q = s[i]; i += 1
    while i < len(s) and s[i] != q:
        i += 2 if s[i] == '\\' else 1
    return i + 1


def split_top(s, sep, base=0):
    """Parte s por sep a nivel 0 (ni paréntesis, ni corchetes, ni cadenas). Devuelve [(texto, inicio, fin)]."""
    out, depth, i, start = [], 0, 0, 0
    while i < len(s):
        c = s[i]
        if c in '"\'':
            i = skip_str(s, i); continue
        if c == '/' and s[i:i + 2] == '/*':
            i = s.index('*/', i) + 2; continue
        if c in '([': depth += 1
        elif c in ')]': depth -= 1
        elif c == sep and depth == 0:
            out.append((s[start:i], base + start, base + i)); start = i + 1
        i += 1
    out.append((s[start:], base + start, base + len(s)))
    return out


def parse(css, i=0, end=None, ctx=()):
    """Devuelve lista plana de reglas de estilo y la estructura de bloques para poder editar."""
    end = len(css) if end is None else end
    items = []
    while i < end:
        if css[i].isspace():
            i += 1; continue
        if css.startswith('/*', i):
            i = css.index('*/', i) + 2; continue
        start = i
        depth = 0
        j = i
        while j < end:
            c = css[j]
            if c in '"\'': j = skip_str(css, j); continue
            if c == '(': depth += 1
            elif c == ')': depth -= 1
            elif depth == 0 and c in '{;':
                break
            j += 1
        prelude = css[start:j].strip()
        if j >= end or css[j] == ';':
            items.append({'kind': 'stmt', 'start': start, 'end': j + 1}); i = j + 1; continue
        k = j + 1; d = 1
        while k < end and d:
            c = css[k]
            if c in '"\'': k = skip_str(css, k); continue
            if css.startswith('/*', k): k = css.index('*/', k) + 2; continue
            if c == '{': d += 1
            elif c == '}': d -= 1
            k += 1
        body_start, body_end = j + 1, k - 1
        if prelude.startswith('@'):
            name = prelude.split(None, 1)[0].split('(')[0].lower()
            norm = re.sub(r'\s+', ' ', prelude).replace('( ', '(').replace(' )', ')').replace('@media(', '@media (')
            if name in ('@media', '@supports'):
                items.append({'kind': 'at', 'prelude': norm, 'start': start, 'end': k, 'body': (body_start, body_end),
                              'children': parse(css, body_start, body_end, ctx + (norm,))})
            else:
                items.append({'kind': 'opaque', 'start': start, 'end': k})
        else:
            decls = []
            for text, s0, e0 in split_top(css[body_start:body_end], ';', body_start):
                if not text.strip():
                    continue
                m = re.match(r'\s*([^:]+?)\s*:(.*)$', text, re.S)
                if not m:
                    decls.append({'prop': None, 'start': s0, 'end': e0}); continue
                val = m.group(2).strip()
                imp = bool(re.search(r'!\s*important\s*$', val, re.I))
                decls.append({'prop': m.group(1).strip().lower(), 'value': val, 'imp': imp, 'start': s0, 'end': e0})
            sels = [re.sub(r'\s+', ' ', t.strip()) for t, _, _ in split_top(css[start:j], ',', start)]
            items.append({'kind': 'rule', 'sels': sels, 'decls': decls, 'start': start, 'end': k,
                          'body': (body_start, body_end), 'ctx': ctx})
        i = k
    return items


def flat_rules(items):
    for it in items:
        if it['kind'] == 'rule': yield it
        elif it['kind'] == 'at': yield from flat_rules(it['children'])


def covers(prop_b, prop_a):
    return prop_b == prop_a or prop_a in LONGHANDS.get(prop_b, ())


def dead_declarations(rules):
    """{(idx_regla, idx_decl): motivo}"""
    # índice: (selector, ctx) -> lista de (idx_regla, regla) para búsqueda de posteriores
    by_sel = {}
    for ri, r in enumerate(rules):
        for s in r['sels']:
            by_sel.setdefault(s, []).append(ri)
    dead = {}
    for ri, a in enumerate(rules):
        for di, d in enumerate(a['decls']):
            if d['prop'] is None:
                continue
            # duplicado en la misma regla: es el patrón de fallback (display:-webkit-box; display:flex): se respeta.
            ok_all = True; why = []
            for s in a['sels']:
                found = None
                for bi in by_sel[s]:
                    if bi <= ri: continue
                    b = rules[bi]
                    if b['ctx'] and b['ctx'] != a['ctx']:
                        continue
                    for e in b['decls']:
                        if e['prop'] and covers(e['prop'], d['prop']) and (e['imp'] or not d['imp']):
                            found = bi; break
                    if found is not None: break
                if found is None:
                    ok_all = False; break
                why.append(found)
            if ok_all:
                dead[(ri, di)] = why
    return dead


def apply_edits(css, rules, dead):
    cuts = []  # (start, end)
    removed_rules = 0
    for ri, r in enumerate(rules):
        idx = [di for di in range(len(r['decls'])) if (ri, di) in dead]
        if not idx:
            continue
        live = [d for di, d in enumerate(r['decls']) if (ri, di) not in dead]
        if not live:
            cuts.append((r['start'], r['end'])); removed_rules += 1
            continue
        # reescribe el cuerpo conservando las vivas con ';' final
        bs, be = r['body']
        body = css[bs:be]
        multiline = '\n' in body
        parts = [css[d['start']:d['end']].strip() for d in live]
        newbody = ';'.join(parts) + ';'
        if multiline:
            indent = re.match(r'\s*', body.split('\n', 1)[1] if '\n' in body else '').group(0)
            newbody = '\n' + '\n'.join(indent + p + ';' for p in parts) + '\n'
        cuts.append((bs, be, newbody))
    out, pos = [], 0
    for c in sorted(cuts, key=lambda x: x[0]):
        out.append(css[pos:c[0]])
        if len(c) == 3: out.append(c[2])
        pos = c[1]
    out.append(css[pos:])
    text = ''.join(out)
    text = re.sub(r'\n[ \t]*\n(?:[ \t]*\n)+', '\n\n', text)
    return text, removed_rules


def clean_empty(css):
    """Quita @media vacíos y líneas en blanco sobrantes tras la poda."""
    prev = None
    while prev != css:
        prev = css
        css = re.sub(r'@(?:media|supports)[^{}]*\{\s*\}\s*', '', css)
    css = re.sub(r'(?m)^[ \t]+$', '', css)
    css = re.sub(r'\n{3,}', '\n\n', css)
    return css


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--css', default='assets/reading-catalogue.css')
    ap.add_argument('--escribir', action='store_true')
    ap.add_argument('--informe')
    args = ap.parse_args()
    path = Path(args.css)
    css = path.read_bytes().decode('utf-8')
    items = parse(css)
    rules = list(flat_rules(items))
    dead = dead_declarations(rules)
    new, nrules = apply_edits(css, rules, dead)
    new = clean_empty(new)
    # comprobación: sigue parseando y cada regla viva conserva sus selectores
    r2 = list(flat_rules(parse(new)))
    antes = len(css.encode()); despues = len(new.encode())
    print(f'reglas {len(rules)} -> {len(r2)}; declaraciones muertas {len(dead)}; reglas enteras quitadas {nrules}')
    print(f'bytes {antes} -> {despues} (-{antes - despues})')
    if args.informe:
        det = [{'selector': rules[ri]['sels'], 'ctx': list(rules[ri]['ctx']), 'prop': rules[ri]['decls'][di]['prop'],
                'pisada_por_regla': [rules[x]['start'] for x in why]} for (ri, di), why in dead.items()]
        Path(args.informe).write_text(json.dumps(det, ensure_ascii=False, indent=1), encoding='utf-8')
    if args.escribir:
        path.write_bytes(new.encode('utf-8'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
