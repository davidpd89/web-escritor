"""El palmarés entero de un premio literario, año a año, lo tenga o no el catálogo: data/reading-premios-palmares.json.

Solo los premios con `palmares` en config/premios-literarios.json: aquellos cuya lista de ganadores en Wikidata está casi
completa (se repasaron uno a uno el 02/01/2027). En los demás faltan demasiados años para llamarlo palmarés.

`palmares`: {'idioma': lengua del título cuando la obra no lo tiene en español, 'compartidos': años con más de un ganador
de verdad, 'quitar': [[año, QID]] de finalistas o fechas erróneas, 'poner': [[año, QID o null, nombre, obra o null]] de los
que Wikidata no tiene o tiene mal, comprobados en otra fuente, 'obras': {año: título} de las que Wikidata calla, tomadas
de Wikipedia}. Un año con dos ganadores que no está en `compartidos`
se resuelve solo si Wikidata distingue a uno; si no, ese año se queda sin dar.

Uso: python scripts/palmares_premios.py [--forzar]
"""
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import premios_libros  # noqa: E402

DIAS = 60  # se fallan una vez al año, repartidos por todos los meses
AISLADA = 15  # una primera fila a más de estos años de la siguiente es una fecha mal puesta
CONSULTA = (
    'PREFIX p: <http://www.wikidata.org/prop/> PREFIX ps: <http://www.wikidata.org/prop/statement/> '
    'PREFIX pq: <http://www.wikidata.org/prop/qualifier/> PREFIX prov: <http://www.w3.org/ns/prov#> '
    'SELECT ?s ?w ?a ?y ?o ?au ?hum ?r ?rank WHERE { VALUES ?a { %s } ?s ps:P166 ?a . ?w p:P166 ?s . ?s wikibase:rank ?rank . '
    'OPTIONAL { ?w wdt:P31 wd:Q5 . BIND(1 AS ?hum) } OPTIONAL { ?s pq:P585 ?y } OPTIONAL { ?s pq:P1686 ?o } '
    'OPTIONAL { ?w wdt:P50 ?au } OPTIONAL { ?s prov:wasDerivedFrom ?r } }')


def _elegidos(conf):
    return [p for p in conf['premios'] if p.get('palmares') is not None]


def _qid(valor):
    return valor if re.fullmatch('Q[0-9]+', str(valor)) else None  # «valor desconocido» llega como una dirección


def _titulo(nombre):
    return re.sub('( [(][^()]+[)])+$', '', nombre).rstrip('.') if nombre else None  # «Ilión (novela)»


def _ganadores(filas, hoy):
    """De las filas de un premio: ({año: {persona: {'refs', 'obra'}}}, {año: {obra: autores}})."""
    personas, obras = {}, {}
    for f in filas:
        anio = str(f.get('y') or '')[:4]
        if not anio.isdigit() or int(anio) > hoy.year or 'Deprecated' in str(f.get('rank')):
            continue
        if f.get('hum'):
            x = personas.setdefault(anio, {}).setdefault(f['w'], {'refs': set(), 'obra': None})
            x['obra'] = x['obra'] or _qid(f.get('o'))
            if f.get('r'):
                x['refs'].add(f['r'])
        elif f.get('au'):
            obras.setdefault(anio, {}).setdefault(f['w'], set()).add(f['au'])
    return personas, obras


def _del_anio(personas, obras, compartido):
    """Los ganadores de un año: [(persona, obra o None)]. El premio puede estar anotado en la persona, en su libro o en los dos."""
    suya = {a: o for o, autores in obras.items() for a in autores}
    gente = {q: suya.get(q) or x['obra'] for q, x in personas.items()} or dict(suya)
    if len(gente) > 1 and not compartido:
        if any(set(gente) == autores for autores in obras.values()):
            return list(gente.items())  # un libro a cuatro manos
        # Un finalista o un traductor anotado como ganador: vale quien tiene premiado también el libro; si no, quien trae referencia.
        for bueno in (lambda q: q in suya, lambda q: bool(personas.get(q, {}).get('refs'))):
            if len(quedan := [q for q in gente if bueno(q)]) == 1:
                return [(quedan[0], gente[quedan[0]])]
        return []
    return list(gente.items())


