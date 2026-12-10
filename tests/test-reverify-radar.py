#!/usr/bin/env python3
"""reverify_radar: renueva verified_at solo si la fuente sigue mostrando el plazo; nada más cambia."""
import copy
import importlib.util
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('reverify_radar', ROOT / 'scripts' / 'reverify_radar.py')
rr = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rr
spec.loader.exec_module(rr)

fails = []
def check(cond, msg):
    print(('ok   ' if cond else 'FAIL ') + msg)
    if not cond:
        fails.append(msg)

# Detección de fecha en formatos habituales
check(rr.fecha_en_texto('<p>Plazo hasta el 30 de noviembre de 2026</p>', '2026-11-30'), '«30 de noviembre de 2026»')
check(rr.fecha_en_texto('hasta el 30 noviembre', '2026-11-30'), '«30 noviembre»')
check(rr.fecha_en_texto('cierre 30/11/2026', '2026-11-30'), 'dd/mm/aaaa')
check(rr.fecha_en_texto('cierre 2026-11-30', '2026-11-30'), 'ISO')
check(rr.fecha_en_texto('finaliza el\n05 de marzo de 2027', '2027-03-05'), 'día con cero delante (caso Elcano)')
check(not rr.fecha_en_texto('el 15 de marzo', '2027-03-05'), '15 no confirma el 5')
check(not rr.fecha_en_texto('hasta el 130 de noviembre', '2026-11-30'), 'no confunde 130 con 30')
check(not rr.fecha_en_texto('hasta el 30 de diciembre', '2026-11-30'), 'otro mes no confirma')
check(not rr.fecha_en_texto('<script>var x="30 de noviembre"</script>nada', '2026-11-30'), 'el script no cuenta')
# Medianoche del día siguiente (caso Proyecto Mariposa, 10/12): «00:00 horas del 31» = plazo el 30.
check(rr.fecha_en_texto('abierto hasta las 00:00 horas del 31 de diciembre de 2026', '2026-12-30'), '00:00 del día siguiente')
check(rr.fecha_en_texto('hasta las 00:00 h. del 1 de enero de 2027', '2026-12-31'), '00:00 del día siguiente, cambio de año')
check(not rr.fecha_en_texto('hasta las 00:00 horas del 31 de diciembre', '2026-12-29'), '00:00 no confirma dos días antes')
check(not rr.fecha_en_texto('a las 18:00 del 31 de diciembre', '2026-12-30'), 'otra hora no adelanta el plazo')
# Edición del año pasado en la misma URL: el día y el mes coinciden, el año no (sería una ficha caducada).
check(not rr.fecha_en_texto('Plazo: hasta el 31 de enero de 2026', '2027-01-31'), 'año distinto no confirma')
check(not rr.fecha_en_texto('hasta el 31 de enero, 2026', '2027-01-31'), 'año distinto tras coma no confirma')
check(not rr.fecha_en_texto('hasta las 00:00 h del 1 de febrero de 2026', '2027-01-31'), '00:00 con año distinto no confirma')
check(rr.fecha_en_texto('hasta el 31 de enero de 2027', '2027-01-31'), 'mismo año confirma')
check(rr.fecha_en_texto('hasta el 31 de enero (ver bases 2026)', '2027-01-31'), 'sin año pegado confirma')
check(rr.fecha_en_texto('edición 2026: 31 de enero de 2026. Edición 2027: 31 de enero de 2027', '2027-01-31'),
      'dos ediciones en la página: vale la del año del plazo')

# Motivo de «sin confirmar»: dice qué mirar a mano.
relleno = ' bases del certamen literario de relato corto abierto a todo el mundo' * 6
check('antibots' in rr.motivo_sin_plazo('<script>window.location.reload()</script>', '2026-12-30'), 'antibots: recarga por JS')
check('antibots' in rr.motivo_sin_plazo('<p>hola</p>', '2026-12-30'), 'página sin texto = revisar en navegador')
check('solo da el mes' in rr.motivo_sin_plazo('el plazo finaliza en diciembre de 2026.' + relleno, '2026-12-15'), 'solo el mes')
check('ya no menciona 2026' in rr.motivo_sin_plazo('propuesta del mes de diciembre (2020)' + relleno, '2026-12-30'), 'otra edición')
check(rr.motivo_sin_plazo('convocatoria 2026, plazo por anunciar' + relleno, '2026-12-30') == 'la fuente no muestra ya el plazo', 'motivo genérico')

# PDF de bases (caso Elcano, 10/12): se extrae el texto en vez de leer los bytes.
try:
    import io
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    w = PdfWriter()
    pag = w.add_blank_page(300, 300)
    flujo = DecodedStreamObject()
    flujo.set_data(b'BT /F1 12 Tf 20 150 Td (Plazo hasta el 5 de marzo de 2027) Tj ET')
    fuente = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'),
                               NameObject('/BaseFont'): NameObject('/Helvetica')})
    pag[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): w._add_object(fuente)})})
    pag[NameObject('/Contents')] = w._add_object(flujo)
    buf = io.BytesIO(); w.write(buf)
    txt = rr.texto_pdf(buf.getvalue())
    check(rr.fecha_en_texto(txt, '2027-03-05'), 'PDF: el plazo se lee del texto extraído')
except ImportError:
    print('skip PDF: pypdf no instalado (lo instala radar-clock-refresh con requirements-radar.txt)')
check(rr.texto_pdf(b'%PDF-1.4 roto') == '' , 'PDF roto: texto vacío, nunca excepción')

HOY = date(2026, 11, 19)
base = {'items': [
    {'id': 'a', 'deadline': '2026-11-30', 'verified_at': '2026-10-03', 'source_url': 'u/a', 'title': 'A'},
    {'id': 'b', 'deadline': '2026-12-15', 'verified_at': '2026-10-03', 'source_url': 'u/b', 'title': 'B'},
    {'id': 'c', 'deadline': '2026-12-20', 'verified_at': '2026-10-03', 'source_url': 'u/c', 'title': 'C'},
    {'id': 'd', 'deadline': '2026-11-01', 'verified_at': '2026-10-03', 'source_url': 'u/d', 'title': 'D'},  # vencida
    {'id': 'e', 'deadline': '2026-12-31', 'verified_at': '2026-11-15', 'source_url': 'u/e', 'title': 'E'},  # reciente
]}
paginas = {'u/a': 'hasta el 30 de noviembre', 'u/b': 'sin plazo ya'}
def fetch(url):
    if url == 'u/c':
        raise OSError('403')
    if url in ('u/d', 'u/e'):
        raise AssertionError('no debe consultarse ' + url)
    return paginas[url]

data = copy.deepcopy(base)
inf = rr.reverificar(data, HOY, fetch=fetch, pausa=0)
by = {i['id']: i for i in data['items']}
check(inf['confirmadas'] == ['a'] and by['a']['verified_at'] == '2026-11-19', 'confirmada: verified_at = hoy')
check(by['b']['verified_at'] == '2026-10-03' and by['c']['verified_at'] == '2026-10-03', 'sin confirmar y con error: no se renueva')
check({p['id'] for p in inf['sin_confirmar']} == {'b', 'c'}, 'informe de las no confirmadas')
check(by['d']['verified_at'] == '2026-10-03' and by['e']['verified_at'] == '2026-11-15', 'vencida y reciente: ni se consultan')
others = lambda d: [{k: v for k, v in i.items() if k != 'verified_at'} for i in d['items']]
check(others(data) == others(base), 'ningún otro campo cambia')
sys.exit(1 if fails else 0)