def construir(filas, conf, nombre_de, hoy=None):
    """{slug del premio: [{'anio', 'qid', 'nombre', 'obra'}]} del más reciente al más antiguo. `nombre_de(qid, idioma)`: etiqueta o None."""
    hoy, de_qid, salida = hoy or date.today(), premios_libros.qids(conf), {}
    for premio in _elegidos(conf):
        regla = premio['palmares']
        personas, obras = _ganadores([f for f in filas if de_qid.get(f.get('a')) == premio['slug']], hoy)
        for anio, qid in regla.get('quitar', ()):
            personas.get(anio, {}).pop(qid, None)
            for autores in obras.get(anio, {}).values():
                autores.discard(qid)
        resultado, visto = [], set()
        for anio in sorted(set(personas) | set(obras)):
            vecinos = {q for d in (-1, 1) for q in personas.get(str(int(anio) + d)) or {}}
            for qid, obra in _del_anio(personas.get(anio) or {}, obras.get(anio) or {}, anio in regla.get('compartidos', ())):
                nombre, titulo = nombre_de(qid, None), _titulo(nombre_de(obra, regla.get('idioma') or 'en')) if obra else None
                titulo = titulo or regla.get('obras', {}).get(anio)
                # El mismo premio con dos fechas, la de la cosecha en el libro y la de la gala en la persona.
                repetido = (obra and (qid, obra) in visto) or (not personas.get(anio) and qid in vecinos)
                if nombre and not repetido:
                    visto.add((qid, obra))
                    resultado.append({'anio': anio, 'qid': qid, 'nombre': nombre, 'obra': titulo})
        hay = {f['anio'] for f in resultado}
        resultado += [dict(zip(('anio', 'qid', 'nombre', 'obra'), f)) for f in regla.get('poner', ()) if f[0] not in hay]
        anios = sorted({int(f['anio']) for f in resultado})
        if len(anios) > 1 and anios[1] - anios[0] > AISLADA:
            resultado = [f for f in resultado if int(f['anio']) != anios[0]]
        salida[premio['slug']] = sorted(resultado, key=lambda f: (-int(f['anio']), f['nombre']))
    return salida


def refrescar(root=ROOT, forzar=False, log=print):
    """Vuelve a preguntar a Wikidata si los datos tienen más de DIAS. Un premio que pierde filas conserva las que tenía."""
    import libros_en_pantalla as wikidata
    root, conf = Path(root), premios_libros.lista(root)
    ruta, antes = root / premios_libros.PALMARES, premios_libros.leer_palmares(root)
    pedidos = {p['slug'] for p in _elegidos(conf)}
    if not forzar and antes['fecha'] > (date.today() - timedelta(days=DIAS)).isoformat() and pedidos <= set(antes['premios']):
        return 0
    filas = wikidata.consulta(CONSULTA % ' '.join('wd:' + q for p in _elegidos(conf) for q in p['qids']))
    ids = {f[k] for f in filas for k in ('w', 'o', 'au') if _qid(f.get(k))}
    fichas = wikidata.entidades(ids, 'labels', ruta=wikidata.LOCAL / 'premios-nombres.jsonl', idiomas='es|mul|en|fr|it|ca')

    def nombre_de(qid, idioma):
        nombres = (fichas.get(qid) or {}).get('labels') or {}
        return next((nombres[i]['value'] for i in ('es', idioma or 'mul', 'en', 'mul') if i in nombres), None)

    nuevo = construir(filas, conf, nombre_de)
    for slug in pedidos:
        if len(nuevo[slug]) < len(viejo := antes['premios'].get(slug) or []):
            log(f'::warning::Palmarés de {slug}: {len(nuevo[slug])} filas donde había {len(viejo)}; se conserva el anterior')
            nuevo[slug] = viejo
    ruta.write_text(json.dumps({'fecha': date.today().isoformat(), 'premios': nuevo}, ensure_ascii=False, indent=1) + '\n', encoding='utf-8', newline='\n')
    log(f'Palmarés: {sum(map(len, nuevo.values()))} ganadores de {len(nuevo)} premios')
    return len(nuevo)


if __name__ == '__main__':
    refrescar(forzar='--forzar' in sys.argv)
