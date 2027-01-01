#!/usr/bin/env python3
"""Orientación propia por ficha: libro -> ChatGPT web (CDP) -> validación -> data/reading-texts -> main protegido.

  pending   lista los libros publicados sin texto vigente
  prompt    imprime la consulta de un lote (--ids o los primeros pendientes)
  validate  valida ficheros de salida contra los datos actuales
  run       bucle: consulta por lotes en un chat con correcciones, valida, guarda y publica en segundo plano
  publish   lleva los textos guardados a main con la misma cadena que el barrido

Los textos se guardan primero en .local/reading-texts/out (ignorado por git), para que el bucle
pueda cambiar de commit sin perder nada; publish los copia a data/reading-texts en un árbol de main.
"""
import argparse
import hashlib
import heapq
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo
from contextlib import contextmanager

sys.path.insert(0, str(Path(__file__).resolve().parent))  # módulos hermanos también al cargarlo con importlib
import git_estado
sys.path.insert(0, str(Path(__file__).resolve().parent / 'ci'))
import proceso  # noqa: E402
import gh_listas
import push_rama
import reading_taxonomy
import reading_catalogue_store as catalogue_store  # noqa: E402
import chatgpt_pausa
import portada_provisional
from codigo_usado import parte_usada, usos_de
import textos_ya_publicados
from author_names import work_key
from meta_control import atomic_json, merge_json, worker_state

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.local/reading-texts/out'
STATE = ROOT / '.local/reading-texts/state.json'
AUTHOR_OUT = ROOT / '.local/reading-author-texts/out'  # fichas de autor: scripts/reading-author-texts.py
PUBLISHER_OUT = ROOT / '.local/reading-publisher-texts/out'  # fichas de sello: scripts/reading-publisher-texts.py
SCREEN_OUT = ROOT / '.local/reading-screen-texts/out'  # películas y series: scripts/reading-screen-texts.py
SAGA_OUT = ROOT / '.local/reading-saga-texts/out'  # páginas de saga: scripts/reading-saga-texts.py
PLACES_OUT = ROOT / '.local/reading-places/out'  # lugares de cada libro, para el atlas: scripts/reading-places.py
CLASIFICACION = ROOT / '.local/reading-texts/clasificacion.json'  # segunda opinión de ChatGPT sobre género y público
VEREDICTOS = ROOT / '.local/clasificacion-veredictos/estado.json'  # scripts/reading-classification-verdicts.py
PROMPT = ROOT / 'scripts/templates/reading-texts-prompt.md'
RRSS_TOOLS = Path(os.environ.get('RRSS_TOOLS', r'C:\GIT\RRSS_DavidPorto\tools'))
VERSION = 3
# Sube cuando cambia lo que se puede esperar de un texto, sin invalidar los ya escritos (eso es VERSION). 2 = 25/12/2026:
# «Para quién es» abre respondiendo a quien duda; build-reading-catalogue.py lo usa como descripción de la página.
# 26/12: 17.971 de 30.483 fichas seguían con el anterior y solo se rehacían si cambiaban los datos del libro. Las que
# están al día salvo en esto van al final de la cola (GRUPO_ENCARGO) y lo guardado vale hasta que haya una completa.
ENCARGO = 2
GRUPO_ENCARGO = -2  # detrás de todos los demás de urgencia()
# 26/12: «Republicanismo transmoderno busca política emancipadora entre conquistas decoloniales»: sin artículos ni
# posesivos, el español suena a telegrama. Medido en 30.900 fichas guardadas: por debajo de 10 enlaces por cada 100
# palabras queda el 46 % de las de Meta y el 0,8 % de las de ChatGPT. Solo se mira al entrar y por bloque, con un corte
# que ChatGPT casi nunca toca. Lo ya guardado así cuenta como del encargo anterior (David, 26/12 por la noche, con la
# cola de libros a cero): va al final de la cola y sigue publicado hasta que una ficha completa lo releve.
ENLACES = re.compile(r'\b(?:el|la|los|las|un|una|unos|unas|lo|al|del|sus?|est[eao]s?|es[eao]s?|cada|otr[oa]s?|tus?|sin|'
                     r'nuestr[oa]s?|cuy[oa]s?|vari[oa]s|dos|tres|cuatro|cinco|\d+)\b', re.I)
TELEGRAMA_BLOQUE = .07
TELEGRAMA_MIN = 22   # palabras sin contar títulos: por debajo, la proporción no dice nada
MAX_ATTEMPTS = 4
MIN_BLOCKS = 2
COPY_WORDS = 8  # lo que se le pide a la IA no repetir
COPIA_SEGUIDA = 12  # lo que se devuelve: de 8 a 11 eran casi siempre datos o enumeraciones (41 de 183 rechazos, 25/12)
# 25/12 (medido en 306 lotes de Meta): 5 mensajes por lote de media. Con la frase copiada señalada y sin las contradicciones del
# prompt bastan dos correcciones; lo que quede vuelve a la cola con su motivo, y la mejora solo va si medio lote es escueto.
REPAIR_TURNS = 2  # correcciones dentro del mismo chat tras la primera respuesta
SHORT_BLOCK = 180  # un bloque válido más corto se pide más concreto en el turno de mejora
IMPROVE_PASSES = 1  # turnos de mejora por lote
MEJORA_DESDE = 0.5  # parte de los libros con algún bloque escueto a partir de la que compensa otro turno
LOTES_POR_CHAT = 10  # lotes seguidos en la misma conversación (25/12, David): las reglas van una vez y el repaso, en cada lote
COLA_VALE_S = 15 * 60  # la cola se reutiliza entre lotes: recalcularla costaba 15-60 s con la IA parada, dos veces por lote
AFFINES = 5
AUDIENCES = (('infantil', {'infantil'}), ('juvenil', {'juvenil', 'fantasia-juvenil'}), ('adultos', {'adultos'}))
MIN_AFFINITY = 2.5  # suma de log(N/df): dos etiquetas muy comunes no bastan
# Siglas y nombres genéricos de formato o tienda: no son entidades que deban venir de las evidencias.
GENERIC_NAMES = {'isbn', 'kindle', 'amazon', 'ebook', 'pdf', 'epub', 'audible', 'tierra'}
# Afirmaciones que el modelo no puede sostener con los datos de entrada salvo que la sinopsis las traiga.
CLAIMS = re.compile(r'premi(?!sa)|galard|best ?seller|superventas|millones de|ejemplares vendidos|adaptaci|netflix|película|serie de televisi|'
                    r'la crítica(?! (?:de|del|a|al|social)\b)|aclamad|traducid[oa] a|obra maestra|he leído|me encant|nuestra opinión|mi opinión|lo recomiendo', re.I)
# Valoraciones: la ficha orienta con hechos, no opina.
# «Ritmo» solo opina si se califica («ritmo ágil») o se elogia («sostiene el ritmo»). «Al ritmo del niño» o «el ritmo de los
# versos» son hechos, y la palabra suelta devolvía decenas de fichas al día (26/12).
_RITMO = (r'\b(?:buen|gran|excelente|mejor|mucho) ritmo\b|'
          r'\britmo (?:(?:muy|más|tan|bastante|siempre|narrativo) )*(?:ágil|rápido|vertiginos|frenétic|intens|endiablad|envolvent|'
          r'constante|perfect|impecable|excelente|dinámic|vibrante|vivo|cinematográfic|imparable|de (?:acción|vértigo|thriller|infarto))|'
          r'\b(?:sost|mant)(?:iene|ienen|ener|eniendo) (?:el |su |un )?ritmo|\bsin (?:perder|bajar) (?:el )?ritmo|\britmo que no (?:decae|cesa|da)')
OPINION = re.compile(_RITMO + r'|trepidante|adictiv|apasionant|imprescindible|magistral|brillante|cautivador|emocionante|fascinante|inolvidable|'
                     r'absorbente|conmovedor|impresionante|maravillos|increíble|engancha|no te (puedes|puedas) perder|perfect[oa] para|'
                     r'ideal para|recomendamos|te encantar|una joya|bien escrit|prosa (cuidada|exquisita)', re.I)
DEL_LIBRO = {'ritmo', 'magistral', 'brillante'}
# El lector no tiene que ver el proceso: dudas sobre las fuentes o referencias a «la sinopsis» delatan una ficha hueca.
META = re.compile(r'informaci[oó]n disponible|no se (detalla|especifica|indica|menciona|concreta|precisa|aclara|confirma)|'
                  r'no (existe|hay|consta) (una |ninguna )?(confirmaci|informaci|dato)|sin (una )?confirmaci|no (concreta|precisa|aclara|detalla|confirma)n?\b|'
                  r'\b(la|las|esta|estas) (sinopsis|evidencias?|fuentes?|datos disponibles)\b|seg[uú]n (la|los) (sinopsis|datos)|'
                  # 27/12: «la edad indicada en evidencias es de 5 a 9 años», «los datos disponibles no permiten…». «Medicina basada en
                  # evidencias» es del libro.
                  r'(?<!basad[oa] )(?<!basad[oa]s )\ben evidencias(?=[.,;]| (?:es|son|va|consta|figura)\b)|'
                  r'\blos datos (disponibles|facilitados|aportados|proporcionados)\b|'
                  # 29/12: «el JSON de referencia recoge por error el año 2002» se publicó en la ficha de una película.
                  r'\bJSON de (?:referencia|entrada|datos)\b|\ben el JSON\b|\bel registro inicial\b', re.I)
# Muletillas de texto generado en español: suenan a plantilla y no informan.
# «Comparte las categorías Infancia e Infantil y juvenil» describe el menú de la web, no el libro.
TAXONOMY = re.compile(r'\bcategor[ií]as?\b', re.I)
# «restos sumergidos» y «Lucía descubre una carta» son hechos: la muletilla es «sumérgete» y el «Descubre…» que abre frase (25/12).
AI_TELLS = re.compile(r'\ben definitiva\b|\bsin duda\b|sum[eé]rg(?!id)|\bun viaje (a|por|hacia)\b|en un mundo (donde|en el que)|'
                      r'\bno solo\b[^.]{0,80}\bsino (también|que)\b|\bse erige\b|\bpromete\b|(?:^|[.!?¡¿:]\s*)descubre\b|a medida que avanza|'
                      r'\buna (lectura|obra|historia) que (nos )?invita|\bal fin y al cabo\b|\bcabe destacar\b|\bvale la pena\b', re.I)
# Aperturas que valdrían para cualquier libro. El prompt las prohíbe desde el 02/11 (#1053), pero el 18/12 abrían el
# 36 % de los 64.573 bloques guardados (38-44 % en lo escrito esa semana por Meta y ChatGPT): sin control, la regla no
# se cumple. Se rechazan solo en las respuestas nuevas (validate_text), no en validate_block, porque valid_blocks
# vuelve a pasar validate_block por lo guardado y retiraría de golpe un tercio de los textos publicados.
APERTURAS_GASTADAS = (
    'Encaja con lectores', 'Encaja con quien', 'Se dirige a', 'Está dirigido a', 'Está dirigida a', 'Está orientado a',
    'Se orienta a', 'Es para lectores', 'La edición en', 'La edición de', 'La edición disponible', 'Esta edición de',
    'La tapa blanda', 'La tapa dura', 'En tapa blanda', 'En tapa dura', 'Está en tapa', 'Solo está en',
    'Solo está disponible', 'Está disponible en', 'Solo consta en', 'Propone una lectura', 'Se compara con',
    'Puede compararse con', 'El libro aborda', 'La obra aborda',
)
APERTURA_GASTADA = re.compile(r'(?:%s)\b' % '|'.join(map(re.escape, APERTURAS_GASTADAS)), re.I)
# 19/12 (P10-13, auditoría SEO con GPT High): frases que valen para cualquier libro y descartes obvios. Medido en los
# 20.076 textos publicados: «transportar» 2.450, «mochila» 1.518, «encaja menos con» 1.151. Muestreo P12 (87.247 bloques de
# los carriles): «cubierta rígida protege» 619, «consulta repetida» 700, «biblioteca personal» 311, «sin añadir peso» 270,
# «alejado de quien»/«intereses distintos»/«frente a quien busca» ~1.500 en para_quien. Se rechazan en lo que llega
# nuevo (validate_text) y no en valid_blocks: retirarlas de lo publicado dejaba 807 libros sin texto.
INTERCAMBIABLE = re.compile(
    r'\btransport(?:ar|e|arlo|arla|arse)\b|\bmochila\b|conserv\w*\s+(?:el\s+(?:volumen|libro)\s+)?(?:en\s+papel|físicamente)|'
    r'consultar\w*\s+(?:pasajes\s+)?(?:en\s+papel|físicamente)|encaja menos con|no responde a quien|\bquien prefiera\b|'
    r'la elección depende de|(?:cubierta|tapa)\s+(?:rígida|dura)\s+protege|protege\s+(?:el|al)\s+(?:volumen|ejemplar|libro)|'
    r'sin\s+(?:añadir|sumar)\s+peso|peso\s+(?:adicional|añadido)|durante\s+(?:los|sus)\s+desplazamientos|biblioteca\s+personal|'
    r'consultas?\s+repetidas?|(?:facilita|permite)\s+su\s+conservación|intereses?\s+distint\w+\s+de|'
    r'alejad[ao]s?\s+de\s+(?:las\s+preferencias\s+de\s+)?quien|frente\s+a\s+quienes?\s+busca', re.I)
# 25/12 (t23, lectura de 60 fichas recientes + n-gramas de 6 palabras sobre los 28.256 libros): el texto habla de la
# ficha o del catálogo en vez de informar («recoge Kindle entre los formatos disponibles», «la única edición registrada»,
# «no figuran variantes en el catálogo»: 5.710 libros), vuelca la fecha ISO tal cual («2026-09-17»: 7.184) y repite
# «se lleva entero en el móvil» (542). Como INTERCAMBIABLE, se rechaza solo en lo nuevo (validate_text): sobre lo guardado
# retiraría miles de textos de golpe.
FICHA_FUENTE = re.compile(
    r'\b(?:la|esta|su) ficha\b|\bfichas? (?:de|del) (?:amazon|la editorial|sus editoriales)\b|'
    r'\b(?:en|este|nuestro) cat[aá]logo\b|\bcat[aá]logo (?:no )?(?:recoge|registra|incluye|muestra|indica)\b|'
    r'\bentre los formatos disponibles\b|\b(?:no )?(?:constan?|figuran?|registra) (?:kindle|tapa|audiolibro|otras|variantes|ediciones)\b|'
    r'\b(?:único formato|formato|edición|presentación|opción) registrad[oa]\b|\búnica (?:edición|opción) registrada\b|'
    r'\bcatalogad[oa]s? en la web\b|'
    # 25/12: «la diferencia documentada es…», «la información editorial confirma…, aunque no especifica…».
    r'\b(?:diferencia|rasgo|dato|coincidencia) (?:documentad[oa]|verificable|comprobable)s?\b|'
    r'\b(?:la|su) (?:información|presentación|descripción) editorial\b', re.I)
FECHA_ISO = re.compile(r'\b(?:19|20)\d\d-\d\d-\d\d\b')
MOVIL_PLANTILLA = re.compile(r'\bse lleva (?:entero )?en el m[oó]vil\b', re.I)
# 25/12: «De 9 a 12 años, Laura Moreno pasa de fan a…» cuenta la trama y parece la edad de Laura: «Para quién es» tiene
# que nombrar a quien lee. Solo a la entrada: lo ya publicado se renueva cuando le toca.
NOMBRA_LECTOR = re.compile(r'lector|quien|niñ|famil|aficionad|seguidor|estudi|profesional|adolescen|j[oó]ven|peques|pequeñ|p[uú]blic|'
                           r'personas|interesa|docent|profesor|padres|madres|amantes|fans|curios|principiant|opositor|creyent|adult|'
                           r'viajer|cociner|investigador|alumn|especialist|directiv|comit[eé]s|\w{4,}(?:istas|[oó]log[oa]s)\b|'
                           # La forma de recomendar vale para cualquier oficio: «Para abogados que…», «Dibujantes que… encontrarán
                           # aquí», «Conviene a…». La lista sola devolvía los textos más concretos (16 de 92 de Meta, 25/12).
                           # «Para salvar a su hermana» y «Para Laura» son trama.
                           r'conviene|recom[ie]+nd|orienta a|chaval|infantil(?:es)?\b|juvenil(?:es)?\b|corresponde al?\b|(?:encontrar[áa]n?|encuentran?|tienen?) aqu[ií]|'
                           r'(?:[uú]til|pensad[oa]s?|destinad[oa]s?|dirigid[oa]s?|orientad[oa]s?|indicad[oa]s?) (?:para|al?)\b|'
                           # «Empresarios y autónomos que deciden…», «Mujeres que atraviesan…», «A partir de 8 años, este cómic…»
                           r'^\W*\w+s(?: [yo] \w+s)? que\b|\ba[ñn]os, est[ea]\b|'
                           # 26/12: «Juristas de derecho…», «Mujeres en menopausia…», «para emprendedores y vendedores», «A partir de 6
                           # años, abre…». El oficio solo cuenta al abrir o tras «para» o «a»: en medio de la frase es trama.
                           # «Desde los 12 años, Grid pasa…» sigue fuera: parece la edad de Grid.
                           r'^\W*(?:a partir de|mayores de) (?:los )?\d+ a[ñn]os|'
                           r'(?:^\W*|\b(?:para|a) )(?:l[oa]s )?(?:abogad|jurist|mujer|hombr|m[eé]dic|enfermer|emprendedor|vendedor|empresari|'
                           r'ingenier|arquitect|t[eé]cnic|terapeut|psic[oó]log|maestr|educador|formador|l[ií]der|trabajador|aut[oó]nom|'
                           r'institucion|organizacion|empres|aprendic|deportist|entrenador|m[uú]sic|dibujant|programador|gestor|responsabl|'
                           r'ganader|agricultor|asesor|administrativ|escolar|jugador|expert|coleccionist|sanitari|cuidador|matrimoni|parej)(?:[oae]?s|es)\b|'
                           r'^\W*(?-i:Para (?!que\b|\w+[aei]r(?:se|l[aeo]s?|me|te|nos)?\b)[a-záéíóúñ])', re.I)
NUMERAL = re.compile(r'^\d|cient|ient[oa]s$|veinti|dieci|enta$|inta$|einte|^(?:mil|un[oa]?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|once|doce)$')
# 25/12: el tono y los temas que da la IA al leer la sinopsis. No se muestran: sirven para juntar libros parecidos.
TONOS = ('divertido', 'inquietante', 'emotivo', 'reconfortante', 'oscuro', 'reflexivo', 'romántico', 'trepidante',
         'inspirador', 'informativo', 'tierno', 'épico')
# «los 422 páginas», «estos 272 páginas»: concordancia rota al pegar la cifra de la ficha (45 libros). Pocos casos y
# error inequívoco: se aplica también a lo guardado (validate_block).
PAGINAS_CONCORDANCIA = re.compile(r'\b(?:los|unos|estos|esos|aquellos) \d[\d.]* páginas\b', re.I)
# 23/12 (plan D4 de posicionamiento, tarea 3, PR #2727): frases inferidas del título o del formato, consensos sin fuente
# y experiencia de lectura que nadie de la web ha tenido. Es el patrón de «contenido escalado» que más pesa en las
# 28.256 fichas con módulos IA. Como APERTURA_GASTADA e INTERCAMBIABLE, se rechaza en lo nuevo (validate_text) y no en
# validate_block: valid_blocks lo aplicaría al generar la web y retiraría de golpe lo publicado, y la retirada va por
# fases y con grupo de control (tarea 2). La auditoría del corpus está en `--auditar-inferencias`.
_VERBO_TITULO = (r'(?:identifica|sugiere|anuncia|indica|apunta|adelanta|remite|promete|revela|resume|define|señala|'
                 r'refleja|evoca|plantea|alude|avanza|deja\s+claro|deja\s+ver|presenta|sitúa|ubica|enmarca|aclara)')
INFERENCIAS = (
    ('título', re.compile(
        r'\b(?:el|su)\s+(?:propio\s+)?título\s+(?:ya\s+|lo\s+|la\s+|le\s+|se\s+)?' + _VERBO_TITULO + r'\b|'
        r'\b(?:como|que|según)\s+(?:ya\s+)?' + _VERBO_TITULO + r'\s+(?:el|su)\s+(?:propio\s+)?título\b|'
        r'\b(?:según|desde|por|a\s+juzgar\s+por|a\s+partir\s+de|tal\s+como\s+(?:dice|indica|anuncia))\s+(?:el|su)\s+(?:propio\s+)?título\b',
        re.I)),
    ('subtítulo', re.compile(r'\bsubt[ií]tulo\b', re.I)),
    ('formato', re.compile(
        r'\b(?:tapa|cubierta|encuadernaci[oó]n)\s+(?:dura|blanda|r[ií]gida|flexible)\s+(?:protege|permite|facilita|resiste|'
        r'aguanta|admite|ofrece|soporta|favorece|invita|conserva|preserva)\b|'
        r'\b(?:formato|versi[oó]n|edici[oó]n)\s+(?:kindle|digital|electr[oó]nic[ao]|de\s+bolsillo|en\s+papel|en\s+audio)\s+'
        r'(?:permite|facilita|ofrece|admite|favorece|invita|resulta\s+(?:c[oó]mod|práctic|útil))\w*\b|'
        r'\b(?:kindle|el\s+audiolibro|el\s+ebook|el\s+libro\s+electr[oó]nico)\s+(?:permite|facilita|admite|ofrece)\b', re.I)),
    ('consenso', re.compile(
        r'\b(?:los|muchos|numerosos|bastantes|sus)\s+(?:lectores|críticos|reseñistas|seguidores|fans)\s+(?:la\s+|lo\s+|le\s+)?'
        r'(?:destaca|coincide|valora|elogia|aplaude|celebra|considera|opina|recomienda|señala|subraya|alaba|define|describe)n\b|'
        r'\bmuchos\s+(?:la\s+|lo\s+|le\s+)?(?:opinan|consideran|coinciden|destacan|valoran|definen|describen)\b|'
        r'\bla\s+crítica\s+(?:la\s+|lo\s+|le\s+)?(?:coincide|destaca|elogia|aplaude|celebra|considera|valora|ha\s+\w+|define|describe|señala)\b|'
        r'\b(?:ha\s+sido|fue)\s+(?:muy\s+|ampliamente\s+|unánimemente\s+)?(?:elogiad|aplaudid|celebrad|aclamad|alabad)[oa]s?\b|'
        r'\bsegún\s+(?:muchos|la\s+mayoría)\b|\bpara\s+(?:muchos|la\s+mayoría\s+de\s+los|buena\s+parte\s+de\s+los)\s+'
        r'(?:lectores|críticos)\b|\bopiniones\s+(?:de\s+los\s+lectores\s+)?(?:coinciden|destacan)\b', re.I)),
    ('experiencia', re.compile(
        r'\btras\s+leerl[oa]\b|\b(?:nos|me)\s+(?:ha|han)\s+(?:parecido|gustado|sorprendido|'
        r'emocionado|encantado|convencido)\b|\b(?:nos|me)\s+(?:pareció|parecieron|gustó|gustaron|sorprendió|emocionó|encantó|'
        r'convenció)\b|\b(?:hemos|he)\s+(?:leído|disfrutado|releído)\b|\ben\s+(?:nuestra|mi)\s+(?:lectura|opinión|experiencia)\b|'
        r'\b(?:al|cuando)\s+(?:lo|la)\s+(?:leímos|leí)\b', re.I)),
)


def inferencia(text):
    """(tipo, frase) de la primera frase inferida o genérica del texto, o None. Tipos: título, subtítulo, formato,
    consenso y experiencia."""
    for tipo, patron in INFERENCIAS:
        if m := patron.search(text):
            return tipo, m.group(0)
    return None
FAMILIES = (  # Precedencia: lo infantil y lo práctico se reconocen antes que la no ficción y la narrativa.
    ('infantil', {'infantil', 'edad-de-0-a-3-anos', 'edad-a-partir-de-4-anos', 'edad-a-partir-de-7-anos'}),
    ('practico', {'cocina', 'desarrollo-personal', 'familia-y-crianza', 'nutricion-y-bienestar'}),
    ('no_ficcion', {'ensayo', 'historia', 'biografias-y-memorias', 'divulgacion-cientifica', 'filosofia', 'guias-y-referencia'}),
    # 18/12: un manual de psicología, un código civil o un temario salían «narrativa» (2.070 de 2.380 manuales). Un
    # género de ficción manda sobre estas materias, que también etiquetan novelas («tema-poder-y-politica» en fantasía).
    ('narrativa', {'narrativa', 'fantasia', 'romance', 'romantasy', 'juvenil', 'narrativa-juvenil', 'misterio-y-thriller',
                   'aventuras', 'novela-historica', 'ciencia-ficcion', 'terror', 'relatos', 'clasicos', 'poesia', 'teatro',
                   'comic-y-novela-grafica', 'humor', 'tema-novela-negra'}),
    ('practico', {'manuales-y-formacion', 'derecho', 'tema-derecho', 'ocio-y-aficiones'}),
    ('no_ficcion', {'psicologia', 'economia-y-empresa', 'tema-economia-y-empresa', 'politica-y-actualidad',
                    'religion-y-espiritualidad', 'viajes', 'arte-y-diseno'}),
)
EDITION = re.compile(r'traduc|prólogo|epílogo|introducción de|edición (especial|ilustrada|conmemorativa|limitada|revisada|anotada|definitiva|aniversario)|'
                     r'ilustrad[oa] por|ilustraciones de|cantos (?:pintad|tintad|decorad|impres|dorad)|notas (?:del?|de la) (?:traduc|edit|autor)|'
                     r'apéndice|texto íntegro|edición bilingüe', re.I)  # 25/12: «notas de nevera» pedía este bloque
INTERACTIVE = re.compile(r'solapa|rueda|cartón|pegatina|texturas|pop-up|desplegable|sonido|actividades|colorear|juego|busca y encuentra|troquel', re.I)
CONTENTS = re.compile(r'recetas|ejercicios|índice|secciones|apartados|capítulos|pasos|técnicas|menús|planes', re.I)
ALL = {'narrativa', 'no_ficcion', 'practico', 'infantil', 'residual'}
MODULES = {  # módulo: (familias, necesidad del lector, condición sobre las evidencias)
    # 23/12: antes pedía e['categorias'] (las de IA), que tenía casi todo libro; con el árbol de Amazon un libro sin
    # ruta sigue teniendo su módulo propio (el contrato de calidad exige que cite algo más que la clasificación).
    'para_quien': (ALL, 'saber en dos frases si encaja con lo que busca',
                   lambda e: True),
    'edad_y_sensibilidad': ({'narrativa'}, 'saber si encaja por edad y contenido sensible',
                            lambda e: e.get('avisos_contenido') or e.get('edad_recomendada', 'Adultos') != 'Adultos'),
    'encaje_documentado': ({'narrativa'}, 'saber qué tipo de lectura propone según su género y premisa',
                           lambda e: len(e['sinopsis_editorial']) >= 400 and (e.get('genero_amazon') or e.get('categorias_amazon'))),
    'esta_edicion': ({'narrativa', 'no_ficcion', 'practico', 'infantil'}, 'distinguir esta edición de otras',
                     lambda e: EDITION.search(' '.join((e['sinopsis_editorial'], e.get('titulo', ''), e.get('edicion', ''))))),
    'temas_y_enfoque': ({'no_ficcion'}, 'saber qué cuestiones trata y desde qué enfoque',
                        lambda e: len(e['sinopsis_editorial']) >= 300),
    'contenido_y_uso': ({'practico'}, 'saber qué incluye y para qué sirve',
                        lambda e: CONTENTS.search(e['sinopsis_editorial'])),
    'como_se_utiliza': ({'infantil'}, 'saber cómo se usa o se juega con el libro',
                        lambda e: INTERACTIVE.search(e['sinopsis_editorial'])),
    'edad_y_formato': ({'infantil'}, 'saber si encaja por edad, formato y extensión',
                       lambda e: e.get('edad_recomendada')),
    'que_formato_elegir': (ALL, 'decidir entre tapa dura, tapa blanda, Kindle o audiolibro según el uso',
                           lambda e: len(e.get('formatos_disponibles', ())) >= 2 or (e.get('formato_edicion') and e.get('numero_paginas'))),
    'lecturas_afines': (ALL, 'saber con qué otros libros de este catálogo se compara y en qué se diferencia',
                        lambda e: e.get('afines_catalogo')),
}
# 23/12 (tarea del jefe, .ci/textos-fichas-rehacer-2026-12-23.md): «que_formato_elegir» ya no se pide. Rellenaba con
# obviedades (28.045 bloques, 6 % casi idénticos entre libros: «X edita Y en tapa blanda. Son 108 páginas») y el
# selector de formatos de la ficha ya lo dice (reading_evidence: siempre «suppress»). Lo ya guardado NO se retira aquí:
# la retirada va por fases con grupo de control (seo_grupos.FASE, D4 tarea 2); se sigue aceptando como legado.
RETIRED_MODULES = {'que_formato_elegir'}
# Evidencias que solo dicen qué es el libro (ficha o clasificación de Amazon). Un bloque nuevo que solo cite esto es
# intercambiable: el contrato de calidad (validate_text) le exige al menos una evidencia propia de la obra.
LABEL_EVIDENCE = {'genero_amazon', 'categorias_amazon', 'formatos_disponibles'}
FORMAT_LABELS = {'tapa-dura': 'Tapa dura', 'tapa-blanda': 'Tapa blanda', 'bolsillo': 'Bolsillo', 'ebook': 'Kindle', 'audiolibro': 'Audiolibro'}
BASIC = {'titulo', 'autores', 'editorial', 'edicion', 'fecha_publicacion', 'numero_paginas', 'formato_edicion', 'idioma', 'isbn13'}


def load_module(name, rel, root=None):
    spec = importlib.util.spec_from_file_location(name, (root or ROOT) / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


catalogue = load_module('reading_catalogue', 'scripts/build-reading-catalogue.py')
tildes = load_module('check_copy_tildes', 'scripts/check-copy-tildes.py')


def restore_accents_outside(text, spans):
    """Pone las tildes que exige check-copy-tildes («version digital» → «versión digital») sin tocar los títulos
    citados: «L'ultimo giorno di Roma» o «Biografia del foc» se escriben así. Fuera de la puerta, GPT a veces
    devuelve prosa sin tildes y la CI de la PR de datos fallaba (#2038); arreglarlo al guardar cubre la clase."""
    spans = [*spans, *((m.start(), m.end()) for m in re.finditer(r'«[^»]*»|"[^"]*"|“[^”]*”', text))]

    def fix(m):
        if any(a <= m.start() and m.end() <= b for a, b in spans) or tildes.technical_occurrence(text, m):
            return m.group()
        return tildes._cased(m.group(), tildes.ACCENTED_FORM[m.group().lower()])
    return tildes.WORD_RE.sub(fix, text)


def read_json(path, default=None):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default


def write_json(path, value):
    """Escritura atómica: la publicación en segundo plano lee las fichas mientras el bucle escribe otras."""
    atomic_json(path, value)


# 18/12: cada bucle de textos (GPT, Meta x2, Gemini, Copilot) guardaba el catálogo entero: 400-550 MB por proceso y
# 2,5 GB entre los cinco, con 1,2 GB libres en el equipo. Estos campos no entran en el payload, la cola ni los afines
# (unos 14 de los 45 MB de datos por libro) y se sueltan al cargar.
# autorizacion_o_base_uso y portada_fuente_url se quedan: dicen si el libro tiene página (portada_provisional.en_la_web).
CAMPOS_SOBRANTES = ('resenas', 'portada_local', 'portada_fecha_revision',
                    'fuente_publicacion_url', 'sinopsis_fuente_url', 'precios_amazon_revision',
                    'fecha_verificacion', 'fecha_actualizacion', 'slug')


def aligerar(data):
    """Quita de cada libro los campos que la generación de textos no usa; devuelve el mismo catálogo."""
    for b in data.get('libros', ()):
        for k in CAMPOS_SOBRANTES:
            b.pop(k, None)
    return data


def cargar_catalogo(path):
    return aligerar(catalogue_store.load(path, quitar=CAMPOS_SOBRANTES))


def published(data):
    return [b for b in data['libros'] if b['estado'] == 'publicado']


def source_text(b):
    return '\n\n'.join(x for x in (b.get('sinopsis_completa'), b.get('sinopsis_breve'), b.get('descripcion_breve')) if x)


def family(cat_ids, synopsis):
    """Familia editorial por reglas; sin sinopsis útil no hay nada que orientar."""
    if len(synopsis) < 200:
        return 'residual'
    return next((name for name, ids in FAMILIES if cat_ids & ids), 'narrativa')


def payload(data, b, con_afines=True):
    """Lo único que ve el modelo: evidencias de la edición con clave y los módulos que admite el libro.

    con_afines=False da la misma huella (source_hash no los mira) sin buscarlos: son el 97 % del coste."""
    cats = catalogue.categories(data, b)
    fields = ('titulo', 'autores', 'editorial', 'edicion', 'fecha_publicacion', 'numero_paginas', 'edad_recomendada', 'formato_edicion',
              'idioma', 'isbn13', 'avisos_contenido')
    evidence = {k: b[k] for k in fields if b.get(k)}
    # 23/12 (#2686, #2728, ADR 0012): el modelo ve el tipo, el género y el subgénero de Amazon, los mismos que los
    # filtros del catálogo, y no las categorías de IA. Sin ruta en el árbol quedan los departamentos de la ficha.
    legacy = {'categorias': [c['nombre'] for c in cats if c['tipo'] in ('genero', 'tematica', 'epoca', 'edad')]}
    if tree := genero_amazon(data, b):
        evidence['genero_amazon'] = tree
    if b.get('categorias_amazon'):
        if tree:
            legacy['categorias_amazon'] = b['categorias_amazon']
        else:
            evidence['categorias_amazon'] = b['categorias_amazon']
    if b.get('saga_amazon'):
        evidence['saga_amazon'] = b['saga_amazon']  # la ficha de Amazon ya dice saga y número: no hay que investigarlo
    evidence['sinopsis_editorial'] = source_text(b)
    evidence.update(amazon_evidence(data, b))
    formats = sorted({o['formato'] for o in catalogue.purchase_formats(b)} | ({b['formato_edicion']} if b.get('formato_edicion') else set()),
                     key=list(FORMAT_LABELS).index)
    if formats:
        evidence['formatos_disponibles'] = [FORMAT_LABELS[f] for f in formats]
    affines = bought_together(data, b, affine_books(data, b, {c['id'] for c in cats})) if con_afines else []
    if affines:
        # Delante los que tienen página (la IA ve los AFINES_PARA_IA primeros): no recomendar uno que no se puede abrir.
        affines = sorted(affines, key=lambda par: not portada_provisional.en_la_web(par[0]))
        # De qué va cada afín, no sus etiquetas: el modelo compara contenido y no el menú de la web.
        evidence['afines_catalogo'] = [f"«{x['titulo']}», de {', '.join(x['autores'])}: {gist(x)}" for x, _ in affines]
    fam = family({c['id'] for c in cats}, evidence['sinopsis_editorial'])
    ok_modules = [(m, need) for m, (fams, need, ok) in MODULES.items() if fam in fams and ok({**legacy, **evidence})]
    modules = [{'modulo': m, 'titulo': catalogue.MODULE_TITLES[m], 'necesidad': need}
               for m, need in ok_modules if m not in RETIRED_MODULES]
    return {'id': b['id'], 'familia': fam, 'modulos_permitidos': modules, 'evidencias': evidence,
            'clasificacion_actual': {'generos': [c['nombre'] for c in cats if c['tipo'] == 'genero'],
                                     'publico': audience({c['id'] for c in cats}) or 'sin indicar'},
            'afines_ids': {x['titulo']: x['id'] for x, _ in affines},
            # Lo que aún citan los textos ya publicados: valid_blocks no los retira, el prompt y el hash no lo ven.
            # `textos_afines` va aquí porque source_hash no mira `legado`: suelto mandaría reescribir todos los textos.
            'legado': {'modulos': [m for m, _ in ok_modules if m in RETIRED_MODULES], 'evidencias': legacy,
                       'textos_afines': {x['id']: f"{x['titulo']} {' '.join(x['autores'])} {source_text(x)}" for x, _ in affines}}}


_RUTAS_DE = {'data': None, 'rutas': None, 'names': {}}
MAX_GENERO_AMAZON = 4


def genero_amazon(data, b):
    """«Tipo > Género > Subgénero» de cada ruta de Amazon del libro (data/reading-amazon-rutas.json, el árbol de los
    filtros del catálogo, con el tramo de edad en infantil y juvenil), sin repetir y como mucho MAX_GENERO_AMAZON."""
    if _RUTAS_DE['data'] is not data:  # el tramo de edad depende de la edad recomendada de cada libro del catálogo
        catalogue.set_route_ages(data.get('libros', ()))
        _RUTAS_DE['data'] = data
    rutas = catalogue.amazon_routes()
    if not rutas:
        return []
    if _RUTAS_DE['rutas'] is not rutas:  # la misma tabla para todos: montarla por libro era un 15 % del cálculo (31/12)
        _RUTAS_DE.update(rutas=rutas, names={k: dict(v) for k, v in rutas['names'].items()})
    names = _RUTAS_DE['names']
    out = []
    for i in rutas['books'].get(b['id'], []):
        v = rutas['values'][i]
        partes = [names['grande'].get(s) for s in v.get('grande', [])[:1]] + [names['tipo'].get(s) for s in v.get('tipo', [])[:1]]
        partes += [names['gen'].get(s) for s in v.get('gen', [])[:1]]
        texto = ' > '.join(p for p in partes if p)
        if texto and texto not in out and not any(o.startswith(texto + ' > ') for o in out):
            out = [o for o in out if not texto.startswith(o + ' > ')] + [texto]
    return out[:MAX_GENERO_AMAZON]


# Lo que la ficha de Amazon añadió el 22/12 (docs/amazon-campos.md §8.0). No entra en el hash de fuentes: llega poco a
# poco con las lecturas y los puestos cambian cada día; un texto ya aceptado no se reescribe por ello, pero el siguiente
# que se escriba ya lo tiene delante.
AMAZON_EVIDENCE = ('traduccion', 'otros_papeles', 'medidas_y_peso', 'mas_vendidos_amazon')
BOUGHT_TOGETHER = 2  # «también compraron» que entran delante de los afines por categorías


_BY_ID = {}


def books_by_id(data):
    """Índice por id, uno por catálogo cargado: payload se llama 26.000 veces por pasada."""
    key = (id(data), len(data['libros']))
    if key not in _BY_ID:
        _BY_ID.clear()
        _BY_ID[key] = {x['id']: x for x in data['libros']}
    return _BY_ID[key]


def amazon_evidence(data, b):
    """Evidencias de la ficha de Amazon en texto llano, con cifras y nombres tal como el validador los busca."""
    out = {}
    if b.get('traductores'):
        out['traduccion'] = 'Traducción de ' + ', '.join(b['traductores'])
    papeles = [f"{x['papel']}: {x['nombre']}" for x in b.get('otros_papeles') or [] if x.get('papel') and x.get('nombre')]
    if papeles:
        out['otros_papeles'] = papeles
    medidas = []
    if b.get('dimensiones_cm'):
        medidas.append(' × '.join(f'{x:g}' for x in b['dimensiones_cm']) + ' cm')
    if b.get('peso_g'):
        medidas.append(f"{b['peso_g']} g")
    if medidas:
        out['medidas_y_peso'] = ', '.join(medidas)
    mv = b.get('mas_vendidos_amazon') or {}
    puestos = sorted((x for x in mv.get('puestos') or [] if x['categoria'].casefold() != 'libros'), key=lambda x: x['puesto'])[:3]
    if puestos:
        out['mas_vendidos_amazon'] = [f"nº {x['puesto']} en {x['categoria']} ({mv.get('fecha', '')[:10]})" for x in puestos]
    return out


def bought_together(data, b, affines):
    """Los afines con los «también compraron» de Amazon delante: que los mismos lectores compren los dos es mejor
    prueba de parecido que compartir etiquetas. Van en afines_catalogo y afines_ids para que el validador reconozca
    sus títulos y autores; sin repetir obra con el propio libro ni entre ellos, y el total se queda en AFFINES."""
    by_id = books_by_id(data)
    seen = [(_affine_work(b.get('titulo')), frozenset(b.get('autores') or ()))]
    extra = []
    for i in b.get('tambien_compraron') or []:
        o = by_id.get(i)
        if not o or o.get('estado') != 'publicado' or not source_text(o) or len(extra) >= BOUGHT_TOGETHER:
            continue
        key = (_affine_work(o.get('titulo')), frozenset(o.get('autores') or ()))
        if any(_same_work(key, k) for k in seen):
            continue
        seen.append(key)
        extra.append((o, ['comprado junto en Amazon']))
    if not extra:
        return affines
    rest = [(x, labels) for x, labels in affines if x['id'] not in {o['id'] for o, _ in extra}]
    return (extra + rest)[:AFFINES]


def gist(b, limit=200):
    """Primera frase de la sinopsis, cortada en palabra: basta para saber de qué va un libro afín."""
    text = ' '.join(source_text(b).split())
    first = re.split(r'(?<=[.!?])\s', text, maxsplit=1)[0]
    return first if len(first) <= limit else first[:limit].rsplit(' ', 1)[0] + '…'


def min_age(b):
    """Edad mínima de lectura declarada (Adultos = 18) o None si la editorial no la da."""
    age = b.get('edad_recomendada') or ''
    if age.casefold().startswith('adult'):
        return 18
    m = re.search(r'\d+', age)
    return int(m.group(0)) if m else None


def audience(cat_ids):
    """Público declarado por el catálogo (infantil, juvenil, adultos) o None si no consta."""
    return next((name for name, ids in AUDIENCES if cat_ids & ids), None)


AFFINE_INDEX = None
# Palabras de contenido para desempatar afines: con categorías amplias empatan miles de candidatos y el desempate
# por título ponía siempre los que empiezan por «100…», «1927…» o «A…» (51 % de los afines medidos el 18/12).
CONTENT_WORD = re.compile(r'[a-z0-9]{5,}')
CONTENT_STOP = frozenset('''sobre entre desde hasta hacia porque cuando donde aunque mientras tambien todos todas
otros otras otra otro cada vida libro libros obra nueva nuevo edicion coleccion historia historias tiempo mundo parte
primera primer segunda puede pueden hacer tiene tienen siempre ahora antes despues traves mucho muchos mismo misma
gran grandes sido estos estas aquel ellos ellas nuestra nuestro vuestro donde quien quienes cual cuales'''.split())


def content_words(b):
    """Palabras propias de título y comienzo de sinopsis, plegadas: con qué se mide de qué va un libro."""
    text = fold(f"{b.get('titulo') or ''} {source_text(b)[:600]}")
    # intern: una copia de cada palabra y no una por libro (~100 MB por carril).
    return frozenset(sys.intern(w) for w in CONTENT_WORD.findall(text) if w not in CONTENT_STOP)


def affine_index(data):
    """Categorías, edad y público de cada libro publicado, y cuántos libros tiene cada categoría.

    Se calcula una vez por índice de categorías (pending() lo renueva en cada lote): recalcularlo para cada libro
    hacía cuadrático el lote. Sin índice activo (llamadas sueltas) se calcula al vuelo, como antes."""
    global AFFINE_INDEX
    key = catalogue.CATEGORY_INDEX
    if key is not None and AFFINE_INDEX is not None and AFFINE_INDEX[0] is key and key[0] is data:
        return AFFINE_INDEX[1]
    rows = []
    for x in published(data):
        cats = {c['id'] for c in catalogue.categories(data, x)}
        # Autores y título plegado se precalculan: affine_books los miraba por candidato (27 M de casefold en el test).
        rows.append((x, cats, min_age(x), audience(cats), frozenset(x['autores']), x['titulo'].casefold()))
    counts = {}
    # Listas invertidas: un afín comparte categoría o autor, así que affine_books solo mira esos candidatos (recorrer
    # todo el catálogo por cada libro hacía cuadrático el lote: 150 s el contrato con ~5.000 libros).
    by_cat, by_author, position = {}, {}, {}
    for i, (x, cats, *_) in enumerate(rows):
        position.setdefault(x['id'], i)
        for c in cats:
            counts[c] = counts.get(c, 0) + 1
            by_cat.setdefault(c, []).append(i)
        for a in set(x['autores']):
            by_author.setdefault(a, []).append(i)
    # Firma de todo lo que decide los afines: si el lote siguiente trae el mismo catálogo (lo normal en el bucle,
    # que llama a pending() en cada lote), los afines ya calculados valen y no se repiten los 17.290 (~4 min por lote).
    signature = (tuple((x['id'], frozenset(cats), age, public, authors, folded) for x, cats, age, public, authors, folded in rows),
                 tuple((c['id'], c['nombre'], c['tipo']) for c in data['categorias']))
    memo = AFFINE_INDEX[3] if AFFINE_INDEX is not None and AFFINE_INDEX[2] == signature else {}
    words = [content_words(x) for x, *_ in rows]
    result = (rows, counts, by_cat, by_author, position, memo, words)
    if key is not None and key[0] is data:
        AFFINE_INDEX = (key, result, signature, memo)
    return result


def affine_books(data, b, cat_ids):
    """Libros publicados del catálogo más parecidos (o del mismo autor), para comparar y enlazar.

    Cada categoría compartida pesa según lo rara que es: compartir «Fantasía» dice poco y compartir «Hockey», mucho.
    Un álbum de 4 años y una novela de 12, o una juvenil y una de adultos, no se comparan aunque coincidan las etiquetas.
    La rareza se mide sobre el catálogo y el catálogo crece: un libro publicado cuyo único afín pasaba justo el umbral
    lo perdía (y con él su segundo módulo) cuando entraban libros de su tema, sin que su ficha cambiara, y la carga
    no podía apartarlo (16/11, isbn-9791388205675). Si ninguno pasa el umbral, valen los que comparten tema y público.
    """
    names = {c['id']: c['nombre'] for c in data['categorias'] if c['tipo'] in ('genero', 'tematica')}
    wanted = cat_ids & set(names)
    index, counts, by_cat, by_author, position, memo, words = affine_index(data)
    # Se guardan posiciones, no libros: con un catálogo igual pero recargado, el afín es el dict actual (su sinopsis).
    memo_key = (b['id'], frozenset(cat_ids), frozenset(b['autores']), b.get('edad_recomendada'), MIN_AFFINITY, AFFINES)
    if memo_key not in memo:
        memo[memo_key] = _affine_positions(index, counts, by_cat, by_author, position, names, wanted, b, cat_ids, words)
    return [(index[i][0], list(labels)) for i, labels in memo[memo_key]]


EDITION_TAIL = re.compile(r'\s*\bedicion\b.*$')


def _affine_work(title):
    """Clave de obra de los afines: la de `work_key` sin lo que sigue a «edición». La muestra del 18/12 tenía
    «Alas de sangre. Edición coleccionista», «… Edición ampliada», «… Edición 2026» o «… Edición limitada a 500»
    junto a su edición normal: `work_key` solo quita las marcas que conoce (es la agrupación pública y no se toca)."""
    key = work_key(title or '', subtitle=False)
    return EDITION_TAIL.sub('', key).strip() or key


def _same_work(a, b):
    """Misma obra: clave de obra igual («1984 (Vintage)» = «1984») y algún autor en común (o sin autores)."""
    return a[0] == b[0] and (not a[1] or not b[1] or bool(a[1] & b[1]))


def _one_per_work(index, rows, b):
    """Los AFFINES mejores sin repetir obra: cinco ediciones de «1984» ocupaban los cinco afines y el modelo no tenía
    con qué comparar (rechazos por «no nombra ningún título de afines_catalogo», 18/12). Tampoco vale otra edición
    del propio libro. Se mira un tramo creciente de los mejores para no ordenar todo el catálogo."""
    seen = [(_affine_work(b.get('titulo')), frozenset(b.get('autores') or ()))]
    n = AFFINES * 4
    while True:
        head = heapq.nsmallest(n, rows, key=lambda r: r[:3])
        best = []
        picked = list(seen)
        for r in head:
            x = index[r[3]][0]
            work = (_affine_work(x.get('titulo')), frozenset(x.get('autores') or ()))
            if any(_same_work(work, s) for s in picked):
                continue
            picked.append(work)
            best.append(r)
            if len(best) == AFFINES:
                return best
        if n >= len(rows):
            return best
        n *= 4


def _affine_positions(index, counts, by_cat, by_author, position, names, wanted, b, cat_ids, words=None):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    own = index[position[b['id']]][1] if b['id'] in position else set()
    df = {c: counts.get(c, 0) - (c in own) + 1 for c in wanted}
    total = len(index) - (b['id'] in position) + 1
    age, public = min_age(b), audience(cat_ids)
    own_words = content_words(b) if words else frozenset()
    weight = {c: math.log(total / df[c]) for c in wanted}
    # Qué categorías buscadas comparte cada candidato, como máscara de bits acumulada por las listas invertidas: cruzar
    # conjuntos candidato a candidato costaba ~24 ms por libro (7 min el catálogo entero en el bucle de textos y en el
    # contrato). La puntuación depende solo de la máscara y se suma en orden fijo de categoría: el mismo par de libros
    # da siempre la misma cifra, sin depender del orden interno de un conjunto.
    order = sorted(wanted)
    masks = {}
    for bit, c in enumerate(order):
        flag = 1 << bit
        for i in by_cat.get(c, ()):
            masks[i] = masks.get(i, 0) | flag
    authored = {i for a in set(b['autores']) for i in by_author.get(a, ())}
    for i in authored:
        masks.setdefault(i, 0)
    scores = {}

    def score_of(mask):
        if mask not in scores:
            scores[mask] = sum(weight[c] for bit, c in enumerate(order) if mask >> bit & 1)
        return scores[mask]

    def admitted(i, strong):
        x, _cats, other, other_public, _authors, folded = index[i]
        if x['id'] == b['id']:
            return None
        author = i in authored
        if not author and ((age is not None and other is not None and abs(age - other) > 4)
                           or (public and other_public and public != other_public)):
            return None
        score = score_of(masks[i])
        if author or (strong and score >= MIN_AFFINITY) or (not strong and masks[i]):
            shared = len(own_words & words[i]) if words else 0
            return (not author, -score, (-shared, folded), i, masks[i])
        return None

    # Primero los fuertes (autor o rareza suficiente). Los débiles, que solo comparten tema, valen si no hay ninguno.
    # Los candidatos van en orden de posición: nsmallest desempata como sorted(...)[:n], igual que antes.
    ranked = sorted(masks)
    rows = [r for i in ranked if (i in authored or score_of(masks[i]) >= MIN_AFFINITY) and (r := admitted(i, True))]
    best = _one_per_work(index, rows, b)
    if not best:
        # Sin fuertes, o todos eran otra edición del propio libro («La merma» y «La merma / The Decline», 23/12).
        best = _one_per_work(index, [r for i in ranked if (r := admitted(i, False))], b)
    return [(i, tuple(sorted(names[c] for bit, c in enumerate(order) if mask >> bit & 1) or ['autor']))
            for _, _, _, i, mask in best]

GENEROS = tuple(name for _id, name in reading_taxonomy.asked_genres()) + ('Otro',)  # los activos del catálogo
PUBLICOS = ('infantil', 'juvenil', 'adultos')


def fold(text):
    return unicodedata.normalize('NFKD', str(text)).encode('ascii', 'ignore').decode().casefold().strip()


def abre_con_paginas(texto):
    """«Los 422 páginas…», «Ciento veinte páginas…»: delante de «páginas» solo hay un artículo y la cifra."""
    primeras = re.findall(r'\w+', texto.casefold())[:7]
    antes = primeras[:primeras.index('páginas')] if 'páginas' in primeras else []
    return any(map(NUMERAL.search, antes)) and all(w in {'los', 'las', 'sus', 'estas', 'y'} or NUMERAL.search(w) for w in antes)


def tono_y_temas(c):
    """Lo que vale de «tono» (lista cerrada) y «temas» (de 1 a 4 palabras). Lo demás se ignora: no tumba la ficha."""
    def lista(campo):
        return [str(x) for x in c[campo]] if isinstance(c.get(campo), list) else []
    por_clave = {fold(t): t for t in TONOS}
    tonos = [por_clave[k] for k in dict.fromkeys(map(fold, lista('tono'))) if k in por_clave][:2]
    vistos = {fold(g) for g in GENEROS}  # el género ya va en su campo
    temas = []
    for tema in (tildes.clean_generated(re.sub(r'\s+', ' ', x).strip(' .,;«»"')) for x in lista('temas')):
        if tema and 3 <= len(tema) <= 40 and len(tema.split()) <= 4 and fold(tema) not in vistos:
            vistos.add(fold(tema))
            temas.append(tema)
    return {**({'tono': tonos} if tonos else {}), **({'temas': temas[:4]} if temas else {})}


def compare_classification(p, c):
    """Segunda opinión de ChatGPT frente a la clasificación propia: (registro, None) o (None, motivo de rechazo).

    No cambia categorías aquí: la opinión se publica con los textos y reading_taxonomy.apply_second_opinion la aplica."""
    if not isinstance(c, dict):
        return None, 'sin clasificación'
    genre, public, reason = c.get('genero'), fold(c.get('publico', '')), str(c.get('motivo') or '').strip()
    reason = tildes.clean_generated(reason)
    if reason is None:
        return None, 'motivo con marcado del chat o nombres internos sin arreglo seguro'
    if fold(genre) not in {fold(g) for g in GENEROS}:
        return None, 'género fuera de la lista'
    if public not in PUBLICOS:
        return None, 'público fuera de la lista'
    mine = p.get('clasificacion_actual', {})
    same_genre = fold(genre) in {fold(g) for g in mine.get('generos', [])}
    same_public = public == fold(mine.get('publico', ''))
    agree = same_genre and same_public
    if not agree and len(reason) < 20:
        return None, 'no coincide y falta el motivo'
    record = {'genero_gpt': genre, 'publico_gpt': public, 'genero_nuestro': mine.get('generos', []),
              'publico_nuestro': mine.get('publico'), 'coincide': agree, 'motivo': reason}
    seasons = reading_taxonomy.opinion_seasons(c.get('temporadas'))  # fuera de lista se ignora: no tumba la ficha
    if seasons is not None:
        record['temporadas_gpt'] = seasons
    return {**record, **tono_y_temas(c)}, None


def source_hash(p):
    """Cambia si cambian los datos que sostienen el texto o el contrato; no por precios ni por los libros afines,
    que crecen con el catálogo (el constructor oculta la comparación si un afín deja de estar publicado), ni por los
    departamentos de Amazon, que sostienen la clasificación y llegan poco a poco con los listados."""
    # El árbol de Amazon (genero_amazon) tampoco entra: las rutas aprendidas cambian con cada barrido y reescribir el
    # catálogo por eso no aporta. El cambio del 23/12 (fuera «categorias» y «que_formato_elegir») sí cambia el hash una
    # vez: todos los libros vuelven a la cola para rehacerse con la entrada nueva.
    stable = {**p, 'evidencias': {k: v for k, v in p['evidencias'].items()
                                  if k not in ('afines_catalogo', 'categorias_amazon', 'genero_amazon', 'saga_amazon', *AMAZON_EVIDENCE)},
              'afines_ids': None, 'legado': None,
              'clasificacion_actual': None,  # la segunda opinión no invalida un texto ya escrito
              'modulos_permitidos': [m['modulo'] for m in p['modulos_permitidos'] if m['modulo'] != 'lecturas_afines'], 'version': VERSION}
    return hashlib.sha256(json.dumps(stable, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]


# 18/12: un fichero por clave. Con uno solo, los bucles con código distinto (GPT, Meta 9265 y los carriles, cada uno en
# su worktree) se pisaban la caché y cada arranque recalculaba los 26.000 payloads (~10 min de CPU por carril y hora).
PENDING_CACHE = '.cache/pendientes-{}.json'
PENDING_KEEP = 4  # claves vivas a la vez: una por versión de código en marcha más la del catálogo anterior
# Lo que decide el payload y el validador además del catálogo: si cambia el código, la caché no vale.
PENDING_CODE = ('scripts/reading-texts.py', 'scripts/build-reading-catalogue.py', 'scripts/check-copy-tildes.py',
                'scripts/reading_taxonomy.py', 'scripts/portada_provisional.py')
# El código que corre es el que se leyó al arrancar: mirando el disco en cada llamada, un proceso de antes de un
# despliegue guardaba sus cuentas con la clave del código nuevo y los turnos siguientes las daban por buenas (25/12).
# Los tramos «<carril>» (consultar, esperar, publicar, relevos) no cambian ningún payload: fuera de la huella. El 27/12 tres
# retoques de los carriles obligaron a rehacer 35.000 payloads cada vez, dos horas y media con las IA casi paradas.
TRAMO_CARRIL = re.compile(rb'^# <carril>.*?^# </carril>', re.S | re.M)


# 01/01: las páginas de saga (#3600) no tocaban ningún libro y aun así obligaron a validar otra vez 49.000 textos: más de
# una hora con las IA gastando el turno en fichas de poco valor. De este fichero cuenta solo lo que usa la cola.
USOS_DE_LA_COLA = {'pending', 'payload', 'saved_summary', 'source_hash', 'vigente', 'validate_block'}


def codigo_de_payload(codigo):
    return parte_usada(TRAMO_CARRIL.sub(b'', codigo), USOS_DE_LA_COLA)


def codigo_del_catalogo(codigo, propio):
    """Del generador de la web, solo lo que este fichero le pide: maquetar una página no cambia ningún texto (31/12)."""
    return parte_usada(codigo, usos_de(propio, 'catalogue'))


def _codigo_al_arrancar():
    leido = {rel: (ROOT / rel).read_bytes() if (ROOT / rel).exists() else rel.encode() for rel in PENDING_CODE}
    propio, generador = leido['scripts/reading-texts.py'], 'scripts/build-reading-catalogue.py'
    if (ROOT / generador).exists():
        leido[generador] = codigo_del_catalogo(leido[generador], propio)
    leido['scripts/reading-texts.py'] = codigo_de_payload(propio)
    return list(leido.values())


CODIGO_AL_ARRANCAR = _codigo_al_arrancar()


_HUELLA = {}


def huella_catalogo(data):
    """Hash del catálogo por trozos. El JSON entero en una sola cadena pedía 740 MB de golpe a cada carril (26/12): con
    tres a la vez el equipo se quedaba en 0,4 GB libres y nadie más podía trabajar."""
    sha = hashlib.sha256()
    for clave in sorted(data):
        valor = data[clave]
        sha.update(f'{clave}={type(valor).__name__}'.encode())
        for x in valor if isinstance(valor, list) else (valor,):
            sha.update(json.dumps(x, ensure_ascii=False, sort_keys=True).encode() + b'|')
    return sha


def pending_key(data):
    """Huella del catálogo y del código que lo convierte en payloads: cambia con la carga o con un despliegue."""
    if _HUELLA.get('data') is not data:  # un catálogo nuevo es otro objeto; recorrer sus 50 MB costaba 5 s por lote
        _HUELLA.update(data=data, sha=huella_catalogo(data))
    digest = _HUELLA['sha'].copy()
    for codigo in CODIGO_AL_ARRANCAR:
        digest.update(codigo)
    return digest.hexdigest()[:24]


def codigo_pendientes():
    return hashlib.sha256(b'|'.join(CODIGO_AL_ARRANCAR)).hexdigest()[:16]


# 30/12: la clave es la de todo el catálogo, así que un solo libro cambiado obligaba a validar otra vez los 48.000 textos
# vigentes: 90 minutos de CPU por pasada, varias al día. Lo comprobado vale para el catálogo siguiente si el código, el
# fichero y la huella del libro son los mismos. Los afines sí pueden haber cambiado: por eso caduca, y por turnos.
HEREDADO_DIAS = 7


def caduca_heredado(book_id, visto, hoy):
    """Entre 7 y 13 días según el libro: con un plazo único volverían a caducar todos el mismo día."""
    turno = int(hashlib.sha256(book_id.encode()).hexdigest()[:8], 16) % HEREDADO_DIAS
    try:
        return (hoy - datetime.strptime(visto, '%Y-%m-%d').date()).days >= HEREDADO_DIAS + turno
    except (TypeError, ValueError):
        return True


def guardados_heredados(out, key):
    """Textos ya validados por este mismo código con otro catálogo. Los que tenían algo que corregir se miran de nuevo."""
    hoy, codigo, heredados = datetime.now(ZoneInfo('Europe/Madrid')).date(), codigo_pendientes(), {}
    propia = pending_path(out, PENDING_CACHE, key)
    for f in propia.parent.glob(Path(PENDING_CACHE.format('*')).name):
        try:
            cache = read_json(f) if f != propia else None
        except (OSError, ValueError):
            continue
        if not isinstance(cache, dict) or cache.get('codigo') != codigo:
            continue
        for book_id, x in cache.get('guardados', {}).items():
            if x.get('stale') or caduca_heredado(book_id, x.get('visto'), hoy):
                continue
            if book_id not in heredados or heredados[book_id]['stamp'] < x['stamp']:
                heredados[book_id] = x
    return heredados


def pending_path(out, pattern, key):
    return Path(out) / pattern.format(key)


def load_pending_cache(out, key):
    """(libros, guardados, completa) de la caché de pending() de este catálogo y este código; si no hay, vacíos.

    completa: la escribió una pasada por todo el catálogo. Una con only (unos pocos libros) no ahorra el cálculo entero,
    así que no exime a la siguiente pasada completa de tomar el cerrojo."""
    try:
        cache = read_json(pending_path(out, PENDING_CACHE, key))
    except (OSError, ValueError):
        cache = None
    if not isinstance(cache, dict) or cache.get('clave') != key:
        return {}, {}, False
    return cache.get('libros', {}), cache.get('guardados', {}), bool(cache.get('completa'))


def write_pending_cache(out, key, books, saved, complete):
    """Escritura atómica (otro carril puede estar leyéndola) y poda de las claves viejas."""
    path = pending_path(out, PENDING_CACHE, key)
    write_json(path, {'clave': key, 'codigo': codigo_pendientes(), 'completa': complete, 'libros': books, 'guardados': saved})
    viejas = sorted(path.parent.glob(Path(PENDING_CACHE.format('*')).name), key=lambda f: f.stat().st_mtime, reverse=True)
    for f in [*viejas[PENDING_KEEP:], path.parent / 'pendientes.json']:  # pendientes.json: formato de antes del 18/12
        try:
            f.unlink()
        except OSError:
            pass


PENDING_LOCK = '.cache/pendientes-{}.lock'
PENDING_LOCK_STALE_S = 180   # quien calcula renueva el cerrojo cada pocos cientos de libros; uno parado más de esto murió
PENDING_LOCK_POLL_S = 10
# 24/12: con el equipo sin memoria el cálculo pasaba de 30 min sin escribir una línea; el bucle lo daba por colgado, lo
# mataba y la tanda siguiente empezaba de cero: cuatro horas sin una sola ficha. Cada tramo guarda lo hecho y lo dice.
PENDING_SAVE_S = 60
PENDING_SAVE_CADA = 5  # guarda uno de cada cinco avisos: escribir la caché (16 MB) cada minuto era un cuarto del cálculo (31/12)
PENDING_WAIT_LINE_S = 300


def claim_pending_cache(out, key):
    """(libros, guardados, cerrojo): con la caché caducada, un solo carril la calcula y los demás esperan su resultado.

    18/12: tras un despliegue o un catálogo nuevo los tres carriles calculaban a la vez los mismos 26.000 payloads
    (~11 min al 100 % de CPU cada uno, compitiendo entre sí). Quien consigue el cerrojo calcula; el resto espera a que
    lo suelte y lee la caché. Si el que calculaba muere, el cerrojo deja de renovarse y otro lo toma."""
    lock = pending_path(out, PENDING_LOCK, key)
    lock.parent.mkdir(parents=True, exist_ok=True)
    said = time.monotonic()
    while True:
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                stale = time.time() - lock.stat().st_mtime > PENDING_LOCK_STALE_S
            except OSError:
                continue  # lo acaban de soltar
            if stale:
                try:
                    lock.unlink()
                except OSError:
                    pass
            else:
                time.sleep(PENDING_LOCK_POLL_S)
                if time.monotonic() - said >= PENDING_WAIT_LINE_S:
                    said = time.monotonic()
                    print('  otro carril está calculando los pendientes: espero su resultado', flush=True)
            if not lock.exists():
                books, saved, complete = load_pending_cache(out, key)
                if complete:
                    return books, saved, None
            continue
        os.write(fd, f'{os.getpid()} {key}'.encode())
        os.close(fd)
        books, saved, complete = load_pending_cache(out, key)  # otro pudo terminarla justo antes
        if complete:  # no hay nada que calcular: soltarlo ya, o los demás esperarían hasta que caduque
            try:
                lock.unlink()
            except OSError:
                pass
            return books, saved, None
        return books, saved, lock


def telegrama(texto, corte):
    palabras = re.findall(r'\w+', texto)
    return len(palabras) >= TELEGRAMA_MIN and len(ENLACES.findall(texto)) < corte * len(palabras)


def encargo_de(saved, p):
    """Encargo con el que se escribió lo guardado; el anterior si algún bloque está en estilo telegrama. Mira lo mismo
    que validate_block (sin títulos): si no, un texto recién aceptado volvería a la cola."""
    encargo = saved.get('encargo') or 0
    if any(telegrama(sin_titulos(p, x.get('texto') or ''), TELEGRAMA_BLOQUE) for x in saved.get('bloques') or []):
        return min(encargo, ENCARGO - 1)
    return encargo


def vigente(summary, h):
    """El texto guardado corresponde a los datos de hoy y no le falta ni le sobra nada (con el encargo que sea)."""
    return bool(summary and summary['fuente_hash'] == h and summary['version'] == VERSION and not summary['descartados']
                and not summary['stale'])


def saved_summary(path, p, h):
    """Lo que pending() mira de un texto guardado: firma de la fuente, versión, descartados y bloques que ya no valen.

    p() da el payload completo. Solo se pide para un texto vigente: uno de otra fuente o de otra versión se reescribe
    entero, y validar lo que se va a tirar costaba más que todo lo demás (24/12: el 98 % de los guardados)."""
    saved = read_json(path)
    if not saved:
        return None
    stale, encargo = [], saved.get('encargo') or 0
    if saved.get('fuente_hash') == h and saved.get('version') == VERSION:
        full = p()
        encargo = encargo_de(saved, full)
        stale = [f"{x.get('modulo')}: " + '; '.join(errors)
                 for x in map(cleaned, saved.get('bloques', [])) if (errors := validate_block(full, x, legado=True))]
    return {'fuente_hash': saved.get('fuente_hash'), 'version': saved.get('version'),
            'descartados': bool(saved.get('descartados')), 'stale': stale, 'h': h, 'encargo': encargo}


def pending(data, out=OUT, state=None, only=None):
    """Libros publicados con textos por hacer o por corregir, en orden de prioridad.

    18/12: cada carril (Gemini, Meta, Copilot) arranca cada hora y pasaba ~13 min al 100 % de CPU calculando los
    26.000 payloads (afines y validador) antes de pedir el primer texto, y otra vez al refrescar el catálogo de main.
    El resultado por libro depende solo del catálogo, del código y del fichero guardado: se guarda en disco en la
    carpeta out, que comparten los carriles, y solo se recalcula lo que cambió (catálogo nuevo, texto guardado nuevo)."""
    state = {} if state is None else state
    key = pending_key(data)
    books_cache, saved_cache, complete = load_pending_cache(out, key)
    lock = None
    if not complete and only is None:
        books_cache, saved_cache, lock = claim_pending_cache(out, key)
        if lock is not None:
            saved_cache = {**guardados_heredados(out, key), **saved_cache}
    try:
        return _pending_rows(data, out, state, only, key, books_cache, saved_cache, lock, complete or only is None)
    finally:
        if lock is not None:
            try:
                lock.unlink()
            except OSError:
                pass


RECIENTE_DIAS = 30


def urgencia(b, hoy=None):
    """(grupo, cercanía) para ordenar de mayor a menor: 2 = por salir (antes cuanto más cerca de hoy) y,
    detrás, salido en los últimos RECIENTE_DIAS, 1 = anterior (antes lo más nuevo), 0 = próximo o reciente aún sin sinopsis, -1 = anterior y aún sin
    sinopsis: la carga trae miles por noche y escribir la ficha antes obligaba a rehacerla al llegar. Los próximos sin
    sinopsis van detrás desde el 25/12: sin nada propio que citar, el contrato de calidad devolvía lotes de 4 de 20. No vale
    source_text(): incluye `descripcion_breve`, la frase de plantilla que tienen todos los libros. 24/12 (David): «siempre presente y futuro lo más importante y
    luego ya pasado»; el orden por evidencia metía libros de hace años por delante de los de esta semana."""
    hoy = hoy or datetime.now(ZoneInfo('Europe/Madrid')).date()
    try:
        dias = (datetime.strptime((b.get('fecha_publicacion') or '')[:10], '%Y-%m-%d').date() - hoy).days
    except ValueError:
        dias = -10 ** 6
    if b.get('solo_encargo'):
        return GRUPO_ENCARGO, dias
    # Las entradas del relevo (preparar_relevo) llevan el dato ya calculado en vez de las sinopsis.
    real = b['sinopsis_real'] if 'sinopsis_real' in b else catalogue.has_real_synopsis(b)
    if dias >= -RECIENTE_DIAS:
        return (2 if real else 0), (-dias if dias >= 0 else dias - 10 ** 5)  # todo lo por salir, antes que lo salido
    return (1 if real else -1), dias


def _pending_rows(data, out, state, only, key, books_cache, saved_cache, lock, complete):
    dirty = False
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    beat = guardado = time.monotonic()
    # Cada payload busca afines entre todo el catálogo: sin el índice, categories() recorre todas las relaciones
    # por libro y afín, y el coste crece con el cubo del catálogo (con 1.800 libros, horas).
    catalogue.index_categories(data)
    rows = []
    books = published(data)
    for n, b in enumerate(books):
        if only is not None and b['id'] not in only:  # solo esos libros: el resto del catálogo cuenta para los afines
            continue
        if lock is not None and time.monotonic() - beat >= PENDING_SAVE_S:
            if time.monotonic() - guardado >= PENDING_SAVE_S * PENDING_SAVE_CADA:
                write_pending_cache(out, key, books_cache, saved_cache, False)  # a medias: si muere aquí, el siguiente sigue
                guardado = time.monotonic()
            try:
                os.utime(lock)  # sigo vivo: los otros carriles esperan en vez de calcular lo mismo
            except OSError:
                pass
            print(f'  calculando pendientes: {n} de {len(books)} libros', flush=True)
            beat = time.monotonic()
        if not portada_provisional.en_la_web(b):
            # 26/12: 409 de las 1.670 fichas de tres horas eran de autopublicados o sin portada real, que no tienen página.
            # Entran solos en la cola cuando llega su portada.
            continue
        if not catalogue.has_real_synopsis(b):
            # 25/12: 21.496 de 29.094 textos se escribieron con solo título, páginas y editorial: family() exigía 200
            # caracteres, pero contaba la frase de plantilla de descripcion_breve. Entra en la cola cuando llega su sinopsis.
            continue
        cached = books_cache.get(b['id'])
        if cached is None:
            p = payload(data, b, con_afines=False)
            cached = books_cache[b['id']] = [source_hash(p), len(p['modulos_permitidos'])]
            dirty = True
        h, modules = cached
        if not modules:
            continue
        entry = state.get(b['id'], {})
        if entry.get('hash') == h and entry.get('intentos', 0) >= MAX_ATTEMPTS:
            continue
        path = out / (b['id'] + '.json')
        try:
            st = os.stat(path)
            stamp = [st.st_mtime_ns, st.st_size]
        except OSError:
            stamp = None
        summary = None
        if stamp is not None:
            known = saved_cache.get(b['id'])
            if known and known.get('stamp') == stamp and known.get('h') == h:
                summary = known
            else:
                # Un texto vigente vuelve a la cola mientras le falten bloques que se descartaron o que el validador ya no acepta.
                summary = saved_summary(path, lambda b=b: payload(data, b), h)
                if summary is not None:
                    saved_cache[b['id']] = {**summary, 'stamp': stamp, 'visto': hoy.isoformat()}
                    dirty = True
        stale = summary['stale'] if summary else []
        al_dia = vigente(summary, h)
        if al_dia and summary['encargo'] >= ENCARGO:
            continue
        if stale:  # el motivo llega al prompt como «corregir»
            base = entry if entry.get('hash') == h else {'hash': h, 'intentos': 0}
            state[b['id']] = {**base, 'errores': list(dict.fromkeys([*base.get('errores', []), *stale]))}
        if al_dia:
            b = {**b, 'solo_encargo': True}  # viaja con el libro: el lote y el relevo vuelven a preguntar su urgencia
        grupo, cercania = urgencia(b, hoy)
        rows.append((grupo, bool(catalogue.amazon_destination(b)), cercania, modules, b))
    if dirty or lock is not None:  # si dos escriben a la vez, gana uno y el otro recalcula lo suyo
        write_pending_cache(out, key, books_cache, saved_cache, complete)
    # Primero lo próximo y lo recién salido; dentro, lo que se puede comprar, lo más cercano y con más evidencia.
    return [r[-1] for r in sorted(rows, key=lambda r: r[:4], reverse=True)]


# 18/12: la regla genérica «varía cómo empiezan los bloques» no bastaba: en las fichas del día «la edición en» abría
# el 47 % de los que_formato_elegir de GPT, «esta edición de» el 76 % de los esta_edicion de Copilot y «encaja con
# lectores» el 39 % de los para_quien de Meta. Las aperturas gastadas se miden en la propia salida (las fichas más
# recientes de la misma IA) y se dan al modelo como prohibidas por módulo: la lista sigue a lo que se repita después.
WORN = {'dir': None, 'origen': None, 'at': 0.0, 'openings': {}, 'en_fondo': False}
WORN_TTL = 30 * 60
WORN_SAMPLE = 3000
WORN_MIN_BLOCKS = 50
WORN_SHARE = 0.10
WORN_TOP = 4


def worn_openings(out, origen=None, sample=WORN_SAMPLE):
    """{módulo: [apertura, ...]}: las tres primeras palabras que abren al menos WORN_SHARE de los bloques del módulo
    en las `sample` fichas más recientes de `out` escritas por `origen` (todas si None). Cada IA repite las suyas:
    juntas, «encaja con lectores» (39 % de Meta) se diluía al 8 %. Sin salida o ilegible: {}."""
    try:
        files = sorted(Path(out).glob('isbn-*.json'), key=lambda f: f.stat().st_mtime, reverse=True)
    except OSError:
        return {}
    counts, totals, taken = {}, {}, 0
    for f in files[:sample * 4]:
        if taken >= sample:
            break
        try:
            ficha = json.loads(f.read_text(encoding='utf-8'))
            blocks = ficha.get('bloques') or []
        except (OSError, ValueError, AttributeError):
            continue
        if origen and ficha.get('origen') != origen:
            continue
        taken += 1
        for b in blocks:
            if not isinstance(b, dict) or not b.get('modulo'):
                continue
            key = ' '.join(words(str(b.get('texto') or ''))[:3])
            if not key:
                continue
            m = b['modulo']
            totals[m] = totals.get(m, 0) + 1
            by_key = counts.setdefault(m, {})
            by_key[key] = by_key.get(key, 0) + 1
    result = {}
    for m, n in totals.items():
        if n < WORN_MIN_BLOCKS:
            continue
        top = sorted((c, k) for k, c in counts[m].items() if c / n >= WORN_SHARE)
        if top:
            result[m] = [k for _, k in reversed(top)][:WORN_TOP]
    return result


def worn_section(now=None, renovar=False):
    """Párrafo del prompt con las aperturas gastadas, '' si el bucle no lo activó (WORN['dir']) o no hay ninguna."""
    if not WORN['dir']:
        return ''
    now = time.time() if now is None else now
    if now - WORN['at'] >= WORN_TTL and (renovar or not WORN['en_fondo']):
        WORN['openings'], WORN['at'] = worn_openings(WORN['dir'], WORN['origen']), now
    if not WORN['openings']:
        return ''
    lines = '\n'.join(f'- {m}: ' + ', '.join(f'«{k}»' for k in ks) for m, ks in sorted(WORN['openings'].items()))
    return ('Comienzos gastados: en las últimas fichas abren demasiados bloques de ese módulo. Ningún bloque de ese '
            'módulo puede empezar con estas palabras; empieza por el dato concreto de este libro:\n' + lines + '\n\n')


# Lo que no ayuda a escribir ni a comprobar: en un lote de 20 eran 24.000 de 80.000 caracteres (25/12).
# El puesto de ventas caduca al día siguiente y el peso no ayuda a elegir: con ellos delante, Gemini los metía en el 29 %
# de sus fichas (27/12, texto_sin_puestos.py). Siguen en `payload` para que el validador acepte lo ya escrito.
SIN_USO_PARA_IA = ('isbn13', 'idioma', 'medidas_y_peso', 'mas_vendidos_amazon')
AFINES_PARA_IA = 3


def fila_para_ia(p):
    """El libro tal como lo ve la IA: sin nombres internos y sin nada dos veces. El validador y la huella siguen mirando
    `payload` entero: aquí solo se quita lo repetido (la sinopsis iba hasta tres veces) y lo que no se puede usar."""
    ev = {k: v for k, v in p.get('evidencias', {}).items() if k not in SIN_USO_PARA_IA}
    modulos = [m['modulo'] for m in p.get('modulos_permitidos', ())]
    if 'esta_edicion' not in modulos:
        ev.pop('edicion', None)
    if ev.get('formatos_disponibles'):
        ev.pop('formato_edicion', None)
    partes = [x.strip() for x in ev.get('sinopsis_editorial', '').split('\n\n') if x.strip()]
    utiles = []
    for i, parte in enumerate(partes):
        inicio = ' '.join(words(parte.rstrip('… '))[:12])
        # La sinopsis breve es el comienzo de la completa, y la última frase («… Consta de 112 páginas…») la escribe la carga.
        if i and (any(' '.join(words(y)).startswith(inicio) for y in partes[:i]) or DESCRIPCION_PLANTILLA.search(parte)):
            continue
        utiles.append(parte)
    if utiles:
        ev['sinopsis_editorial'] = '\n'.join(utiles)
    if ev.get('afines_catalogo'):  # el bloque compara con uno o dos: cinco eran la cuarta parte del encargo
        ev['afines_catalogo'] = ev['afines_catalogo'][:AFINES_PARA_IA]
    return {'id': p['id'], 'modulos_permitidos': modulos, 'evidencias': ev, 'clasificacion_actual': p.get('clasificacion_actual')}


DESCRIPCION_PLANTILLA = re.compile(r'\bEdición de .{1,120}? en \w+.*(?:Consta de|Publicación editorial|La editorial la incluye)', re.S)


def filas_para_ia(payloads, state):
    """Las filas del lote, cada una con los motivos del rechazo anterior si los hay."""
    books = []
    for p in payloads:
        row = fila_para_ia(p)
        entry = (state or {}).get(p['id'], {})
        if entry.get('errores') and entry.get('hash') == source_hash(p):
            row['corregir'] = motivos_utiles(entry['errores'])
        books.append(row)
    return books


def motivos_utiles(errors):
    """Los motivos sin sus consecuencias: un bloque rechazado sale además como «faltan módulos» y, si era uno de dos, como
    «menos de 2 bloques»; en 150 correcciones eran 890 de 1.750 líneas que no decían qué arreglar."""
    con_motivo = {e.split(':', 1)[0] for e in errors}
    out = []
    for e in errors:
        if e.startswith('faltan módulos: '):
            faltan = [m for m in e.split(': ', 1)[1].split(', ') if m not in con_motivo]
            if faltan:
                out.append('faltan módulos: ' + ', '.join(faltan))
        elif not re.match(r'menos de \d+ bloques válidos', e):
            out.append(e)
    return out or list(errors)


MODULO_LINEA = re.compile(r'^- (?:' + '|'.join(map(re.escape, MODULES)) + r'): .+$', re.M)


def solo_modulos(texto, payloads):
    """La plantilla sin los módulos que no pide ningún libro del lote."""
    pedidos = {m['modulo'] for p in payloads for m in p['modulos_permitidos']}
    return re.sub(MODULO_LINEA.pattern + r'\n', lambda m: m.group(0) if m.group(0)[2:].split(':', 1)[0] in pedidos else '', texto, flags=re.M)


def prompt_siguiente(payloads, state=None):
    """Otro lote en la misma conversación: las reglas ya están arriba, solo van los libros y el repaso."""
    return ('Siguiente lote, con las mismas reglas y el mismo formato de respuesta (un único bloque ```json con una ficha por '
            'libro, clasificación incluida). Son libros nuevos: no reutilices frases ni comienzos de los anteriores, y en '
            'lecturas_afines usa solo el afines_catalogo de cada libro.\n\nQué responde cada bloque de este lote:\n'
            + '\n'.join(MODULO_LINEA.findall(solo_modulos(PROMPT.read_text(encoding='utf-8'), payloads))) + '\n\nLibros:\n'
            + json.dumps(filas_para_ia(payloads, state), ensure_ascii=False) + repaso_lote(payloads))


def repaso_lote(payloads):
    # Detrás de los libros, que es lo último que se lee: las reglas ya están arriba, pero en 134 lotes estos tres motivos
    # sumaron 1.000 bloques devueltos (25/12) y cada corrección es otra vuelta del único navegador.
    return ('\n\nAntes de responder, repasa cada bloque de cada libro:\n'
            f'- ¿Repite {COPY_WORDS} o más palabras seguidas de su sinopsis_editorial? Cuéntalo con tus palabras, en otro orden.\n'
            '- ¿Sus evidencias son solo título, autoría, editorial, páginas, formato o clasificación? Cita también algo propio '
            'de la obra (sinopsis_editorial, edad, saga, traducción o afines_catalogo).\n'
            '- ¿Usa solo sus modulos_permitidos y, en lecturas_afines, un título de su propio afines_catalogo (no del de otro libro)?\n'
            '- ¿Nombra a una persona, un lugar o una obra que no está en las evidencias que cita? Quítalo o cita la que lo trae.'
            if len(payloads) > 1 else '')


def build_prompt(payloads, state=None):
    """Cada libro va con los motivos del rechazo anterior: se repara en vez de abstenerse."""
    books = filas_para_ia(payloads, state)
    return worn_section() + (solo_modulos(PROMPT.read_text(encoding='utf-8'), payloads).replace('{{GENEROS}}', ', '.join(f'«{g}»' for g in GENEROS))
            .replace('{{TEMPORADAS}}', reading_taxonomy.season_prompt()).replace('{{TONOS}}', ', '.join(f'«{t}»' for t in TONOS))
            .replace('{{APERTURAS_GASTADAS}}', ', '.join(f'«{a}»' for a in APERTURAS_GASTADAS))
            .replace('{{LIBROS}}', json.dumps(books, ensure_ascii=False))) + repaso_lote(payloads)


def words(text):
    return re.findall(r'\w+', unicodedata.normalize('NFKC', text).lower())


def ngrams(text, n=COPY_WORDS, names=()):
    """Secuencias de n palabras; cada nombre (título, autores) cuenta como una sola, porque citarlo no es copiar."""
    w = words(text)
    for name in sorted((words(x) for x in names), key=len, reverse=True):
        k, i = len(name), 0
        while k > 1 and i <= len(w) - k:
            if w[i:i + k] == name:
                w[i:i + k] = ['\x00']
            i += 1
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


CORTAS = set('para como desde hasta entre sobre este esta estos estas cuando donde tras cada años pero porque según también'.split())
PROSA_COPIADA = 3


def es_copia(secuencia, propios):
    """¿Hay prosa en las palabras repetidas? «Más de 17 autores de Francia, España, Alemania» o «en Río de Janeiro en el
    año 1982» son datos que solo se dicen de una manera (25/12, rechazos reales): hacen falta tres palabras con contenido."""
    return sum(len(w) > 3 and w not in CORTAS and w not in propios and not w.isdigit() for w in secuencia) >= PROSA_COPIADA


UNIDADES = ('cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho '
            'diecinueve veinte veintiuno veintidos veintitres veinticuatro veinticinco veintiseis veintisiete veintiocho veintinueve').split()
DECENAS = 'treinta cuarenta cincuenta sesenta setenta ochenta noventa'.split()


def en_letras(n):
    """0-99 en letras y sin tildes: «34 ejercicios» tiene respaldo si la sinopsis dice «treinta y cuatro»."""
    return UNIDADES[n] if n < 30 else DECENAS[n // 10 - 3] + (f' y {UNIDADES[n % 10]}' if n % 10 else '')


def sin_tildes(text):
    return ''.join(c for c in unicodedata.normalize('NFD', text) if unicodedata.category(c) != 'Mn')


def as_text(value):
    return ' '.join(map(str, value)) if isinstance(value, list) else str(value)


def validate_block(p, x, legado=False):
    """Errores de un bloque; las cifras y los nombres tienen que estar en las evidencias que el propio bloque cita.

    Con `legado` (lo ya guardado: valid_blocks, saved_summary) valen también los módulos retirados y las evidencias
    de antes del 23/12 («categorias» de IA): endurecer la entrada no retira de golpe lo publicado.
    25/12: los afines cambian con cada carga (se recalculan entre todo el catálogo) y no entran en la huella del libro.
    Volver a exigir los de hoy a un texto escrito con los de ayer mandaba repetir fichas buenas y retiraba ese bloque
    al publicar (~12.000 marcas acumuladas en los estados): lo que depende de los afines se mira solo al entrar."""
    allowed = {m['modulo'] for m in p['modulos_permitidos']}
    evidence = p['evidencias']
    if legado and p.get('legado'):
        allowed |= set(p['legado'].get('modulos', ()))
        evidence = {**p['legado'].get('evidencias', {}), **evidence}
    if not isinstance(x, dict) or x.get('modulo') not in allowed:
        return ['módulo no permitido']
    text, keys = x.get('texto'), x.get('evidencias')
    if not isinstance(text, str) or not 80 <= len(text.strip()) <= 650 or '\n' in text.strip():
        return ['texto: entre 80 y 650 caracteres, sin saltos de línea']
    if not isinstance(keys, list) or not keys or any(k not in evidence for k in keys):
        return ['evidencias inexistentes']
    if tildes.clean_generated(text) != text:
        return ['marcado del chat o nombres internos de los datos: escribe para el lector, sin claves como formatos_disponibles']
    # 18/12: los puntos dentro de un título citado («Traducción alemán-español. Aprendizaje… (4ª ed.). Guía») no
    # cierran frase; contaban como tales y Copilot no salía de las correcciones.
    # Las comprobaciones de vocabulario miran el texto sin los títulos: «…música, retórica y ritmo en la poesía…» es
    # el nombre de un afín, no una valoración, y ninguna corrección puede quitarlo (la ficha se perdía tras tres turnos).
    plain = sin_titulos(p, text)
    # «J. Rodríguez», «EE. UU.»: el punto de una inicial o abreviatura no cierra frase (25/12, isbn-9785010151386).
    frases = re.findall(r'(?<!\b[A-ZÁÉÍÓÚÑ])(?<!\b[A-ZÁÉÍÓÚÑ][A-Z])(?<!\b(?:n|p|c)\.º)[.!?](?:\s|$)', plain.strip())
    errors = ['más de cuatro frases'] if len(frases) > 4 else []
    if not legado and telegrama(plain, TELEGRAMA_BLOQUE):
        errors.append('telegrama: faltan artículos y posesivos')
    if meta := META.search(plain):
        errors.append('habla de las fuentes en vez de informar: ' + meta.group(0).lower())
    if tell := AI_TELLS.search(plain):
        errors.append('muletilla: ' + tell.group(0).lower())
    if cifra := PAGINAS_CONCORDANCIA.search(plain):
        errors.append(f'concordancia: «{cifra.group(0)}» (las N páginas, no los N páginas)')
    if TAXONOMY.search(plain):
        errors.append('nombra las categorías del catálogo: explica el parecido para el lector (tema, tono, público, autoría)')
    afines_de_entonces = legado and x['modulo'] == 'lecturas_afines'
    if x['modulo'] == 'lecturas_afines' and not afines_de_entonces and not linked(p, text) and not compara_tomos(p, text):
        errors.append('no nombra ningún título de afines_catalogo')
    cited = ' '.join(as_text(evidence[k]) for k in keys)
    if x['modulo'] == 'lecturas_afines':  # nombrar un afín trae su título y su autoría aunque no cite afines_catalogo
        cited += ' ' + as_text(evidence.get('afines_catalogo', []))
    de_afines = respaldo_de_afines(p, text) if x['modulo'] == 'lecturas_afines' or 'afines_catalogo' in keys else ''
    cited += ' ' + de_afines
    own = evidence.get('titulo', '') + ' ' + as_text(evidence.get('autores', ''))
    source = evidence['sinopsis_editorial']
    # Los títulos de los afines también son nombres: una saga cuya sinopsis cita el otro volumen no es copia.
    names = [*title_forms(evidence.get('titulo', '')), *evidence.get('autores', []),
             *(f for t in (p.get('afines_ids') or {}) for f in title_forms(t))]
    propios = {m.lower() for m in re.findall(r'(?<=[\w,;] )[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+', text)}
    if copiadas := {g for g in ngrams(text, COPIA_SEGUIDA, names) & ngrams(source, COPIA_SEGUIDA, names) if es_copia(g, propios)}:
        # Con la frase: «copia de la sinopsis» a secas se corregía a ciegas (450 devoluciones en 150 correcciones, 25/12).
        w = words(text)
        frase = next((' '.join(w[i:i + COPIA_SEGUIDA]) for i in range(len(w)) if tuple(w[i:i + COPIA_SEGUIDA]) in copiadas), '')
        errors.append(f'copia {COPIA_SEGUIDA} palabras seguidas de la sinopsis' + (f' («{frase}»)' if frase else ''))
    numbers = set(re.findall(r'\d+', text)) - set(re.findall(r'\d+', cited + ' ' + own))
    dichas = sin_tildes(cited.lower())
    numbers = {n for n in numbers if not (n.isdigit() and int(n) < 100 and re.search(rf'\b{en_letras(int(n))}\b', dichas))}
    if numbers and not afines_de_entonces:
        errors.append('cifras sin respaldo: ' + ', '.join(sorted(numbers)))
    spans = title_spans(p, text)
    claims = {m.group(0).lower() for m in CLAIMS.finditer(text) if not any(a <= m.start() and m.end() <= b for a, b in spans)}
    claims -= {m.group(0).lower() for m in CLAIMS.finditer(source + ' ' + de_afines)}
    if claims:
        errors.append('afirmaciones sin respaldo: ' + ', '.join(sorted(claims)))
    # «conversación magistral», «protagonista brillante», «ritmo rápido»: si lo dice la sinopsis es un dato del libro.
    if opinion := next((m for m in OPINION.finditer(plain)
                        if (v := 'ritmo' if 'ritmo' in m.group(0).lower() else m.group(0).lower()) not in DEL_LIBRO
                        or v not in source.lower()), None):
        errors.append('valoración: ' + opinion.group(0).lower())
    known = set(words(sin_tildes(cited + ' ' + own)))
    # Mayúscula a mitad de frase = nombre propio: tiene que venir de las evidencias citadas.
    names = {m.group(0) for m in re.finditer(r'[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+', text)
             if (before := text[:m.start()].rstrip()) and before[-1] not in '.!?¿¡«"(:\n'}
    iniciales = ''.join(w[0] for w in re.findall(r'[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+', cited))  # «FMI» por «Fondo Monetario Internacional»
    unknown = sorted(n for n in names if sin_tildes(n.lower()) not in known | GENERIC_NAMES
                     and not (n.isupper() and (3 <= len(n) <= 6 and n in iniciales or re.fullmatch('[IVX]+', n))))  # «siglo XX»
    if unknown and not afines_de_entonces:
        errors.append('nombres sin respaldo: ' + ', '.join(unknown[:5]))
    return errors


def cleaned(x):
    """El bloque con el texto ya sin marcado ni nombres internos; si no tiene arreglo queda igual y no valida."""
    if isinstance(x, dict) and isinstance(x.get('texto'), str):
        text = tildes.clean_generated(x['texto'])
        if text is not None:
            return {**x, 'texto': text}
    return x


def valid_blocks(p, blocks):
    """Bloques guardados que siguen pasando el validador vigente: endurecerlo retira lo que ya no cumple."""
    return [x for x in map(cleaned, blocks or []) if not validate_block(p, x, legado=True)]


def title_forms(title):
    """El título completo y su forma corta: sin paréntesis de edición o colección ni subtítulo tras «:» o « - »."""
    short = re.split(r'\s+[-–—]\s+|:\s', re.sub(r'\s*\([^)]*\)', '', title))[0].strip(' .,;')
    return {f for f in (title.strip(), short) if len(f) >= 8 or f == title.strip()}


def title_spans(p, text):
    """Tramos del texto que nombran un título (el propio o un afín): «(Best Seller | Ficción)» es el nombre de una
    colección, no una afirmación. Solo queda exenta la palabra que cae entera dentro de la mención; si la forma corta
    de un título («Televisión») coincide con otra frase del texto («serie de televisión»), esa sigue necesitando
    respaldo porque la mención no cubre «serie de»."""
    titles = [p['evidencias'].get('titulo', ''), *(p.get('afines_ids') or {})]
    forms = {f for t in titles if t for f in title_forms(t) if f}
    return [(m.start(), m.end()) for f in forms for m in re.finditer(re.escape(f), text, flags=re.IGNORECASE)]


def sin_titulos(p, text):
    """El texto con cada título citado (propio o afín) cambiado por una palabra sin puntuación."""
    merged = []
    for a, b in sorted(title_spans(p, text)):  # la forma corta cae dentro de la completa: se funden
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        elif b > a:
            merged.append([a, b])
    for a, b in reversed(merged):
        text = text[:a] + 'Título' + text[b:]
    return text


def linked(p, text):
    """Ids de los libros afines que el texto nombra por su título (completo o en su forma corta)."""
    folded, afines = text.casefold(), p.get('afines_ids', {})
    exactos = [i for title, i in afines.items() if any(f.casefold() in folded for f in title_forms(title))]
    if exactos:
        return exactos
    # 25/12: el encargo pide el título corto y la IA escribe «Redes» por «Redes (Invisible 2)» o «Diamante y perla» sin su
    # «01»: 7 de 8 devoluciones por no nombrar afines eran esto, y cada una cuesta un turno.
    propio, text = p['evidencias'].get('titulo', ''), COMILLAS.sub('', text)
    return [i for title, i in afines.items() if any(
        re.search(rf'(?<!\w){re.escape(f)}(?!\w)', text) and f not in propio for f in formas_naturales(title))]


def respaldo_de_afines(p, text):
    """Lo que el catálogo dice de los afines que el texto nombra. La IA recibe un resumen de cada uno, pero la conversación
    y lo que sabe del libro le dan más: de 420 textos devueltos el 26/12 por «nombres sin respaldo», 279 daban nombres que
    están en la sinopsis de ese afín («Izuku Midoriya», «San Petersburgo»). Un nombre de fuera se sigue devolviendo."""
    textos = (p.get('legado') or {}).get('textos_afines') or {}
    ids = linked(p, text) or (list(textos) if compara_tomos(p, text) else [])
    return ' '.join(textos.get(i, '') for i in ids)


def compara_tomos(p, text):
    """El texto compara el libro con otro tomo de su serie: «Wandance continúa en su octava entrega…». Los afines de un
    manga suelen ser sus otros tomos y se nombran por la serie, que también está en el título propio (26/12)."""
    propio = formas_naturales(p['evidencias'].get('titulo', ''))
    serie = {f for title in p.get('afines_ids', {}) for f in formas_naturales(title)} & propio
    return bool(OTRO_TOMO.search(text)) and any(re.search(rf'(?<!\w){re.escape(f)}(?!\w)', text) for f in serie)


COMILLAS = re.compile('["«»“”]')
NUMERO_FINAL = re.compile(r'[\s.,;]*(?:n\.?[ºo°]\s*|vol(?:umen|\.)?\s*|tomo\s*|#)?\d{1,3}$', re.I)


CORTE_DE_TITULO = re.compile(r'\s+[-–—/|]\s+|:\s+|(?<!\b[Nn]úm)\.\s+|(?<=[?!])\s+|\s*·\s*|\s+(?:\d{1,2}\.?ª\s*)?(?=[Ee]dici[oó]n\b)|'
                             r'\s*\b(?:n[º°?]|[Nn]úm\.?|(?:vol|VOL|Vol)\.?)\s*(?:\d{1,3}(?:/\d{1,3})?|[IVX]+)(?=[\s:.]|$)[\s:.]*')
OTRO_TOMO = re.compile(r'\b(?:tomo|volumen|entrega|episodio|n[uú]mero|parte|n[º°])s?\b', re.I)
TRAMO_GENERICO = re.compile(r'\b(?:edici[oó]n|vol(?:umen)?|parte|libro|novela|manga|c[oó]mic|gu[ií]a|saga|serie|colecci[oó]n|tomo|cuaderno|'
                            r'historia|aventura|actividades|años)s?\b', re.I)


def formas_naturales(title):
    """Cómo se nombra de viva voz: sin paréntesis, hasta cada «:», « - », « / » o punto, y sin el número final. También el
    tramo con nombre propio que va detrás: «K-pop Academy, 5. El espíritu del tigre: Libro 5» se cita «El espíritu del
    tigre» (26/12), y hasta una coma si ya van tres palabras. «Edición especial» o «Segunda parte» no nombran ningún libro."""
    title = COMILLAS.sub('', title)
    base = re.sub(r'\s*\([^)]*\)', '', title).strip()
    cortes = list(CORTE_DE_TITULO.finditer(base))
    formas = {base, *(base[:m.start()] for m in cortes)}
    formas |= {f for m in re.finditer(r',\s', base) if (f := base[:m.start()]).count(' ') >= 2 and len(f) >= 12}
    tramos = [base[a.end():b.start() if b else None] for a, b in zip(cortes, [*cortes[1:], None])]
    formas |= {t for t in tramos if len(t) >= 9 and t[:1].isupper() and not TRAMO_GENERICO.search(t)}
    formas.add(re.sub(r'(?:\s*\([^()]*\))+\s*$', '', title))  # «101 casos (asombrosos) para descifrar… (¿Quién ha sido? 3)»
    formas |= {NUMERO_FINAL.sub('', f) for f in formas}
    return {f for f in (f.strip(' .,;') for f in formas) if len(f) >= 4 and not f.isdigit()}


def errores_del_bloque(p, x):
    """Todo lo que se le exige a un bloque por sí solo, sin mirar los demás de su ficha."""
    problems = validate_block(p, x)
    if not problems and (gastada := APERTURA_GASTADA.match(x['texto'].strip())):
        problems = [f'empieza con una fórmula gastada («{gastada.group(0)}»): abre con el dato propio de este libro']
    if not problems and x['modulo'] == 'para_quien' and not NOMBRA_LECTOR.search(x['texto']):
        problems = ['no dice a qué lector se lo recomiendas: nómbralo en la primera frase y no cuentes la trama']
    if not problems and x['modulo'] != 'edad_y_formato' and abre_con_paginas(x['texto']):
        problems = ['abre con el número de páginas: empieza por lo que cuenta o enseña el libro']
    # Un cuento sobre el transporte, o con una mochila en la trama, sí puede decirlo.
    if (not problems and (comodin := INTERCAMBIABLE.search(x['texto']))
            and comodin.group(0).lower() not in p['evidencias'].get('sinopsis_editorial', '').lower()):
        problems = [f'«{comodin.group(0)}» vale para cualquier libro o es un descarte obvio: usa un dato propio de este']
    if not problems and (ficha := FICHA_FUENTE.search(sin_titulos(p, x['texto'])) or FECHA_ISO.search(x['texto'])
                         or MOVIL_PLANTILLA.search(x['texto'])):
        problems = [f'«{ficha.group(0)}» habla de la ficha o del catálogo, vuelca la fecha ISO o es plantilla: escribe '
                    'el dato para el lector («el 17 de septiembre de 2026») y no cuentes lo que consta en la ficha']
    if not problems and (inferida := inferencia(sin_titulos(p, x['texto']))):
        problems = [f'{inferida[0]}: «{inferida[1]}» deduce del título o del formato, o atribuye opiniones o lecturas '
                    'sin fuente: di solo lo que documentan las evidencias, o deja el módulo vacío']
    # Contrato de calidad (23/12): un bloque que solo se apoya en la ficha (título, páginas, formato) o en la
    # clasificación de Amazon vale para cualquier libro del mismo género; tiene que citar algo propio de la obra.
    if not problems and not set(x['evidencias']) - BASIC - LABEL_EVIDENCE:
        problems = ['solo cita datos de ficha o la clasificación de Amazon: apóyalo en algo propio de esta obra '
                    '(sinopsis_editorial, edad, saga, traducción o afines)']
    return problems


def validate_text(p, t):
    """Devuelve (bloques aceptados, errores). Un bloque malo se descarta y su motivo vuelve al prompt para repararlo."""
    if not isinstance(t, dict) or t.get('id') != p['id']:
        return [], ['id distinto']
    blocks = t.get('bloques')
    if not isinstance(blocks, list) or len(blocks) > len(MODULES):
        return [], ['bloques: lista inválida']
    if not blocks:
        return [], ['sin bloques: no se admite abstenerse, escribe los módulos permitidos con lo que sí dicen las evidencias']
    accepted, errors = [], []
    for x in map(cleaned, blocks):
        problems = errores_del_bloque(p, x)
        if not problems and x['modulo'] in {y['modulo'] for y in accepted}:
            problems = ['módulo repetido']
        mine = set(words(x['texto'])) if not problems else set()
        if not problems and any(len(mine & set(words(y['texto']))) > 0.6 * len(mine) for y in accepted):
            problems = ['repite otro bloque']
        if problems:
            errors.append(f"{x.get('modulo') if isinstance(x, dict) else '?'}: " + '; '.join(problems))
            continue
        texto = restore_accents_outside(x['texto'].strip(), title_spans(p, x['texto'].strip()))
        accepted.append({'modulo': x['modulo'], 'texto': texto, 'evidencias': x['evidencias'],
                         **({'enlaces': linked(p, x['texto'])} if x['modulo'] == 'lecturas_afines' else {})})
    missing = sorted({m['modulo'] for m in p['modulos_permitidos']} - {x['modulo'] for x in accepted})
    if missing:
        errors.append('faltan módulos: ' + ', '.join(missing))
    # Umbral: al menos dos evidencias distintas y una que no sea un dato bibliográfico básico.
    keys = {k for x in accepted for k in x['evidencias']}
    if accepted and (len(keys) < 2 or not keys - BASIC):
        return [], errors + ['por debajo del umbral: solo datos básicos']
    if len(accepted) < min(MIN_BLOCKS, len(p['modulos_permitidos'])):
        return [], errors + [f'menos de {MIN_BLOCKS} bloques válidos']
    return accepted, errors


def extract_json(answer):
    fenced = re.findall(r'```(?:json)?\s*(\{.*?\})\s*```', answer, re.S)
    for chunk in fenced[::-1] + [answer[answer.find('{'):answer.rfind('}') + 1]]:
        try:
            value = json.loads(chunk)
        except ValueError:
            continue
        if isinstance(value, dict) and isinstance(value.get('fichas'), list):
            return value['fichas']
    return None


def rescatar_fichas(answer):
    """Las fichas enteras de una respuesta cuyo JSON no abre: una llave de más o un corte solo pierden lo dañado.

    26/12: Meta cerraba las 20 fichas con una llave de más («]}]}}]}») y el lote se tiraba entero, tres veces por lote,
    seis lotes seguidos. Solo para respuestas terminadas: `answer_label` sigue exigiendo el JSON completo."""
    inicio = re.search(r'"fichas"\s*:\s*\[', answer)
    if not inicio:
        return None
    rows, pos, abrir = [], inicio.end(), json.JSONDecoder()
    while (pos := answer.find('{', pos)) >= 0:
        try:
            value, fin = abrir.raw_decode(answer, pos)
        except ValueError:
            # Ficha rota: se salta a la siguiente que empiece por su id.
            otra = re.compile(r'\{\s*"id"\s*:').search(answer, pos + 1)
            if not otra:
                break
            pos = otra.start()
            continue
        if isinstance(value, dict) and value.get('id'):
            rows.append(value)
        pos = fin
    return rows or None


def answer_label(ids):
    def label(answer):
        rows = extract_json(answer or '')
        if rows is None:
            return 'JSON_TRUNCADO'
        return 'JSON_VALIDO' if sorted(r.get('id') for r in rows if isinstance(r, dict)) == sorted(ids) else 'IDS_INCORRECTOS'
    return label


def save_results(payloads, rows, state, out=OUT, origen='chatgpt-web'):
    by_id = {r.get('id'): r for r in rows if isinstance(r, dict)}
    saved = rejected = 0
    motivos, opiniones = {}, {}
    for p in payloads:
        entry = state.setdefault(p['id'], {})
        h = source_hash(p)
        if entry.get('hash') != h:
            entry.update(hash=h, intentos=0)
        entry['intentos'] += 1
        t = by_id.get(p['id'])
        if t is not None:
            record, _why = compare_classification(p, t.get('clasificacion'))
            if record:
                opiniones[p['id']] = record
        blocks, errors = ([], ['sin respuesta']) if t is None else validate_text(p, t)
        entry['errores'] = errors
        old = read_json(out / (p['id'] + '.json'))
        kept = valid_blocks(p, old.get('bloques')) if old and old.get('fuente_hash') == h else []
        # Una reparación completa lo guardado (puede traer solo el módulo que faltaba); una peor no lo sustituye.
        merged = blocks + [x for x in kept if x['modulo'] not in {y['modulo'] for y in blocks}]
        repaired = (old and old.get('fuente_hash') == h and not errors
                    and (old.get('descartados') or encargo_de(old, p) < ENCARGO))
        blocks = merged if blocks and (len(merged) > len(kept) or repaired) else []
        if not blocks:  # se reintenta con los motivos hasta MAX_ATTEMPTS
            rejected += 1
            for e in motivos_utiles(errors) or ['válido, pero ya había uno igual de completo guardado']:
                corto = re.sub(r'^\w+: ', '', e).split(':', 1)[0][:60]
                motivos[corto] = motivos.get(corto, 0) + 1
            continue
        record = {'id': p['id'], 'familia': p['familia'], 'bloques': blocks,
                  'descartados': errors, 'version': VERSION, 'encargo': ENCARGO, 'fuente_hash': h, 'origen': origen}
        write_json(out / (p['id'] + '.json'), record)
        saved += 1
    if opiniones:  # de una vez: son 4 MB y se reescribían por cada libro
        merge_json(CLASIFICACION if out is OUT else out / 'clasificacion.opiniones', opiniones)  # fuera de *.json: publish copia solo textos
    if motivos:  # sin esto un lote entero perdido no decía por qué (25/12)
        print('  sin guardar: ' + ', '.join(f'{m}×{n}' for m, n in sorted(motivos.items(), key=lambda x: -x[1])), flush=True)
    return saved, rejected


def instant_power(pg, _level=None):
    """Selector de ChatGPT al mínimo (Instant) para los textos de fichas.

    Prueba del 02/11/2026 con los mismos 5 libros: Instant tarda ~136 s por lote frente a 163-291 s en
    High y el validador acepta los mismos bloques (88 % frente a 90 %). Se lleva al extremo con flechas, sin depender del idioma.
    """
    try:
        button = pg.locator('button[aria-label*="modelo" i], button[aria-label*="model" i]').first
        button.wait_for(state='visible', timeout=20000)
        button.click()
        pg.wait_for_timeout(1200)
        slider = pg.locator('[role="slider"]').first
        found = bool(slider.count())
        if found:
            slider.focus()
            for _ in range(4):
                pg.keyboard.press('ArrowLeft')
                pg.wait_for_timeout(600)
        pg.keyboard.press('Escape')
        pg.wait_for_timeout(500)
        return found
    except Exception:  # noqa: BLE001 - sin selector se escribe con el nivel que haya
        return False


def rrss():
    """Navegador y proyecto de ChatGPT de RRSS, solo importados: sus ficheros no cambian."""
    # El horario de descanso 00-07 h es de las redes sociales (parecer uso humano); los textos de la
    # web trabajan toda la noche (David, 02/11/2026), así que este proceso queda fuera de esa regla.
    os.environ['RRSS_NIGHT_OK'] = '1'
    sys.path.insert(0, str(RRSS_TOOLS))
    import chatgpt_consult
    return chatgpt_consult


def json_label(answer):
    return 'JSON_VALIDO' if extract_json(answer or '') is not None else 'JSON_TRUNCADO'


def needs_login(pg, cc):
    """ChatGPT sin sesión útil: pantalla de login o sin editor (cookie caducada que ya no abre el chat)."""
    chatgpt_pausa.comprobar_pagina(pg)
    if 'auth' in pg.url or 'login' in pg.url or cc._login_button_visible(pg):
        return True
    try:
        pg.locator('[contenteditable="true"]').first.wait_for(state='visible', timeout=45000)
        return False
    except Exception:  # noqa: BLE001 - sin editor no se puede escribir
        return True


def open_logged_in(pg, cc, port):
    """Abre el proyecto; si pide login, copia la sesión de otro Edge vivo (`chatgpt_edge.ensure_session`) y recarga.
    03/12: el Edge de textos se reinicia por memoria sin sesión (o con la cookie caducada) y cada lote se apartaba
    con ChatGPTLoginRequired toda la noche aunque otros Edge tenían sesión. Solo si ninguno la tiene se avisa a David."""
    pg.goto(cc.PROJECT_URL, wait_until='domcontentloaded', timeout=40000)
    pg.wait_for_timeout(6000)
    if not needs_login(pg, cc):
        return
    try:
        import chatgpt_edge
        recovered = chatgpt_edge.ensure_session(port, force=True)
    except Exception as exc:  # noqa: BLE001 - RRSS sin ensure_session: se avisa como antes
        print(f'  sin copia de sesión: {type(exc).__name__}', flush=True)
        recovered = False
    if recovered:
        pg.goto(cc.PROJECT_URL, wait_until='domcontentloaded', timeout=40000)
        pg.wait_for_timeout(6000)
        if not needs_login(pg, cc):
            return
    cc.notify_login_needed(port)
    raise cc.ChatGPTLoginRequired('ChatGPT pide iniciar sesión: lo hace David')


def chat(question, port, wait_min, follow_up):
    """Un chat nuevo con varios turnos: tras cada respuesta, `follow_up(respuesta, turno)` da el siguiente mensaje
    o None. El turno del navegador se toma solo para escribir; la espera de cada respuesta va sin él."""
    chatgpt_pausa.comprobar_pausa()
    os.environ['RRSS_CHATGPT_CDP_PORT'] = str(port)
    # 01/12: el Edge de libros (9240) compartia perfil con el 9224 de RRSS; dos Edge con el mismo --user-data-dir no conviven y cada
    # arranque cerraba el del otro (respuestas de RRSS con TargetClosedError todo el dia). Perfil propio: chatgpt_edge copia las cookies del 9223.
    # 31/12: lo mismo pasaba entre el 9240 y el 9263: el perfil de libros es solo del 9240 y cada puerto distinto lleva el suyo.
    os.environ.setdefault('RRSS_CHATGPT_EDGE_PROFILE', 'C:\\Temp\\rrss-davidporto-chatgpt-libros' + ('' if port == 9240 else f'-{port}'))
    cc = rrss()
    import action_ledger as al
    import browser_common as bc
    from playwright.sync_api import sync_playwright
    p = sync_playwright().start()
    pg = owned = None
    try:
        target, turn = cc.browser_target()
        message, n = question, 0
        while message:
            with al.browser_session(wait_minutes=40, name=turn):
                chatgpt_pausa.comprobar_pausa()
                if pg is None:
                    browser = bc.connect_cdp(p.chromium, f'http://127.0.0.1:{target}')
                    if not browser.contexts:
                        raise RuntimeError('CDP sin contexto ChatGPT')
                    bc.sweep_orphans(target)  # 26/12: un proceso cortado o reiniciado dejaba su pestaña (4 en un día, hasta 9 h)
                    pg = browser.contexts[0].new_page()
                    # 02/12: la pestaña se anota como propia (id CDP + PID). Sin eso, `close_if_idle` de OTRO proceso en el mismo Edge la veía
                    # ajena y cerraba el navegador a media respuesta (autores con TargetClosedError en bucle mientras corrían las editoriales).
                    owned = bc.register_owned(pg, target)
                    open_logged_in(pg, cc, target)
                    cc.assert_expected_project(pg.url)
                    instant_power(pg)
                chatgpt_pausa.comprobar_pagina(pg)
                before = pg.locator(cc.ASSISTANT).count() if n else 0
                # 22/12: el proyecto tarda en cargar y, al enviar, navega de /project a /c/<id>. El clic se hacía, pero
                # Playwright esperaba esa navegación 30 s y daba el turno por fallido: una hora con el mismo autor.
                pg.locator('[contenteditable="true"]').first.fill(message, timeout=60000)
                pg.wait_for_timeout(2000)
                pg.locator(cc.SEND_BUTTON).first.click(no_wait_after=True, timeout=60000)
                pg.wait_for_timeout(6000)
            # En un turno posterior, sin esperar al mensaje nuevo se releería la respuesta anterior (ya es JSON válido).
            for _ in range(20 if n else 0):
                if pg.locator(cc.ASSISTANT).count() > before:
                    break
                pg.wait_for_timeout(3000)
            def label(answer):
                chatgpt_pausa.comprobar_texto(answer)
                chatgpt_pausa.comprobar_pagina(pg)
                return json_label(answer)

            chatgpt_pausa.comprobar_pagina(pg)
            try:
                answer, _ = cc._wait_answer(pg, wait_min if n == 0 else max(3, min(wait_min, 10)), label)
            except Exception as exc:
                if isinstance(exc, chatgpt_pausa.ChatGPTUnusualActivity):
                    raise
                if not pg.is_closed():
                    chatgpt_pausa.comprobar_pagina(pg)
                raise
            chatgpt_pausa.comprobar_texto(answer)
            chatgpt_pausa.comprobar_pagina(pg)
            n += 1
            if n == 1 and not answer:
                raise RuntimeError('respuesta no confirmada de ChatGPT: fin de plazo')
            message = follow_up(answer, n)
    finally:
        try:
            if pg is not None:
                pg.close()
        finally:
            bc.forget_owned(owned)
            p.stop()
        cc._close_dedicated_if_idle()


HINTS = (  # motivo del validador -> instrucción concreta para la corrección
    ('cifras sin respaldo', 'cada cifra tiene que estar literalmente en las evidencias que cita el bloque (o en el título); si no, quítala'),
    ('nombres sin respaldo', 'quita los nombres propios que no estén en las evidencias citadas: nada de autores, obras ni lugares traídos de fuera'),
    ('no nombra ningún título', 'nombra uno o dos títulos de afines_catalogo tal como aparecen, sin comillas'),
    ('más de cuatro frases', 'máximo cuatro frases (cuenta cada punto, exclamación o interrogación final)'),
    ('copia', 'reformula con palabras propias: no repitas ocho palabras seguidas de la sinopsis'),
    ('valoración', 'describe sin valorar ni recomendar'),
    ('muletilla', 'quita la muletilla y di el dato concreto'),
    ('telegrama', 'escribe frases completas, con sus artículos y posesivos («la novela sigue a una viuda», no «novela sigue a viuda»)'),
    ('habla de las fuentes', 'no menciones fuentes ni datos ausentes: escribe con lo que sí hay'),
    ('categorías', 'explica el parecido por tema, tono, público o autoría, sin decir «categoría»'),
    ('entre 80 y 650', 'el texto va de 80 a 650 caracteres en un solo párrafo'),
    ('repite otro bloque', 'que no repita lo que dice otro bloque de la ficha'),
)


def citar_lo_usado(p, x):
    """Añade al bloque la evidencia que ya usa y no citó: un nombre o una cifra que sí está en los datos de su libro. Es
    un olvido de forma, no un dato inventado, y devolverlo costaba otro turno. Lo que no está en ninguna se rechaza igual."""
    keys, texto, evidence = x.get('evidencias'), x.get('texto'), p['evidencias']
    if not isinstance(keys, list) or not isinstance(texto, str) or any(k not in evidence for k in keys):
        return
    usado = {m.group(0).lower() for m in re.finditer(r'[A-ZÁÉÍÓÚÑ][\wáéíóúñü]+|\d+', texto)}
    faltan = usado - set(words(' '.join(as_text(evidence[k]) for k in keys)))
    for k, v in evidence.items():
        if faltan and k not in keys and (halla := faltan & set(words(as_text(v)))):
            if any(h.isdigit() or len(h) > 3 for h in halla):
                keys.append(k)
                faltan -= halla


def absorb(payloads, fichas, rows, improving=False):
    """Funde un turno en las fichas: el bloque nuevo sustituye al del mismo módulo si el anterior no pasaba el
    control o, en el turno de mejora, si el nuevo también pasa y es más completo."""
    for r in rows:
        p = payloads.get(r.get('id')) if isinstance(r, dict) else None
        if not p or not isinstance(r.get('bloques'), list):
            continue
        ficha = fichas.setdefault(p['id'], {'id': p['id'], 'bloques': []})
        if isinstance(r.get('clasificacion'), dict) and not ficha.get('clasificacion'):
            ficha['clasificacion'] = r['clasificacion']  # la opinión llega en el primer turno; las correcciones solo traen bloques
        blocks = ficha['bloques']
        for x in r['bloques']:
            if not isinstance(x, dict):
                continue
            citar_lo_usado(p, x)
            i = next((k for k, y in enumerate(blocks) if y.get('modulo') == x.get('modulo')), None)
            if i is None:
                blocks.append(x)
            elif improving:
                if not validate_block(p, x) and len(str(x.get('texto', ''))) > len(str(blocks[i].get('texto', ''))):
                    blocks[i] = x
            elif validate_block(p, blocks[i]):
                blocks[i] = x


def apuntar_rechazos(p, ficha, carpeta=None):
    """Guarda los bloques que se devuelven, con su motivo: con ellos se mide una regla antes de cambiarla
    (scripts/banco_reglas_textos.py). Solo donde corre el bucle, y un fallo de disco no para la consulta."""
    carpeta = carpeta or OUT.parent / 'rechazos'
    if not carpeta.parent.is_dir() or not isinstance(ficha, dict):
        return
    filas = [{'id': p['id'], 'motivo': '; '.join(e), 'bloque': x} for x in ficha.get('bloques') or []
             if isinstance(x, dict) and isinstance(x.get('texto'), str) and (e := errores_del_bloque(p, cleaned(x)))]
    if not filas:
        return
    try:
        carpeta.mkdir(exist_ok=True)
        with open(carpeta / f'{datetime.now():%Y-%m-%d}.jsonl', 'a', encoding='utf-8') as f:
            f.write(''.join(json.dumps(x, ensure_ascii=False) + '\n' for x in filas))
    except OSError as exc:
        print(f'  rechazos sin apuntar: {exc}', flush=True)


def repair_message(payloads, fichas):
    """Mensaje de corrección en el mismo chat con los motivos de cada ficha, o None si todas pasan."""
    lines, hints = [], []
    for p in payloads.values():
        if p['id'] not in fichas:
            lines.append(f"- {p['id']}: falta la ficha completa")
            continue
        _, errors = validate_text(p, fichas[p['id']])
        apuntar_rechazos(p, fichas[p['id']])
        if 'módulo no permitido' in ' '.join(errors):
            errors.append('módulos permitidos: ' + ', '.join(m['modulo'] for m in p['modulos_permitidos']))
        lines += [f"- {p['id']}: {e}" for e in (motivos_utiles(errors) if errors else ())]
        hints += [h for key, h in HINTS for e in errors if key in e]
    if not lines:
        return None
    return ('Algunos bloques no pasan el control de calidad. Corrige solo estos, con las mismas reglas y las mismas evidencias de cada libro:\n'
            + '\n'.join(lines) + '\n\nCómo corregirlos:\n' + '\n'.join('- ' + h for h in dict.fromkeys(hints))
            + '\n\nResponde con un único bloque ```json {"fichas": [{"id": "...", "bloques": [...]}]} que traiga solo esas fichas, '
              'con los bloques corregidos y los módulos que faltan; los demás bloques ya están aceptados.')


def repair_reasons(message):
    """Motivos de un mensaje de corrección para el registro, «motivo×n» de más a menos frecuente. Sin ellos no se
    sabía por qué todas las IA necesitaban 1-3 turnos de corrección por lote (18/12) ni qué regla del prompt reforzar."""
    counts = {}
    for line in message.splitlines():
        m = re.match(r'- [^:\s]+: (.+)$', line)
        if not m:
            continue
        error = m.group(1)
        head, sep, rest = error.partition(': ')
        if sep and (head in MODULES or head == '?'):
            error = rest
        for problem in error.split('; '):
            label = problem.split(':', 1)[0].strip()[:40]
            if label:
                counts[label] = counts.get(label, 0) + 1
    return ', '.join(f'{k}×{v}' for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def improve_message(payloads, fichas):
    """Turno de mejora: los bloques válidos pero escuetos se piden más concretos; None si no hay ninguno."""
    lines, escuetos = [], 0
    for p in payloads.values():
        blocks, _ = validate_text(p, fichas.get(p['id'], {'id': p['id'], 'bloques': []}))
        cortos = [f"- {p['id']} / {x['modulo']}: «{x['texto']}»" for x in blocks if len(x['texto']) < SHORT_BLOCK]
        lines += cortos
        escuetos += bool(cortos)
    if not lines or escuetos < MEJORA_DESDE * len(payloads):
        return None
    return ('Estos bloques pasan el control pero son escuetos. Reescríbelos más concretos y útiles para decidir, con datos de las '
            'evidencias de su libro (puedes citar más claves de evidencias), de 2 a 4 frases y con las mismas reglas:\n' + '\n'.join(lines)
            + '\n\nResponde con un único bloque ```json {"fichas": [...]} que traiga solo esas fichas y esos bloques.')


def converse(payloads, state, port, wait_min, send=chat, siguiente=None):
    """Consulta de un lote en un único chat: respuesta, hasta REPAIR_TURNS correcciones con los motivos del
    validador y un turno final de mejora. Devuelve las fichas fundidas; validate_text decide al guardar.

    `siguiente(fichas)` recibe las del lote terminado, las guarda y da los payloads del siguiente (o None): va en la misma
    conversación, sin cerrar ni abrir nada y sin repetir las reglas. Se devuelven solo las fichas del último lote abierto."""
    by_id = {p['id']: p for p in payloads}
    fichas, phase = {}, {'mejora': 0, 'pedido': None, 'desde': 0}

    def follow_up(answer, n):
        message = del_lote(answer, n - phase['desde'])
        if message or siguiente is None:
            return message
        nuevos = siguiente(list(fichas.values()))
        by_id.clear()
        fichas.clear()
        if not nuevos:
            return None
        by_id.update({p['id']: p for p in nuevos})
        phase.update(mejora=0, pedido=None, desde=n)
        print('  otro lote en la misma conversación', flush=True)
        return prompt_siguiente(nuevos, state)

    def del_lote(answer, n):
        rows = extract_json(answer or '')
        if rows is None and (rows := rescatar_fichas(answer or '')):
            print(f'  JSON mal cerrado: {len(rows)} fichas rescatadas', flush=True)
        if rows is None:
            return None if n > REPAIR_TURNS else (
                'Devuelve otra vez la respuesta completa: un único bloque ```json con {"fichas": [...]} y estos id: ' + ', '.join(by_id))
        absorb(by_id, fichas, rows, improving=bool(phase['mejora']))
        message = repair_message(by_id, fichas) if not phase['mejora'] and n <= REPAIR_TURNS else None
        if message and message == phase['pedido']:
            # 25/12: 59 de 107 cuartos turnos pedían lo mismo que el tercero, que no había cambiado nada. Se sigue con lo aceptado.
            print(f'  turno {n + 1}: la corrección anterior no cambió nada; no se repite', flush=True)
            message = None
        if message:
            phase['pedido'] = message
            print(f'  turno {n + 1}: corrección ({repair_reasons(message)})', flush=True)
            return message
        message = improve_message(by_id, fichas) if phase['mejora'] < IMPROVE_PASSES else None
        if message:
            phase['mejora'] += 1
            print(f'  turno {n + 1}: mejora {phase["mejora"]}/{IMPROVE_PASSES} de bloques escuetos', flush=True)
        return message

    try:
        send(build_prompt(payloads, state), port, wait_min, follow_up)
    except Exception as exc:
        # 18/12: un turno de corrección que fallaba tiraba también las fichas ya aceptadas en los turnos
        # anteriores. Lo absorbido se guarda (validate_text decide); sin nada absorbido, el fallo sigue su curso.
        if not fichas or type(exc).__name__ in LOGIN_ERRORS | {'QuietHoursError'}:
            raise
        print(f'  turno fallido ({type(exc).__name__}): se guardan las {len(fichas)} fichas ya recibidas', flush=True)
    return list(fichas.values())


def idle_seconds(exc):
    """Pausa tras un fallo de la consulta: hasta el fin del horario de descanso de RRSS o un minuto ante otros errores."""
    if type(exc).__name__ == 'QuietHoursError':
        sys.path.insert(0, str(RRSS_TOOLS))
        import quiet_hours
        return max(60, quiet_hours.seconds_until_active())
    if type(exc).__name__ in {'SinCupo', 'ChatGPTUnusualActivity'}:
        return exc.segundos
    if type(exc).__name__ in LOGIN_ERRORS:
        # Meta AI (11/12): David entra en la pestaña que deja abierta y el bucle debe seguir en minutos, no en media hora.
        return getattr(exc, 'segundos', LOGIN_WAIT)
    return 60


# 03/12: la sesión de ChatGPT del Edge caducó y el bucle apartó todos los lotes de la noche (2 fallos cada uno) sin
# que el fallo fuera de ningún libro. Sin sesión, ningún lote puede salir: se espera sin apartar y se sigue solo en
# cuanto David vuelve a iniciar sesión.
LOGIN_WAIT = 30 * 60
SIN_SESION = 'sin-sesion'
LOGIN_ERRORS = {'ChatGPTLoginRequired', 'SinSesion'}  # SinSesion: scripts/meta_web.py


def cabe_en_el_chat(payloads, state, max_chars):
    """Los libros del lote cuyo mensaje cabe en el editor del chat; los que sobran siguen en la cola.

    18/12: el editor de Gemini corta en silencio a 32.000 caracteres y un lote de 20 ocupa más: se perdía el final
    (formato de respuesta y parte de los libros) y Gemini no llegaba a dar el JSON en todo el turno."""
    payloads = list(payloads)
    while max_chars and len(payloads) > 1 and len(build_prompt(payloads, state)) > max_chars:
        payloads.pop()
    return payloads


def avisar_sin_sesion(args):
    """19/12: Copilot 9264 y 9266 pasaron 4 h en la verificación de PingID repitiendo «SinSesion» sin avisar a nadie
    (solo Meta avisaba, desde su driver). Cualquier chat web sin sesión avisa por ntfy, uno cada AVISO_H h por
    puerto. Sin puerto (pruebas, API) no hay Edge al que entrar y no se avisa. Nunca tumba el lote."""
    puerto = getattr(args, 'meta_port', None) or getattr(args, 'port', None)
    if not puerto:
        return False
    try:
        import meta_web
        nombre = str(getattr(args, 'origen_lote', None) or 'Chat web').removesuffix('-web').capitalize()
        return meta_web.avisar_login(puerto, nombre=nombre)
    except Exception as exc:  # noqa: BLE001 - el aviso es un extra
        print(f'Aviso de sesión sin enviar: {type(exc).__name__}', flush=True)
        return False


# <carril>
def consult_batch(payloads, state, args):
    """Respuesta del lote, None si falló la consulta (un fallo de infraestructura no gasta intentos de los libros) o
    SIN_SESION si el chat pide iniciar sesión o se agotó el cupo: entonces el lote tampoco cuenta como atascado."""
    ids = [p['id'] for p in payloads]
    try:
        return consult_with_fallback(payloads, state, args)
    except Exception as exc:  # noqa: BLE001 - un lote fallido no para el bucle
        if type(exc).__name__ == 'ErrorConfiguracion':  # clave o modelo malos: ningún lote saldrá, se para
            raise
        wait = idle_seconds(exc)
        # El mensaje, no solo el tipo: «RuntimeError» no distingue un 413 (lote demasiado grande) de un 401.
        print(f'Lote {ids[0]}…: {type(exc).__name__}: {str(exc)[:300]}; espera {wait // 60:.0f} min', flush=True)
        if type(exc).__name__ in LOGIN_ERRORS:
            avisar_sin_sesion(args)
        if getattr(args, 'salir_sin_cupo', False):  # el carril único cambia de IA en vez de dormir con esta
            args.espera_s = wait
        else:
            esperar(args, wait)
        # Sin sesión o sin cupo, ningún lote podía salir: no es culpa de estos libros y no cuenta para apartarlos
        # (09/12: un chat web sin cupo apartó lote tras lote toda la noche).
        return SIN_SESION if type(exc).__name__ in LOGIN_ERRORS | {'SinCupo', 'ChatGPTUnusualActivity'} else None


def consult_with_fallback(payloads, state, args):
    primary = getattr(args, 'send', None)
    args.origen_lote = getattr(primary, 'origen', 'chatgpt-web')
    seguir = {'siguiente': args.siguiente} if getattr(args, 'siguiente', None) else {}
    try:
        if primary:
            return converse(payloads, state, args.port, args.wait_min, send=primary, **seguir)
        return converse(payloads, state, args.port, args.wait_min, **seguir)
    except Exception as exc:  # noqa: BLE001 - respaldo solo ante fallo, nunca ante rechazo del validador
        fallback = getattr(args, 'respaldo_send', None)
        if fallback is None:
            raise
        if type(exc).__name__ not in LOGIN_ERRORS | {'SinCupo', 'ChatGPTUnusualActivity', 'QuietHoursError'}:
            causa = exc.__cause__ or exc
            codigo = getattr(causa, 'code', None)
            estado_http = f'; HTTP {codigo}' if isinstance(codigo, int) else ''
            print(f'Fallo principal: {type(exc).__name__}; causa {type(causa).__name__}{estado_http}', flush=True)
        print('Proveedor principal falló; respaldo API con las mismas reservas', flush=True)
        args.origen_lote = fallback.origen
        # Conversación nueva: no mezcla respuestas parciales del proveedor fallido.
        return converse(payloads, state, args.port, args.wait_min, send=fallback)


# 10/12 (David: memoria): el Edge del chat web (Meta, ~550 MB) quedaba abierto mientras el bucle esperaba
# libros nuevos o cupo. Con REPOSO_S de espera acumulada sin lotes se cierra (`send.reposo`) y el siguiente lote lo
# reabre. Las esperas cortas sueltas no lo cierran: entre lote y lote sigue abierto.
REPOSO_S = 5 * 60


# 22/12: con la cola vacía el hijo dormía en silencio y el supervisor (textos_web_bucle.SIN_AVANCE_POR_PROVEEDOR,
# 15 min en Copilot) lo daba por colgado: cada 15 min mataba su Edge y Copilot perdía la sesión del chat. La espera
# escribe un latido cada LATIDO_S de espera acumulada, por debajo del menor plazo del supervisor.
LATIDO_S = 10 * 60

_AUTORES = {}


def autor_si_vacio(args, out, datos=None):
    """Sin libros para este carril, escribe una ficha de autor o de editorial con su mismo chat en vez de esperar: los
    libros se agotan y quedan miles de autores y sellos sin texto. Si no queda ninguna de una clase prueba todas las demás
    (27/12: con solo dos intentos esperaban un minuto entre ficha y ficha). None = nada que hacer."""
    if not getattr(args, 'autores_si_vacio', False):  # sin `send` es ChatGPT, el de serie: esperaba parado con 38 fichas libres (27/12)
        return None
    for _ in CICLO:
        done = ficha_intercalada(args, out, datos)
        if done is not None:
            args.ocioso = 0
            return done
    return None


SALIDA_SIN_CUPO = 76   # sin sesión o sin cupo: el carril único pasa a la siguiente IA
SALIDA_SIN_FRUTO = 77  # la IA contesta, pero no se guarda nada (o falla lote tras lote)
SIN_FRUTO_LOTES = 4
_INTERCALADAS = {'n': 0}


_PREPARADAS = {}


# Lo que se escribe entre lotes de libros. Las sagas van un turno sí y otro no (31/12): son unas 900 páginas que se buscan y
# no tenían ni una línea propia, y lo que queda de autores es casi todo gente con un solo libro.
FICHAS = {'autor': 'reading-author-texts', 'editorial': 'reading-publisher-texts', 'pantalla': 'reading-screen-texts',
          'saga': 'reading-saga-texts', 'lugares': 'reading-places'}
CICLO = ('saga', 'autor', 'saga', 'editorial', 'saga', 'pantalla', 'saga', 'lugares')


def tipo_de_turno(turno):
    return CICLO[(turno - 1) % len(CICLO)]


def modulo_intercalado(out, tipo):
    script = FICHAS[tipo]
    if script not in _AUTORES:
        _AUTORES[script] = load_module(script.replace('-', '_') + '_carril', f'scripts/{script}.py')
    return _AUTORES[script], Path(out).resolve().parent.parent / script


def preparar_intercalada(out, datos):
    """Elige y monta la próxima ficha de autor o editorial mientras la IA escribe: calcular sus pendientes tenía a ChatGPT
    parado el 85 % del tiempo (muestreo del 25/12)."""
    turno = _INTERCALADAS['n'] + 1
    if turno in _PREPARADAS:
        return
    try:
        modulo, base = modulo_intercalado(out, tipo_de_turno(turno))
        if isinstance(datos, Relevo):  # sin catálogo: la reserva la siguiente candidata del relevo
            _PREPARADAS[turno] = datos.ficha(tipo_de_turno(turno), modulo, base / 'out')
            return
        _PREPARADAS[turno] = modulo.una_ficha(None, None, None, base / 'out', base / 'state.json', datos=datos, solo_preparar=True)
    except Exception as exc:  # noqa: BLE001 - es un extra: los libros siguen
        print(f'Ficha intercalada sin preparar: {type(exc).__name__}: {str(exc)[:200]}', flush=True)
        _PREPARADAS[turno] = None


def ficha_intercalada(args, out, datos=None):
    """Una ficha de autor, de editorial, de película o de lugares (por turnos) entre lotes de libros, con el mismo chat. True/False según se
    guardó; None si no había ninguna pendiente o falló: los libros siguen. `datos` es el catálogo ya cargado: así no
    se abre una segunda copia (~500 MB) por cada ficha."""
    _INTERCALADAS['n'] += 1
    nombre = tipo_de_turno(_INTERCALADAS['n'])
    script = FICHAS[nombre]
    try:
        if script not in _AUTORES:
            _AUTORES[script] = load_module(script.replace('-', '_') + '_carril', f'scripts/{script}.py')
        base = Path(out).resolve().parent.parent / script
        extra = {}
        if _INTERCALADAS['n'] in _PREPARADAS:
            if (lista := _PREPARADAS.pop(_INTERCALADAS['n'])) is None:
                return None
            extra = {'preparada': lista}
        elif isinstance(datos, Relevo):  # nunca sin preparada: una_ficha cargaría su propio catálogo (~500 MB)
            if (lista := datos.ficha(nombre, _AUTORES[script], base / 'out')) is None:
                return None
            extra = {'preparada': lista}
        if isinstance(datos, Relevo):
            datos = None
        return _AUTORES[script].una_ficha(args.send, getattr(args, 'port', None), getattr(args, 'wait_min', 25),
                                          base / 'out', base / 'state.json', datos=datos, **extra)
    except Exception as exc:  # noqa: BLE001 - una ficha intercalada no tumba el carril de libros
        print(f'Ficha de {nombre} sin hacer: {type(exc).__name__}: {str(exc)[:200]}', flush=True)
        return None


def esperar(args, segundos, dormir=None):
    # time.sleep se busca al llamar (no al definir): los tests que lo sustituyen siguen sin dormir de verdad.
    dormir = dormir or time.sleep
    antes = getattr(args, 'ocioso', 0)
    args.ocioso = antes + segundos
    if antes == 0 or antes // LATIDO_S != args.ocioso // LATIDO_S:
        print(f'En espera: sin libros libres para este carril ({args.ocioso // 60} min)', flush=True)
    reposo = getattr(getattr(args, 'send', None), 'reposo', None)
    if reposo and args.ocioso >= REPOSO_S:
        if reposo():
            print('Edge del chat en reposo (cerrado hasta el siguiente lote)', flush=True)
    dormir(segundos)


def espera_vacia(args):
    """Segundos hasta volver a mirar con la cola de libros a cero. Con fichas de autor y editorial por hacer, la lista nueva
    puede llegar justo entonces: dormir 10 min la dejaba sin usar (26/12, ChatGPT parado casi media hora)."""
    return 60 if getattr(args, 'autores_si_vacio', False) else 600


# </carril>
STUCK_AFTER = 2  # fallos seguidos del mismo lote antes de apartarlo hasta el final de la sesión


def agrupar_por_autor(books):
    """Agrupación estable: conserva la prioridad de aparición de cada autor y de sus libros.

    Coautorías se identifican por el conjunto completo; sin autor se usa saga/colección explícita,
    nunca se deduce del título ni se reúnen todos los libros anónimos en un grupo artificial.
    """
    grupos = {}
    for book in books:
        grupos.setdefault(clave_autor(book), []).append(book)
    return [book for grupo in grupos.values() for book in grupo]


def clave_autor(book):
    """Autor (conjunto completo de coautores) o, sin autor, saga/colección explícita; si no, el propio libro."""
    autores = tuple(sorted({fold(a).strip() for a in book.get('autores', []) if fold(a).strip()}))
    serie = book.get('saga') or book.get('coleccion')
    return ('autor', autores) if autores else (
        ('serie', fold(serie).strip()) if isinstance(serie, str) and serie.strip() else ('id', book['id']))


def clave_reserva(book):
    """La clave de autor tal como se escribe en la reserva (texto estable entre procesos)."""
    return json.dumps(clave_autor(book), ensure_ascii=False)


def reservados_por_otros(out):
    """{id: clave de autor o None} de las reservas vivas en `out`. Este proceso libera las suyas al acabar cada lote,
    así que al elegir el siguiente todas las que quedan son de otro bucle (u otra IA)."""
    carpeta = Path(out) / '.reservas'
    ahora = time.time()
    vivos = {}
    try:
        entradas = list(os.scandir(carpeta))
    except FileNotFoundError:
        return vivos
    for entrada in entradas:
        try:
            if ahora - entrada.stat().st_mtime > RESERVA_TTL:
                continue
        except FileNotFoundError:
            continue  # liberada mientras se recorría la carpeta
        try:
            lineas = Path(entrada.path).read_text(encoding='utf-8').splitlines()
        except (OSError, UnicodeDecodeError):
            lineas = []  # reserva de un bucle antiguo o recién creada: cuenta, sin clave
        vivos[entrada.name] = lineas[1] if len(lineas) > 1 else None
    return vivos


def next_batch(books, parked, size, out=None, agrupar_autor=False, dueno=None):
    """Siguiente lote sin los libros apartados; si no queda otro, se reintentan los apartados.
    02/12: un lote que agotaba el plazo de ChatGPT se repitió de 00:05 a 04:20 y no salió ningún otro libro.
    Con `out`, solo entran los libros que este proceso logra reservar (ver `reservar`).
    18/12: la reserva era libro a libro y en 48 h 63 autores se repartieron entre dos IA a la vez (Meta 9265 en lotes
    de 5 y ChatGPT o los carriles agrupando por autor): textos del mismo autor con voces distintas y el contexto
    compartido del lote desaprovechado. Un autor (o serie) con algún libro reservado por otro bucle es de ese bucle.
    18/12 tarde: el autor ajeno se buscaba solo en la cola propia sin apartados, y Gemini y Meta se repartieron a la vez
    a Richard Coles. La reserva guarda la clave de autor y vale aunque el libro reservado no esté en esta cola.
    18/12 noche: con las reservas ya por autor, 12 de 103 autores con varios libros pasaron igualmente por dos IA en
    1 h, siempre en relevo: el lote acababa (Copilot de 2, ChatGPT de 5) y otra IA tomaba el resto del autor al minuto.
    Ahora el autor queda AFINIDAD_TTL con el bucle que lo empezó (`dueno`): ese bucle lo pone primero en su siguiente
    lote y los demás no lo toman mientras tanto."""
    fresh = [b for b in books if b['id'] not in parked]
    pool = fresh or books
    # Agrupar por autor no adelanta sus libros antiguos a los próximos de otros.
    hoy = datetime.now(ZoneInfo('Europe/Madrid')).date()
    actual = {b['id']: urgencia(b, hoy)[0] for b in pool}
    if agrupar_autor:
        pool = [b for g in sorted(set(actual.values()), reverse=True) for b in agrupar_por_autor([b for b in pool if actual[b['id']] == g])]
    if out is None:
        return pool[:size]
    ocupados = reservados_por_otros(out)
    propias, de_otros = afinidades(out, dueno)
    if propias:
        # estable: conserva el orden de cada grupo
        pool = sorted(pool, key=lambda b: (-actual[b['id']], clave_reserva(b) not in propias))
    ajenos = ({c for c in ocupados.values() if c} | {clave_reserva(b) for b in books if b['id'] in ocupados}
              | de_otros)
    elegidos = []
    for b in pool:
        if len(elegidos) == size:
            break
        clave = clave_reserva(b)
        if clave in ajenos:
            continue
        if reservar(out, b['id'], clave):
            elegidos.append(b)
    return elegidos


# 08/12: varios bucles (chat de ChatGPT, Meta AI, APIs de Groq y Gemini) escriben en la misma carpeta de textos.
# Repartirse la cola por dirección o por `--parte` obligaba a reiniciarlos todos para sumar uno y aun así se pisaban
# al cruzarse. Cada libro en consulta tiene una reserva en `out/.reservas/<id>`, creada de forma atómica (O_EXCL):
# ningún otro bucle lo toma mientras exista. Se borra al terminar el lote, salga bien o mal; si el proceso muere,
# caduca a las RESERVA_TTL.
# 18/12: eran 2 h, pensadas para que no caducara en mitad de una consulta larga; pero `mantener_reservas` la renueva
# cada 60 s mientras dura el lote, así que solo la de un proceso muerto llega a envejecer. Al reiniciar los carriles,
# las reservas de los hijos cerrados dejaban sus libros (y, al agrupar por autor, sus autores enteros) fuera de
# todos los bucles durante 2 h. Diez renovaciones perdidas bastan para dar por muerto al dueño.
RESERVA_TTL = 10 * 60


def reservar(out, book_id, clave=None):
    """Reserva atómica; el fichero lleva el PID y, si se da, la clave de autor (segunda línea)."""
    path = Path(out) / '.reservas' / book_id
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        if time.time() - path.stat().st_mtime > RESERVA_TTL:
            path.unlink(missing_ok=True)
    except FileNotFoundError:
        pass
    except PermissionError:  # Windows: otro carril la está borrando o la tiene abierta; el libro es suyo (26/12: tumbó a Copilot)
        return False
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except (FileExistsError, PermissionError):
        return False
    os.write(fd, (str(os.getpid()) + (f'\n{clave}' if clave else '')).encode('utf-8'))
    os.close(fd)
    return True


def liberar(out, ids):
    for book_id in ids:
        (Path(out) / '.reservas' / book_id).unlink(missing_ok=True)


# Afinidad de autor: `out/.afinidad/<hash de la clave>` con el dueño (proveedor y trabajador, estable entre los
# reinicios horarios de un carril) en la primera línea y la clave en la segunda. Se escribe al acabar cada lote y
# caduca a los AFINIDAD_TTL: si el dueño no vuelve al autor (otra cola, filtro, carril parado), el resto queda libre.
AFINIDAD_TTL = 15 * 60


def _afinidad_path(out, clave):
    return Path(out) / '.afinidad' / hashlib.sha256(clave.encode('utf-8')).hexdigest()[:20]


def marcar_afinidad(out, books, dueno):
    """El autor (o serie) de cada libro del lote queda con `dueno`; los libros sin autor ni serie no cuentan."""
    if not dueno:
        return
    for clave in {clave_reserva(b) for b in books if clave_autor(b)[0] != 'id'}:
        path = _afinidad_path(out, clave)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
            tmp.write_text(f'{dueno}\n{clave}', encoding='utf-8')
            os.replace(tmp, path)
        except OSError:
            pass  # sin afinidad el reparto sigue siendo correcto: solo vuelve el relevo entre IA


def afinidades(out, dueno):
    """(claves propias, claves de otros) con afinidad viva; borra las caducadas."""
    propias, ajenas = set(), set()
    carpeta = Path(out) / '.afinidad'
    ahora = time.time()
    try:
        entradas = list(os.scandir(carpeta))
    except FileNotFoundError:
        return set(), set()
    for entrada in entradas:
        if entrada.name.endswith('.tmp'):
            continue
        try:
            if ahora - entrada.stat().st_mtime > AFINIDAD_TTL:
                Path(entrada.path).unlink(missing_ok=True)
                continue
            quien, clave = Path(entrada.path).read_text(encoding='utf-8').split('\n', 1)
        except (OSError, UnicodeDecodeError, ValueError):
            continue
        (propias if dueno and quien == dueno else ajenas).add(clave)
    return propias, ajenas


@contextmanager
def mantener_reservas(out, ids, intervalo=60):
    """Una consulta larga del enrutador no deja caducar sus libros ante otro bucle Meta."""
    parar = threading.Event()

    def renovar():
        while not parar.wait(intervalo):
            for book_id in ids:
                try:
                    os.utime(Path(out) / '.reservas' / book_id, None)
                except FileNotFoundError:
                    pass

    hilo = threading.Thread(target=renovar, name='reservas-proveedores', daemon=True)
    hilo.start()
    try:
        yield
    finally:
        parar.set()
        hilo.join()


def note_failure(ids, streak, parked):
    """Cuenta fallos seguidos del mismo lote; al llegar a STUCK_AFTER aparta sus libros. Devuelve la nueva racha."""
    key = tuple(ids)
    n = streak.get(key, 0) + 1
    if n >= STUCK_AFTER:
        parked.update(key)
        print(f'Lote {ids[0]}…: {n} fallos seguidos; se aparta y sigue el siguiente', flush=True)
    return {key: n}


# <carril>
def git(*args, cwd=ROOT, capture=False, timeout=None):
    # Con tope, el árbol entero: si no, al vencer quedaba vivo el git.exe real bajo el lanzador (proceso.run).
    kw = {'stdout': subprocess.PIPE, 'text': True, 'encoding': 'utf-8'} if capture else {}
    done = proceso.run(['git', *args], cwd=cwd, check=True, timeout=timeout, **kw)
    return done.stdout if capture else None


# 21/12: un `git fetch` del bucle de ChatGPT se quedó colgado del 19/12 22:28 al 21/12 (sin red a medias y sin tope):
# el proceso siguió vivo dos días sin pedir textos. El fetch del refresco tiene tope; al vencer, git se mata y el bucle
# sigue con el catálogo que ya tenía, como con cualquier otro fallo de refresco.
FETCH_TIMEOUT = 300


RAMAS_ALTAS = 'automation/reading-datos-*'


def altas_en_camino(clave):
    """(commit, id del catálogo) de la carga más reciente que aún no está en main, o None. `clave`: el catálogo de main.

    27/12 (David): las altas pasan horas en su rama mientras la carga las comprueba, y las IA esperaban a que entrasen.
    El catálogo de esa rama es el de main más las altas. Solo vale si main no ha cambiado el suyo desde que salió: si ya
    entró, o entró otra carga, manda main. Los textos se publican con el catálogo de main: el de un alta espera."""
    try:
        refs = git('for-each-ref', '--sort=-committerdate', '--count=1', '--format=%(objectname)', f'refs/remotes/origin/{RAMAS_ALTAS}', capture=True)
        if not (commit := (refs or '').strip()):
            return None
        base = git('merge-base', 'origin/main', commit, capture=True).strip()
        if git('rev-parse', f'{base}:{catalogue_store.SHARDS}', capture=True).strip() != clave:
            return None
        nueva = git('rev-parse', f'{commit}:{catalogue_store.SHARDS}', capture=True).strip()
    except subprocess.SubprocessError:
        return None
    return (commit, nueva) if nueva != clave else None


def catalogo_en_main():
    """(commit, id del catálogo en él) tras un fetch: el de origin/main o el de la carga en camino, sin leerlo."""
    try:
        git('fetch', '-q', 'origin', 'main', f'+refs/heads/{RAMAS_ALTAS}:refs/remotes/origin/{RAMAS_ALTAS}', timeout=FETCH_TIMEOUT)
    except subprocess.SubprocessError as exc:
        # Vale lo último que se trajo. El 27/12 una descarga lenta dejó al preparador con el catálogo del árbol: dos horas de
        # cálculo para «0 libros pendientes» con 5.900 altas esperando.
        print(f'Sin traer main ({type(exc).__name__}): sigo con la última copia', flush=True)
    commit = git('rev-parse', 'origin/main', capture=True).strip()
    try:
        key = git('rev-parse', f'{commit}:{catalogue_store.SHARDS}', capture=True).strip()
    except subprocess.CalledProcessError:
        key = git('rev-parse', f'{commit}:{catalogue_store.LEGACY}', capture=True).strip()
    return altas_en_camino(key) or (commit, key)


def refreshed_catalogue(data, seen):
    """(catálogo, id de su objeto en origin/main): solo se vuelve a leer si main lo cambió.

    03/12: el bucle releía tras cada lote los 49 MB del catálogo; con la RAM llena el proceso paginaba y pasaba
    más de 20 min en json.loads sin pedir textos. La carga cambia el catálogo pocas veces al día. El id es el del
    árbol de trozos (o el del JSON único): se lee con el store desde la misma revisión que dio el id."""
    commit, key = catalogo_en_main()
    if key == seen:
        return data, seen
    fresh = catalogue_store.from_git(ROOT, commit, quitar=CAMPOS_SOBRANTES)
    if fresh is None:
        raise ValueError(f'origin/main ({commit[:12]}) no tiene catálogo')
    return aligerar(fresh), key


def catalogo_inicial(de_main):
    """(catálogo, id) para empezar. Con `de_main`, directamente el de origin/main: leer primero el del árbol y tirarlo al
    primer refresco cargaba dos catálogos a la vez en cada arranque."""
    if de_main:
        try:
            return refreshed_catalogue(None, None)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            print(f'Catálogo de main sin leer, uso el del árbol: {exc}', flush=True)
    return cargar_catalogo(ROOT / 'data/reading-catalogue.json'), None


def git_add(paths, cwd=ROOT):
    """Prepara las rutas con `git_estado.preparar`: por stdin (límite de línea de Windows) y sin fallar por un borrado
    que ya está en el índice (#1318)."""
    git_estado.preparar(cwd, paths)


CATALOGUE_YIELD = timedelta(hours=2)


def catalogue_in_ci(opened, now=None):
    """Rama de una carga de libros abierta hace menos de CATALOGUE_YIELD, o None.

    Los textos regeneran fichas y pagefind igual que la carga: fusionar durante sus ~35 min de CI la dejaba en
    conflicto (PR #1145, 100 libros, por #1144). Los textos esperan en su estado local; una carga roja olvidada
    deja de frenarlos al cabo de CATALOGUE_YIELD.
    """
    now = now or datetime.now(timezone.utc)
    for pr in opened:
        name = pr['headRefName']
        if name.startswith('automation/reading-catalogue-') and not name.startswith('automation/reading-catalogue-textos-') and \
                now - datetime.fromisoformat(pr['createdAt'].replace('Z', '+00:00')) < CATALOGUE_YIELD:
            return name
    return None


def auditar_inferencias(registros):
    """Recuento de bloques que caen en INFERENCIAS. `registros`: iterable de (id, bloques). Devuelve por módulo
    (bloques, caen), por tipo, fichas con algún bloque que cae, fichas en las que caen todos, y un ejemplo por tipo."""
    modulos, tipos, ejemplos = {}, {}, {}
    fichas = afectadas = vacias = 0
    for ident, bloques in registros:
        bloques = [x for x in bloques or [] if isinstance(x, dict) and isinstance(x.get('texto'), str)]
        if not bloques:
            continue
        fichas += 1
        caen = 0
        for x in bloques:
            fila = modulos.setdefault(x.get('modulo', '?'), [0, 0])
            fila[0] += 1
            if hit := inferencia(x['texto']):
                fila[1] += 1
                caen += 1
                tipos[hit[0]] = tipos.get(hit[0], 0) + 1
                ejemplos.setdefault(hit[0], (ident, x.get('modulo'), x['texto']))
        afectadas += bool(caen)
        vacias += caen == len(bloques)
    return {'fichas': fichas, 'fichas_afectadas': afectadas, 'fichas_sin_bloques': vacias,
            'modulos': modulos, 'tipos': tipos, 'ejemplos': ejemplos}


def aviso_intercambiables(tree, ids):
    """Puerta de textos intercambiables entre fichas (plan D4, tarea 4) en modo AVISO: imprime los bloques nuevos
    que, anonimizados, casi repiten otra ficha del mismo módulo. Nunca bloquea ni tumba la publicación hasta calibrar
    el umbral con la muestra clasificada a mano (.ci/textos-intercambiables-2026-12-23.md)."""
    if not ids:
        return []
    try:
        return load_module('textos_casi_duplicados', 'scripts/textos_casi_duplicados.py').aviso_publicacion(tree, ids)
    except Exception as exc:  # noqa: BLE001 - el aviso es un extra: un fallo suyo no frena la publicación
        print(f'Aviso: sin medir textos intercambiables ({type(exc).__name__}: {exc})', flush=True)
        return []


def publishable_blocks(p, record):
    """Bloques que se publican: el umbral es el del validador, min(MIN_BLOCKS, módulos permitidos).
    Un libro que hoy solo admite «para_quien» (perdió sus afines al crecer el catálogo) conserva su texto."""
    blocks = valid_blocks(p, record.get('bloques'))
    return blocks if len(blocks) >= min(MIN_BLOCKS, len(p['modulos_permitidos'])) else []


class _MainPublisher:
    """Publicador y lista blanca del árbol de main; la excepción de «main avanzó» sigue siendo la del publicador del bucle."""

    def __init__(self, own, main_publisher):
        self._own, self._main = own, main_publisher
        self.publication = own.publication

    def __getattr__(self, name):
        return getattr(self._main, name)

    def run(self, branch):
        try:
            return self._main.run(branch)
        except self._main.publication.StaleMerge as exc:
            raise self._own.publication.StaleMerge(str(exc)) from exc
        except self._main.publication.PrAbierta as exc:
            raise self._own.publication.PrAbierta(str(exc)) from exc


def _publisher_of(tree, own):
    """Los builders corren en el árbol de origin/main, así que su lista blanca (allowed_path) y su publicación han de
    ser las de ese mismo árbol: con las del checkout del bucle (que se queda atrás) cada fichero nuevo que main
    aprende a generar (sitemap-*.xml, 05/12) se rechazaba como «fuera de los artefactos permitidos»."""
    if not (tree / 'scripts/publish-reading-refresh.py').exists():
        return own
    return _MainPublisher(own, load_module('publish_reading_refresh_main', 'scripts/publish-reading-refresh.py', tree))


def _publish_once(out, publisher):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    """Copia los textos a un árbol limpio de origin/main y publica con el flujo protegido del barrido."""
    texts = sorted(out.glob('*.json'))
    authors_out = AUTHOR_OUT if out == OUT else out.parent / 'author-texts-none'
    publishers_out = PUBLISHER_OUT if out == OUT else out.parent / 'publisher-texts-none'
    screen_out = SCREEN_OUT if out == OUT else out.parent / 'screen-texts-none'
    saga_out = SAGA_OUT if out == OUT else out.parent / 'saga-texts-none'
    places_out = PLACES_OUT if out == OUT else out.parent / 'places-none'
    verdicts_state = VEREDICTOS if out == OUT else out.parent / 'veredictos-none.json'
    pending_verdicts = any(isinstance(e, dict) and e.get('aceptado') for e in (read_json(verdicts_state, {}) or {}).values())
    nada_nuevo = not texts and not any(any(d.glob('*.json')) for d in (authors_out, publishers_out, screen_out, saga_out, places_out))         and not pending_verdicts
    interrumpida = recuperar_interrumpida(publisher)
    if nada_nuevo and interrumpida:
        # Sin textos nuevos la PR anterior no se sustituye: se retoma por el camino de siempre (regenerar y publicar).
        numero, branch = interrumpida
        regenerar_en_actions(publisher.publication.gh, numero)
        publisher.run(branch)
        return True
    if nada_nuevo:
        print('Sin textos ni veredictos que publicar')
        return False
    batch = catalogue_in_ci(gh_listas.lista(
        publisher.publication.gh, 'pr', 'list', '--state', 'open', '--base', 'main', '--json', 'headRefName,createdAt'))
    if batch:
        print(f'Carga del catálogo en CI ({batch}): los textos esperan a la siguiente publicación', flush=True)
        return DEFERRED
    tree = publisher.clean_main_tree(ROOT, ROOT / '.local/reading-texts/main')
    publisher = _publisher_of(tree, publisher)
    data = catalogue_store.load(tree / 'data/reading-catalogue.json')
    catalogue.index_categories(data)
    books = {b['id']: b for b in published(data)}
    target = tree / 'data/reading-texts'
    target.mkdir(exist_ok=True)
    copiados = []
    # Solo los nuevos o cambiados: revalidar los 49.000 tardaba horas.
    revisar = textos_ya_publicados.por_revisar(out, target, out.parent / 'ya-publicados.json')
    print(f'Textos por revisar: {len(revisar)} de {len(texts)}', flush=True)
    for path in revisar:
        record = read_json(path)
        if path.stem in books:
            # Se publica solo lo que pasa el validador vigente, aunque se guardara con uno más permisivo.
            blocks = publishable_blocks(payload(data, books[path.stem]), record)
            if blocks:
                write_json(target / path.name, {**record, 'bloques': blocks})
                copiados.append(path.stem)
    aviso_intercambiables(tree, copiados)
    # La segunda opinión de ChatGPT viaja con los textos: el clasificador la aplica en cada carga y corrige el género y
    # el público (antes se quedaba en .local y no corregía nada). Solo de libros publicados; lo ya publicado se conserva.
    published_opinions = tree / 'data/reading-classification-gpt.json'
    # Los carriles (Copilot, Gemini, Meta) pasan --out como texto y guardan su opinión en out/clasificacion.opiniones,
    # no en CLASIFICACION: hasta el 22/12 nadie la publicaba (unas 10 000 opiniones en local). Se juntan las dos.
    merged = read_json(published_opinions, {})
    for origen in (out / 'clasificacion.opiniones', CLASIFICACION):  # campo a campo: una opinión antigua no borra tono y temas
        merged.update({i: {**merged.get(i, {}), **o} for i, o in read_json(origen, {}).items() if i in books})
    if merged != read_json(published_opinions, {}):
        write_json(published_opinions, dict(sorted(merged.items())))
    # Fichas de autor (scripts/reading-author-texts.py): se revalidan con los datos de main antes de copiarlas.
    if any(authors_out.glob('*.json')):
        load_module('reading_author_texts', 'scripts/reading-author-texts.py').copy_valid(tree, authors_out)
    # Fichas de sello (scripts/reading-publisher-texts.py): mismo criterio, revalidadas con los datos de main.
    if any(publishers_out.glob('*.json')):
        load_module('reading_publisher_texts', 'scripts/reading-publisher-texts.py').copy_valid(tree, publishers_out)
    # Películas y series de los libros (scripts/reading-screen-texts.py).
    if any(screen_out.glob('*.json')):
        load_module('reading_screen_texts', 'scripts/reading-screen-texts.py').copy_valid(tree, screen_out)
    if any(saga_out.glob('*.json')):
        load_module('reading_saga_texts', 'scripts/reading-saga-texts.py').copy_valid(tree, saga_out)
    if any(places_out.glob('*.json')):
        load_module('reading_places', 'scripts/reading-places.py').copy_valid(tree, places_out)
    # Restos de ChatGPT (marcas entity, citas, campos internos) de todo lo copiado: así no vuelven en cada tanda.
    limpieza, _ = load_module('limpiar_textos_marcado', 'scripts/limpiar_textos_marcado.py').limpiar_arbol(
        tree, aplicar=True, rutas=git_estado.rutas(tree, 'data'))
    if limpieza:
        print(f'Limpieza de marcas antes de publicar: {limpieza}', flush=True)
    # Webs y fuentes nuevas de autores Y sellos: se comprueban tras copiar ambas y antes de construir (sin comprobar
    # no se enlazan; antes las de sello se copiaban después de la comprobación y salían siempre como texto).
    if any(any(d.glob('*.json')) for d in (authors_out, publishers_out, screen_out)):
        run_check = subprocess.run([sys.executable, 'scripts/reading_author_links.py', 'check'], cwd=tree, check=False)
        if run_check.returncode:
            print('Aviso: sin comprobar enlaces de autor y sello; las fuentes nuevas salen como texto', flush=True)
    def run(*cmd):
        # 02/12 y 05/12: check-reading-data salió con 1 sin escribir nada en publish.log y no hubo forma de saber
        # por qué. Su salida se captura y se vuelca aquí con el código (en hexadecimal: 0xC000013A es una consola
        # cerrada; 1 sin salida, un taskkill) y la duración, para que el siguiente fallo se diagnostique solo.
        start = time.monotonic()
        done = subprocess.run([sys.executable, *cmd], cwd=tree, capture_output=True, text=True, encoding='utf-8',
                              errors='replace', env={**os.environ, 'PYTHONIOENCODING': 'utf-8'},
                              creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        print((done.stdout or '') + (done.stderr or ''), flush=True)
        if done.returncode:
            print(f'{cmd[0]}: salida {done.returncode} ({done.returncode & 0xFFFFFFFF:#x}) tras '
                  f'{time.monotonic() - start:.0f} s', flush=True)
            raise subprocess.CalledProcessError(done.returncode, [sys.executable, *cmd], done.stdout, done.stderr)
        return done
    # Con lugares nuevos, el atlas recuenta sus ciudades en la misma PR (27/12: 82 libros leídos dieron cuatro ciudades más y
    # nadie las sumaba). Pregunta a Wikidata por lo que no conoce: si no responde, los lugares salen igual y se cuenta otro día.
    ciudades = ['data/atlas/ciudades-libros.json', 'data/atlas/ciudades-wikidata.json', 'data/atlas/ciudades.json']
    if 'data/atlas/libros-lugares.json' in git_estado.rutas(tree):
        try:
            for fase in ('libros', 'construir'):
                run('scripts/atlas_ciudades.py', fase)
        except subprocess.CalledProcessError:
            print('Aviso: el atlas no ha podido recontar sus ciudades; se queda como estaba', flush=True)
            git('checkout', '--', *ciudades, cwd=tree)
    # Veredictos de clasificación aceptados (bucle de clasificación, mismo .local): se fusionan y el catálogo se
    # rederiva con el código de main, o los contratos de veredictos tumbarían la PR. Corre en el árbol de main.
    verdicts_file = tree / 'data/reading-classification-verdicts.json'
    verdicts_before = read_json(verdicts_file, {}) or {}
    if pending_verdicts and (tree / 'scripts/reading-classification-verdicts.py').exists():
        run('scripts/reading-classification-verdicts.py', 'publicar', '--estado', str(verdicts_state))
    verdicts_after = read_json(verdicts_file, {}) or {}
    verdicts_count = sum(1 for i, v in verdicts_after.items() if verdicts_before.get(i) != v)
    # Solo datos: las páginas (catálogo, editoriales, orden, índices) las regenera regenerar-pr.yml en Actions tras abrir
    # la PR (~10 min frente a 30-60 en este PC, que además se colgaba en build-site-shell). Los veredictos ya rederivan el
    # catálogo al publicarse; los builders solo escriben HTML e índices.
    # Los contratos que no leen páginas corren ya aquí (28/12): el texto de un libro que alguno rechaza no sale y los demás sí.
    # Los que comparan con las páginas, aún sin regenerar, no pueden parar la publicación (#1848): van en la CI de la PR.
    retirar_textos_rechazados(tree)
    paths = git_estado.rutas(tree)
    if not paths:
        print('Los textos ya están en main')
        return False
    outside = [p for p in paths if not publisher.allowed_path(p)]
    if outside:
        raise ValueError('Cambios fuera de los artefactos permitidos: ' + str(outside))
    now = datetime.now(ZoneInfo('Europe/Madrid'))
    branch = 'automation/reading-catalogue-textos-' + now.strftime('%Y-%m-%d-%H%M%S')
    count = len([p for p in paths if p.startswith('data/reading-texts/')])
    authors_count = len([p for p in paths if p.startswith('data/reading-author-texts/')])
    publishers_count = len([p for p in paths if p.startswith('data/reading-publisher-texts/')])
    screen_count = len([p for p in paths if p.startswith('data/reading-screen-texts/')])
    saga_count = len([p for p in paths if p.startswith('data/reading-saga-texts/')])
    title = f'Orientación propia en {count} fichas de lectura' + (f', {authors_count} de autor' if authors_count else '') \
        + (f', {publishers_count} de editorial' if publishers_count else '') + (f', {screen_count} de películas y series' if screen_count else '') \
        + (f', {saga_count} de saga' if saga_count else '')
    if verdicts_count:
        title = (title + f' y {verdicts_count} veredictos de clasificación') if count or authors_count or publishers_count or screen_count or saga_count else \
            f'Veredictos de clasificación de {verdicts_count} libros'
    git('switch', '-q', '-c', branch, cwd=tree)
    git_add(paths, cwd=tree)
    git('commit', '-q', '-m', title, cwd=tree)
    push_rama.empujar(branch, cwd=tree)  # aguanta que main cambie un workflow tras el checkout
    body = tree.parent / 'pr-body.md'
    body.write_text(f'Añade texto propio validado a {count} fichas: por qué leerlo, para quién, tono, libros afines del catálogo y preguntas frecuentes.\n\n'
                    'Cada texto pasa el validador de scripts/reading-texts.py (sin copia de la sinopsis, sin cifras, nombres ni premios sin respaldo). '
                    'Se ejecutan las reglas de main antes de fusionar y después se despliega.\n'
                    + (f'\nFija género y público de {verdicts_count} libros (data/reading-classification-verdicts.json) con '
                       'scripts/reading-classification-verdicts.py: dos lecturas a ciegas de ChatGPT y desempate con fuente. '
                       'El catálogo se rederiva con esos veredictos.\n' if verdicts_count else ''), encoding='utf-8')
    for old in gh_listas.lista(publisher.publication.gh, 'pr', 'list', '--state', 'open', '--json', 'number,headRefName'):
        if old['headRefName'].startswith('automation/reading-catalogue-textos-'):
            publisher.publication.gh('pr', 'close', str(old['number']), '--comment', 'Sustituida por una publicación de textos más reciente.')
    url = publisher.publication.gh('pr', 'create', '--base', 'main', '--head', branch,
                                   '--title', title, '--body-file', str(body))
    git('switch', '-q', '--detach', cwd=tree)
    regenerar_en_actions(publisher.publication.gh, numero_pr(url), rederivar=bool(verdicts_count))
    publisher.run(branch)
    return True


def retirar_textos_rechazados(tree):
    """Ids cuyo texto nuevo rechaza un contrato de datos: su fichero vuelve a como está en main (o se quita si es nuevo)."""
    import contratos_en_casa
    cambiados = {Path(p).stem: p for p in git_estado.rutas(tree) if p.startswith('data/reading-texts/')}
    if not cambiados:
        return []
    mal = {i: motivo for i, motivo in contratos_en_casa.libros_que_fallan(tree).items() if i in cambiados}
    for i, motivo in mal.items():
        ruta = cambiados[i]
        previo = subprocess.run(['git', 'show', f'HEAD:{ruta}'], cwd=tree, capture_output=True)  # skipcq: BAN-B607
        if previo.returncode:
            (Path(tree) / ruta).unlink(missing_ok=True)
        else:
            (Path(tree) / ruta).write_bytes(previo.stdout)
        print(f'::warning::Texto retirado por un contrato de datos: {i}: {motivo}', flush=True)
    return sorted(mal)


def recuperar_interrumpida(publisher):
    """Hueco 2 del 17/12: una publicación local cortada a mitad (PC apagado, proceso matado) dejaba la PR de textos
    con estados `pending` que nadie cerraba. Los de más de plazo_ci() se cierran con `error` «publicación
    interrumpida» (nunca success) y se devuelve (número, rama) de esa PR para retomarla; None si no hay ninguna."""
    gh = publisher.publication.gh
    repo = gh('repo', 'view', '--json', 'nameWithOwner', '--jq', '.nameWithOwner').strip()
    for pr in gh_listas.lista(gh, 'pr', 'list', '--state', 'open', '--base', 'main',
                              '--json', 'number,headRefName,headRefOid'):
        if not pr['headRefName'].startswith('automation/reading-catalogue-textos-'):
            continue
        cerrados = publisher.publication.cerrar_pendientes_viejos(repo, pr['headRefOid'], publisher.plazo_ci())
        if cerrados:
            print(f'PR de textos #{pr["number"]}: publicación anterior interrumpida ({", ".join(cerrados)}); se retoma',
                  flush=True)
            return pr['number'], pr['headRefName']
    return None


# Regeneración en Actions (05/12): misma cadena materializar.construir + comprobar, sin ocupar el PC.
REGENERAR = 'regenerar-pr.yml'
REGENERAR_ESPERA = 100 * 60  # el job tiene timeout de 90 min; la cola de Actions puede sumar algo más
REGENERAR_PAUSA = 30


def numero_pr(url):
    m = re.search(r'/pull/(\d+)', str(url or ''))
    if not m:
        raise RuntimeError(f'gh pr create no devolvió la URL de la PR: {url!r}')
    return int(m.group(1))


def _regeneraciones(gh, pr):
    """Ejecuciones de regenerar-pr.yml para esta PR, por su run-name («Regenerar PR #N»), más recientes primero."""
    titulo = f'Regenerar PR #{pr}'
    runs = gh_listas.ultimas(gh, 'run', 'list', '-w', REGENERAR, '-e', 'workflow_dispatch',
                             '--json', 'databaseId,displayTitle,status,conclusion', n=40)
    return [r for r in runs if r.get('displayTitle') == titulo]


def regenerar_en_actions(gh, pr, rederivar=False, espera=REGENERAR_ESPERA, pausa=REGENERAR_PAUSA,
                         reloj=time.monotonic, dormir=time.sleep):
    """Despacha regenerar-pr.yml para la PR y espera a SU ejecución (no a la cabeza: sin cambios no empuja nada).

    Una ejecución fallida se despacha una vez más (19/12: un checkout caído por red dejó la publicación del día
    sin auto-merge 24 h, #2516); el segundo fallo o el plazo vencido lanzan RuntimeError: la publicación sale con
    error y los textos se conservan para la siguiente (after_publish). Con veredictos, el catálogo se rederiva
    sobre main si el rebase choca en él."""
    previas = {r['databaseId'] for r in _regeneraciones(gh, pr)}
    fin = reloj() + espera
    for intento in (1, 2):
        gh('workflow', 'run', REGENERAR, '-f', f'pr={pr}', '-f',
           'rederivar_catalogo=' + ('true' if rederivar else 'false'))
        print(f'Regenerando la PR #{pr} en Actions ({REGENERAR}, intento {intento})', flush=True)
        run = None
        while reloj() < fin:
            dormir(pausa)
            nuevas = [r for r in _regeneraciones(gh, pr) if r['databaseId'] not in previas]
            if nuevas and nuevas[0].get('status') == 'completed':
                run = nuevas[0]
                break
        if run is None:
            raise RuntimeError(f'La regeneración de la PR #{pr} no terminó en {espera // 60} min')
        if run.get('conclusion') == 'success':
            print(f'Regeneración {run["databaseId"]} terminada', flush=True)
            return run['databaseId']
        error = f'La regeneración {run["databaseId"]} de la PR #{pr} terminó en {run.get("conclusion")}'
        print(error, flush=True)
        previas.add(run['databaseId'])
    raise RuntimeError(error)


def publish(out=OUT):
    """Revalida los textos guardados sobre main si otra publicación lo adelanta; nunca vuelve a pedirlos a la IA."""
    publisher = load_module('publish_reading_refresh', 'scripts/publish-reading-refresh.py')
    for attempt in range(1, 4):
        try:
            return _publish_once(out, publisher)
        except publisher.publication.PrAbierta as exc:
            # La PR sigue abierta y los textos guardados: aplazada, no fallida.
            print(f'Publicación aplazada: {exc}', flush=True)
            return DEFERRED
        except publisher.publication.StaleMerge:
            if attempt == 3:
                raise
            print(f'main avanzó durante la publicación de textos: reconstruyo desde main (intento {attempt + 1}/3)', flush=True)


# 27/11: la publicación diaria de las 21 h coincidía con cargas del catálogo en CI y se aplazaba al día siguiente
# (26/11), o fallaba y daba los textos por publicados (20/11); la PR #1562 quedó roja desde el 24/11 sin relevo.
# Aplazada (código 75, EX_TEMPFAIL) se reintenta a los 30 min; fallida conserva los textos para la siguiente hora.
DEFERRED = 'aplazada'
PUBLISH_DEFERRED = 75
PUBLISH_RETRY = 1800


def parte_arg(texto):
    k, _, n = texto.partition('/')
    if not (k.isdigit() and n.isdigit() and 0 <= int(k) < int(n)):
        raise argparse.ArgumentTypeError('--parte es K/N con 0 <= K < N, p. ej. 0/2')
    return int(k), int(n)


def de_mi_parte(cola, parte):
    """Reparto estable por id (sha256, no hash(), que cambia entre procesos): cada libro cae siempre en la misma parte."""
    if not parte:
        return cola
    k, n = parte
    return [b for b in cola if int(hashlib.sha256(str(b['id']).encode('utf-8')).hexdigest(), 16) % n == k]


def publish_now(args, now, last, ready, retry_at, clock):
    """Lanzar la publicación: hay textos sin publicar y llega su hora, o vence el reintento de una aplazada."""
    if not ready:
        return False
    if retry_at:
        return clock >= retry_at
    return publish_due(args, now, last) and bool(args.publish_at or ready >= args.publish_every)


def unpublished_verdicts():
    """Veredictos aceptados que main aún no tiene: se publican a su hora aunque no haya textos nuevos."""
    accepted = {i: e['aceptado'] for i, e in (read_json(VEREDICTOS, {}) or {}).items()
                if isinstance(e, dict) and e.get('aceptado')}
    if not accepted:
        return 0
    try:
        en_main = json.loads(git('show', 'origin/main:data/reading-classification-verdicts.json', capture=True))
    except (subprocess.CalledProcessError, ValueError):
        en_main = {}
    return sum((en_main.get(i) or {}).get('h') != a.get('h') for i, a in accepted.items())


def after_publish(code, owed, clock):
    """(textos que vuelven a quedar pendientes, momento del reintento o 0) según cómo acabó la publicación."""
    if code == PUBLISH_DEFERRED:
        return owed, clock + PUBLISH_RETRY
    return (owed if code else 0), 0


def hora_fija_vigente(horas, now):
    """La última hora de --publish-at ya alcanzada (hoy o, si aún no llegó ninguna, ayer), como 'AAAA-MM-DD HH'."""
    for dias in (0, 1):
        pasadas = [h for h in horas if dias or h <= now.hour]
        if pasadas:
            return f'{now - timedelta(days=dias):%Y-%m-%d} {max(pasadas):02d}'
    return ''


def publish_due(args, now, last):
    """Toca publicar: a una de las horas de --publish-at (Madrid), una vez por hora fija, o al llegar a --publish-every.

    24/12: el 22/12 el bucle se colgó antes de las 21 h y el 23/12 arrancó a las 22:35; con «now.hour == 21» se perdieron
    dos publicaciones con los textos guardados. Ahora una hora fija ya pasada que no se publicó se recupera al momento.
    """
    if args.publish_at:
        return hora_fija_vigente(args.publish_at, now) > last
    return bool(args.publish_every)


def publicacion_path(state_path):
    """Junto al estado del bucle: la última hora publicada y los textos guardados que aún no salieron."""
    path = Path(state_path)
    return path.with_name(path.stem + '.publicacion.json')


def leer_publicacion(path):
    """(última hora publicada, textos sin publicar) que dejó el proceso anterior; vacío si no hay o está roto."""
    try:
        prev = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return '', 0
    if not isinstance(prev, dict):
        return '', 0
    try:
        return str(prev.get('last') or ''), max(0, int(prev.get('sin_publicar') or 0))
    except (TypeError, ValueError):
        return str(prev.get('last') or ''), 0


def guardar_publicacion(path, last, sin_publicar):
    try:
        atomic_json(Path(path), {'last': last, 'sin_publicar': sin_publicar})
    except OSError as exc:  # no tumba el bucle: como mucho se repite o retrasa una publicación
        print(f'Estado de publicación sin guardar: {exc}', flush=True)


def start_publish():
    """Publicación en segundo plano: el bucle sigue generando mientras corren las pruebas locales y el CI de la PR."""
    (ROOT / '.local/reading-texts').mkdir(parents=True, exist_ok=True)  # el bucle de autores puede ir primero
    # El hijo hereda su propio descriptor del log; el del padre se cierra al salir del with (antes quedaba uno
    # abierto por cada publicación del bucle: PTC-W0010 de DeepSource).
    with open(ROOT / '.local/reading-texts/publish.log', 'a', encoding='utf-8') as log:
        log.write(f'--- {datetime.now(ZoneInfo("Europe/Madrid")):%Y-%m-%d %H:%M} publicación\n')
        log.flush()
        return subprocess.Popen([sys.executable, '-u', str(Path(__file__).resolve()), 'publish'], cwd=ROOT, stdout=log,
                                stderr=log, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


REFRESCAR_CADA_S = 10 * 60  # mirar si main trae otro catálogo: un `git fetch` por lote tardaba más que el propio lote


# 26/12, medido a las 04:55: cada carril ocupaba 700-940 MB privados durante horas, con el equipo en 0,3 GB libres, y
# casi todo ese tiempo solo esperaba a la IA. El catálogo lo carga ahora un proceso hijo (`preparar`): calcula la cola,
# deja en disco su cabeza (con todos los libros de esos autores) y sus payloads, y sale, así que Windows recupera la
# memoria. El carril solo lee eso. Un cerrojo en la carpeta out hace que un preparador sirva a todos los carriles y que
# nunca haya dos catálogos cargados a la vez.
RELEVO_DIR = '.cache/relevo'
RELEVO_LOCK = 'preparando.lock'
RELEVO_HORIZONTE = 1500  # libros de cabeza de cola con payload, más los demás de sus autores (--agrupar-autor los junta)
RELEVO_MINIMO = 300      # con menos libros con payload en la cola se pide otro relevo, antes de quedarse sin ellos
# Fichas de autor y de editorial candidatas, sin reservar: el carril reserva la suya al usarla. 27/12: con los libros
# acabados, 120 de cada se gastan antes de que llegue el relevo siguiente (30 min).
RELEVO_FICHAS = 300
RELEVO_MAX_S = 60 * 60   # el árbol de Amazon y lo demás que no entra en la clave de la cola se releen cada hora
RELEVO_LOCK_STALE_S = 5 * 60  # el preparador renueva el cerrojo cada RELEVO_LATIDO_S: uno parado más que esto murió
RELEVO_LATIDO_S = 30
# Quien espera la lista de otro carril lo dice: en silencio, el vigilante cerró por colgadas a Copilot, ChatGPT y Meta (27/12).
RELEVO_AVISO_S = 5 * 60
RELEVO_REINTENTO_S = 2 * 60   # tras un preparador fallido, antes de lanzar otro (el carril sigue con el relevo que tenga)
RELEVO_GUARDAR = 3            # relevos por código que se conservan: un carril puede estar leyendo el anterior
# 26/12 08:23-08:35: tras un cambio de código, Copilot y Gemini pararon 12 min esperando su relevo con uno de hacía 7 min
# al lado. Se usa el del código anterior mientras se prepara el propio; un texto que ya no valga vuelve a la cola por su hash.
# 27/12: con una hora no bastaba; el relevo nuevo tardó 61 min, el viejo caducó y las cuatro IA pararon a la vez.
RELEVO_PRESTADO_S = 6 * 3600
RELEVO_AJENO_S = 12 * 3600    # los de otro código (carriles ya relanzados) se borran pasado esto
SALIDA_CODIGO_NUEVO = 3       # el código en disco ya no es el del carril: acaba su turno y vuelve con el nuevo


RELEVO_FORMATO = b'1'  # súbelo si cambian los campos del manifiesto: su código no entra en la huella


def codigo_relevo():
    """Huella del código que convierte el catálogo en payloads: un relevo solo vale para carriles con ese mismo código."""
    sha = hashlib.sha256(RELEVO_FORMATO)
    for codigo in CODIGO_AL_ARRANCAR:
        sha.update(codigo)
    return sha.hexdigest()[:16]


def _relevo_gen(path):
    try:
        return int(Path(path).stem.rsplit('-', 1)[1])
    except (IndexError, ValueError):
        return -1


def relevo_ocupado(carpeta):
    """¿Hay un preparador vivo: cerrojo renovado hace menos de RELEVO_LOCK_STALE_S, o su proceso sigue en marcha? Con el
    equipo sin memoria el latido se retrasó más que eso y dos preparadores hicieron a la vez el mismo cálculo (27/12)."""
    lock = Path(carpeta) / RELEVO_LOCK
    try:
        return time.time() - lock.stat().st_mtime < RELEVO_LOCK_STALE_S or _es_preparador(lock.read_text())  # NOSONAR: la carpeta es --out, la pone nuestro lanzador
    except OSError:
        return False


def _es_preparador(pid):
    try:
        import psutil
        return 'preparar' in psutil.Process(int(pid)).cmdline()
    except Exception:  # noqa: BLE001 - sin psutil, sin proceso o sin permiso: decide el latido
        return False


def _soltar_cerrojo_relevo(lock):
    """Solo el propio: el primero en acabar borraba el del segundo y daba paso a un tercero (27/12)."""
    try:
        if lock.read_text() == str(os.getpid()):  # NOSONAR: la carpeta es --out, la pone nuestro lanzador
            lock.unlink()
    except OSError:
        pass


def _tomar_cerrojo_relevo(carpeta):
    """El cerrojo de preparador, o None si otro lo tiene vivo. El de uno muerto (sin latido) se reutiliza."""
    lock = Path(carpeta) / RELEVO_LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            if relevo_ocupado(carpeta):
                return None
            try:
                lock.unlink()
            except OSError:
                return None
            continue
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return lock
    return None


@contextmanager
def _latido(lock):
    parar = threading.Event()

    def renovar():
        while not parar.wait(RELEVO_LATIDO_S):
            try:
                os.utime(lock, None)
            except OSError:
                pass
    hilo = threading.Thread(target=renovar, name='latido-relevo', daemon=True)
    hilo.start()
    try:
        yield
    finally:
        parar.set()
        hilo.join()


def _sello(path):
    try:
        st = os.stat(path)
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size]


def _pico_mb():
    """Pico de memoria privada de este proceso en MB (en Windows, peak_pagefile), para el registro del preparador."""
    try:
        import psutil
        info = psutil.Process().memory_info()
        return round((getattr(info, 'peak_pagefile', 0) or info.rss) / 2 ** 20)
    except Exception:  # noqa: BLE001 - solo es un dato del registro
        return '?'


def preparar_relevo(out=OUT, codigo=None, de_main=True, horizonte=RELEVO_HORIZONTE, fichas=RELEVO_FICHAS):
    """Lo que hace el hijo: carga el catálogo, deja el relevo en disco y sale. 0 si lo dejó o si otro preparador ya está
    en ello (su relevo vale para todos); SALIDA_CODIGO_NUEVO si el código en disco no es el del carril que lo pide."""
    out = Path(out)
    propio = codigo_relevo()
    if codigo and codigo != propio:
        print(f'Relevo sin preparar: el código en disco ({propio}) no es el del carril ({codigo})', flush=True)
        return SALIDA_CODIGO_NUEVO
    carpeta = out / RELEVO_DIR
    lock = _tomar_cerrojo_relevo(carpeta)
    if lock is None:
        print('Relevo: ya hay otro preparador en marcha; su relevo vale para todos los carriles', flush=True)
        return 0
    inicio = time.time()
    try:
        with _latido(lock):
            total, con_payload, n_fichas, fases = _escribir_relevo(out, carpeta, propio, de_main, horizonte, fichas)
    finally:
        _soltar_cerrojo_relevo(lock)
    print(f'Relevo listo: {total} libros pendientes, {con_payload} con payload y {n_fichas} fichas en '
          f'{time.time() - inicio:.0f} s ({", ".join(f"{k} {v:.0f} s" for k, v in fases.items())}; pico {_pico_mb()} MB)', flush=True)
    return 0


def _escribir_relevo(out, carpeta, codigo, de_main, horizonte, fichas):
    """Payloads en un JSONL (se leen por desplazamiento, sin cargarlo entero) y, al final y de forma atómica, el
    manifiesto: un preparador que muere a medias no deja ningún relevo a medias a la vista de los carriles."""
    fases, t = {}, time.time()
    data, seen = catalogo_inicial(de_main)
    catalogue.index_categories(data)
    fases['catálogo'], t = time.time() - t, time.time()
    dia = str(datetime.now(ZoneInfo('Europe/Madrid')).date())
    estado = {}  # sin el estado de ningún carril: cada uno aplica el suyo (intentos y motivos) al leer el relevo
    cola = pending(data, out=out, state=estado)
    fases['cola'], t = time.time() - t, time.time()
    claves = {clave_autor(b) for b in cola[:horizonte]}
    gen = time.time_ns()
    base = carpeta / f'{codigo}-{gen}'
    tmp = carpeta / f'{base.name}.jsonl.tmp'
    entradas, offsets, listas, momentos = [], {}, {tipo: [] for tipo in FICHAS}, {}
    with open(tmp, 'wb') as f:
        def escribir(clave, p):
            linea = json.dumps(p, ensure_ascii=False).encode('utf-8')
            offsets[clave] = [f.tell(), len(linea)]
            f.write(linea + b'\n')
        for b in cola:
            if clave_autor(b) not in claves:
                continue
            p, ruta = payload(data, b), out / (b['id'] + '.json')
            # Los carriles siguen escribiendo los minutos que dura esto. El sello se lee antes de juzgar y lo ya completo no
            # entra: con el sello de después, 122 fichas hechas el 26/12 quedaron en cabeza como «pendientes sin cambios».
            sello = _sello(ruta)
            hecha = saved_summary(ruta, lambda p=p: p, source_hash(p)) if sello else None
            if vigente(hecha, source_hash(p)) and hecha['encargo'] >= ENCARGO:
                continue
            escribir(b['id'], p)
            entradas.append({'id': b['id'], 'autores': b.get('autores', []), 'saga': b.get('saga'),
                             'coleccion': b.get('coleccion'), 'fecha_publicacion': b.get('fecha_publicacion'),
                             'sinopsis_real': catalogue.has_real_synopsis(b), 'h': source_hash(p),
                             'solo_encargo': bool(b.get('solo_encargo')),
                             'stale': estado.get(b['id'], {}).get('errores', []), 'stamp': sello})
        fases['payloads'], t = time.time() - t, time.time()
        anterior = Relevo(out, codigo)
        if not anterior.mirar() or anterior.seen != seen:
            anterior = None
        for tipo in FICHAS:
            if not fichas:
                break
            cuantas = fichas * CICLO.count(tipo)
            try:
                modulo, base_fichas = modulo_intercalado(out, tipo)
                # Calcularlas son ~5 min de los ~6 del relevo (26/12): con el mismo catálogo valen las que sigan libres.
                momentos[tipo], elegidas = _fichas_que_siguen(anterior, tipo, modulo, base_fichas / 'out')
                if elegidas is None:
                    momentos[tipo] = time.time()  # lo escrito después por otra IA no se repite (escrita_desde)
                    elegidas = modulo.candidatas(cuantas, base_fichas / 'out', base_fichas / 'state.json', datos=data)
                for p in elegidas:
                    listas[tipo].append(f'{tipo}:{len(listas[tipo])}')
                    escribir(listas[tipo][-1], p)
            except Exception as exc:  # noqa: BLE001 - las fichas son un extra: los libros siguen
                print(f'Relevo sin fichas de {tipo}: {type(exc).__name__}: {str(exc)[:200]}', flush=True)
    fases['fichas'] = time.time() - t
    os.replace(tmp, base.with_suffix('.jsonl'))
    atomic_json(base.with_suffix('.json'), {
        'codigo': codigo, 'gen': gen, 'creado': gen / 1e9, 'dia': dia, 'seen': seen, 'total': len(cola),
        'cola': entradas, 'offsets': offsets, 'fichas': listas, 'fichas_at': momentos})
    _podar_relevos(carpeta)
    return len(cola), len(entradas), sum(map(len, listas.values())), fases


def _fichas_que_siguen(anterior, tipo, modulo, carpeta):
    """(momento, payloads) de las candidatas del relevo anterior que siguen libres si son al menos la mitad de ellas; si no,
    (None, None) y se calculan de nuevo."""
    if anterior is None:
        return None, None
    momento = (anterior.actual.get('fichas_at') or {}).get(tipo, 0.0)
    antes = anterior.actual.get('fichas', {}).get(tipo, [])
    libres = [p for clave in antes
              if (p := anterior.payload(clave)) is not None and modulo.libre(p, carpeta, momento)]
    return (momento, libres) if libres and len(libres) * 2 >= len(antes) else (None, None)


def _podar_relevos(carpeta, ahora=None):
    """Conserva los RELEVO_GUARDAR más nuevos de cada código; los de otro código se van con RELEVO_AJENO_S y los restos de
    un preparador muerto, con RELEVO_LOCK_STALE_S."""
    ahora = time.time() if ahora is None else ahora
    def edad(f):
        try:
            return ahora - f.stat().st_mtime
        except OSError:
            return 0
    def borrar(*fs):
        for f in fs:
            try:
                f.unlink()
            except OSError:
                pass  # un carril puede tenerlo abierto: se borra en la próxima poda
    grupos = {}
    for m in sorted(carpeta.glob('*-*.json'), key=_relevo_gen, reverse=True):
        grupos.setdefault(m.stem.rsplit('-', 1)[0], []).append(m)
    mas_nuevo = max(grupos, key=lambda c: _relevo_gen(grupos[c][0]), default=None)
    vivos = set()
    for codigo, lista in grupos.items():
        for i, m in enumerate(lista):
            if i >= RELEVO_GUARDAR and edad(m) > RELEVO_LOCK_STALE_S or codigo != mas_nuevo and edad(m) > RELEVO_AJENO_S:
                borrar(m, m.with_suffix('.jsonl'))
            else:
                vivos.add(m.stem)
    for f in [*carpeta.glob('*.jsonl.tmp'), *carpeta.glob('*.jsonl')]:
        if f.name.split('.')[0] not in vivos and edad(f) > RELEVO_LOCK_STALE_S:
            borrar(f)


class Relevo:
    """El relevo más nuevo de este código, tal como lo lee el carril: la cabeza de la cola (sin catálogo), los payloads
    por id (leídos del JSONL al usarlos) y las fichas candidatas."""

    def __init__(self, out, codigo):
        self.out, self.codigo = Path(out), codigo
        self.carpeta = self.out / RELEVO_DIR
        self.actual = self.ruta = None
        self.usadas = set()

    def mirar(self):
        """Pasa al relevo más nuevo; True si cambió. Sin ninguno de este código, presta el último de otro, si es reciente,
        y pasa a otro prestado más nuevo: el 27/12 las cuatro IA siguieron una hora con uno agotado y 2.300 libros en el nuevo."""
        try:
            nuevos = sorted(self.carpeta.glob(f'{self.codigo}-*.json'), key=_relevo_gen, reverse=True)
            if not nuevos and (self.actual is None or self.prestado()):
                desde = (time.time() - RELEVO_PRESTADO_S) * 1e9
                nuevos = sorted((m for m in self.carpeta.glob('*-*.json') if _relevo_gen(m) > desde), key=_relevo_gen, reverse=True)
        except OSError:
            return False
        for m in nuevos:
            if self.actual is not None and _relevo_gen(m) <= self.actual['gen']:
                return False
            try:
                actual = read_json(m)
            except (OSError, ValueError):
                continue  # borrado o a medias: el anterior
            if isinstance(actual, dict) and m.with_suffix('.jsonl').exists():
                self.actual, self.ruta, self.usadas = actual, m.with_suffix('.jsonl'), set()
                if self.prestado():
                    print('Relevo del código anterior mientras se prepara el nuevo', flush=True)
                return True
        return False

    def __getattr__(self, campo):
        if campo in ('seen', 'creado', 'dia', 'total', 'cola', 'offsets', 'gen'):
            return None if self.actual is None else self.actual.get(campo)
        raise AttributeError(campo)

    def prestado(self):
        return self.actual is not None and self.actual.get('codigo') != self.codigo

    def tiene(self, clave):
        return self.actual is not None and clave in self.actual['offsets']

    def payload(self, clave):
        """El payload guardado, o None si este relevo no lo tiene o su fichero ya no está (otro relevo lo sustituyó)."""
        if not self.tiene(clave):
            return None
        inicio, largo = self.actual['offsets'][clave]
        try:
            with open(self.ruta, 'rb') as f:
                f.seek(inicio)
                return json.loads(f.read(largo))
        except (OSError, ValueError):
            return None

    def con_payload(self, cola):
        return [b for b in cola if self.tiene(b['id'])]

    def ficha(self, tipo, modulo, carpeta):
        """Reserva y devuelve la siguiente ficha candidata de `tipo` que siga libre, o None si no queda ninguna."""
        if self.actual is None:
            return None
        momento = (self.actual.get('fichas_at') or {}).get(tipo, 0.0)
        for clave in self.actual.get('fichas', {}).get(tipo, []):
            if clave in self.usadas:
                continue
            self.usadas.add(clave)
            p = self.payload(clave)
            if p is not None and modulo.tomar_candidata(p, carpeta, momento):
                return p
        return None

    def sin_fichas(self, tipo):
        return self.actual is not None and all(c in self.usadas for c in self.actual.get('fichas', {}).get(tipo, []))


def lanzar_preparador(out, codigo, de_main):
    """El preparador como proceso aparte (su salida va al registro del carril); al acabar, su memoria vuelve al sistema."""
    cmd = [sys.executable, '-u', str(Path(__file__).resolve()), 'preparar', '--out', str(out), '--codigo', codigo]
    if de_main:
        cmd.append('--refresh-data')
    # Los descriptores, explícitos: heredados sin más, en Windows el hijo de un carril que escribe a fichero (como lo lanza
    # textos_carril_unico) perdía su salida (medido el 26/12: ni «Relevo listo» llegaba al registro).
    try:
        sys.stdout.flush()
        salida = {'stdout': sys.stdout.fileno(), 'stderr': sys.stderr.fileno()}
    except (AttributeError, OSError, ValueError):
        salida = {}
    return subprocess.Popen(cmd, cwd=ROOT, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), **salida)


class Lotes:
    """El lote abierto de un carril: lo toma de la cola con sus reservas, lo guarda y lo suelta. `siguiente` encadena
    LOTES_POR_CHAT en la misma conversación (25/12: cada lote abría pestaña, repetía 12.000 caracteres de reglas y cerraba).

    Con `adelantar`, un hilo guarda el lote anterior y deja reservado y montado el siguiente mientras la IA escribe: al llegar
    la respuesta solo hay que enviar. 25/12, muestreo en vivo: ChatGPT esperaba respuesta el 3 % del tiempo, Gemini el 23 %,
    Meta el 45 % y Copilot el 68 %; el resto era este trabajo, con la IA parada. Un solo hilo, y nadie toca la cola, el
    catálogo ni el estado sin esperarlo antes (`esperar_hilo`)."""

    def __init__(self, args, out, state, state_path, origen, dueno, deadline):
        self.args, self.out, self.state, self.state_path = args, out, state, state_path
        self.origen, self.dueno, self.deadline = origen, dueno, deadline
        self.data = self.seen = self._renovar = None
        self.books, self.payloads, self.parked, self.cola = [], [], set(), []
        self.cola_de, self.cola_hora = None, 0.0
        self.adelantar = False
        self._hilo = self._fallo = self._proximo = None
        self._mirado = time.time()
        self.done = self.lotes = self.guardados = self.sin_publicar = self.en_chat = 0
        # Con relevo (26/12) el carril no carga el catálogo: `data` se queda en None y la cola sale de `relevo`.
        self.relevo = self._preparador = None
        self._reintento_en = 0.0
        self.fin_turno = False

    @property
    def fuente_fichas(self):
        """De dónde salen las fichas intercaladas de autor y editorial: el relevo o el catálogo cargado."""
        return self.relevo if self.relevo is not None else self.data

    def en_fondo(self, tarea):
        def correr():
            try:
                tarea()
            except Exception as exc:  # noqa: BLE001 - sale en el siguiente `esperar_hilo`
                self._fallo = exc
        self._hilo = threading.Thread(target=correr, name='lote-siguiente', daemon=True)
        self._hilo.start()

    def esperar_hilo(self):
        if self._hilo is not None:
            self._hilo.join()
            self._hilo = None
        if self._fallo is not None:
            fallo, self._fallo = self._fallo, None
            raise fallo

    def preparar(self):
        """En el hilo, con la IA escribiendo: catálogo al día, el lote siguiente reservado y montado, y la ficha intercalada."""
        if self._proximo is None:
            if time.time() - self._mirado > REFRESCAR_CADA_S:
                self.refrescar()
            worn_section(renovar=True)
            self._proximo = self.tomar()
        if getattr(self.args, 'intercalar', 0):
            preparar_intercalada(self.out, self.fuente_fichas)

    def abrir(self):
        """Payloads del siguiente lote, ya reservado, o None si no hay libros libres."""
        self.esperar_hilo()
        lote, self._proximo = self._proximo or self.tomar(), None
        if lote is None:
            return None
        self.books, self.payloads, self._renovar = lote
        if self.adelantar:
            self.en_fondo(self.preparar)
        return self.payloads

    def tomar(self):
        """(libros, payloads, renovación de reservas) del siguiente lote, o None si no hay libros libres."""
        if self.relevo is not None:
            return self.tomar_del_relevo()
        args = self.args
        for _ in range(3):  # otro bucle pudo guardar justo esos libros entre el cálculo de la cola y la reserva
            if self.cola_de is not self.data or not self.cola or time.time() - self.cola_hora > COLA_VALE_S:
                cola = pending(self.data, out=self.out, state=self.state)
                if getattr(args, 'desde_final', False):  # un segundo bucle (API) recorre la cola al revés sin pisar al primero
                    cola.reverse()
                self.cola, self.cola_de, self.cola_hora = de_mi_parte(cola, getattr(args, 'parte', None)), self.data, time.time()
            cola = self.cola
            books = next_batch(cola, self.parked, args.batch, out=self.out,
                               agrupar_autor=getattr(args, 'agrupar_autor', False), dueno=self.dueno)
            if not books:
                return None
            renovar = mantener_reservas(self.out, [b['id'] for b in books])
            renovar.__enter__()
            vivos = {b['id'] for b in pending(self.data, out=self.out, state=self.state, only={b['id'] for b in books})}
            if quedan := [b for b in books if b['id'] in vivos]:
                return books, cabe_en_el_chat([payload(self.data, b) for b in quedan], self.state,
                                              getattr(getattr(args, 'send', None), 'max_chars', None)), renovar
            self.cola = []  # los hizo otro carril desde que se calculó: se vuelve a mirar
            self.liberar_lote(books, renovar)
        return None

    def liberar_lote(self, books, renovar):
        renovar.__exit__(None, None, None)
        marcar_afinidad(self.out, books, self.dueno)  # antes de liberar: el autor no queda libre ni un instante
        liberar(self.out, [b['id'] for b in books])

    def soltar(self):
        if self.books:
            self.liberar_lote(self.books, self._renovar)
        self.books, self.payloads = [], []

    def cerrar(self):
        """Al acabar el turno: devuelve a la cola lo que se había adelantado."""
        self.esperar_hilo()
        if self._proximo is not None:
            (books, _payloads, renovar), self._proximo = self._proximo, None
            self.liberar_lote(books, renovar)

    def guardar(self, rows):
        self.esperar_hilo()
        lote, self.books, self.payloads = (self.books, self.payloads, self._renovar), [], []
        self.guardar_lote(rows, *lote)

    def guardar_lote(self, rows, books, payloads, renovar):
        try:
            saved, rejected = save_results(payloads, rows, self.state, out=self.out,
                                           origen=getattr(self.args, 'origen_lote', self.origen))
            n = len(payloads)
            hechos = {p['id'] for p in payloads}  # guardado o devuelto, no se repite hasta la próxima cola
            self.cola = [b for b in self.cola if b['id'] not in hechos]
        finally:
            self.liberar_lote(books, renovar)
        write_json(self.state_path, self.state)
        self.done += n
        self.sin_publicar += saved
        self.lotes, self.guardados = self.lotes + 1, self.guardados + saved
        print(f'Lote de {n}: {saved} guardados, {rejected} rechazados', flush=True)

    def tomar_del_relevo(self):
        """Lo mismo que `tomar`, sin catálogo: la cola, los hashes y los payloads salen del relevo; las reservas, el
        estado de este carril y lo guardado desde entonces, del disco, como en pending()."""
        args, r = self.args, self.relevo
        self.vigilar_relevo()
        r.mirar()
        if r.actual is None:  # al arrancar, o si murió el preparador antes de dejar ninguno
            self.pedir_relevo(esperar=True)
            if r.actual is None:
                return None
        while True:
            if self.cola_de != r.seen or not self.cola or time.time() - self.cola_hora > COLA_VALE_S:
                self.cola, self.cola_de, self.cola_hora = self.cola_del_relevo(), r.seen, time.time()
            disponibles = r.con_payload(self.cola)
            if self.necesita_relevo(len(disponibles)):
                self.pedir_relevo()
            books = next_batch(disponibles, self.parked, args.batch, out=self.out,
                               agrupar_autor=getattr(args, 'agrupar_autor', False), dueno=self.dueno)
            if not books:
                return None
            renovar = mantener_reservas(self.out, [b['id'] for b in books])
            renovar.__enter__()
            payloads = {b['id']: r.payload(b['id']) for b in books}
            if quedan := [b for b in books if self.sigue_pendiente(b, payloads[b['id']])]:
                return books, cabe_en_el_chat([payloads[b['id']] for b in quedan], self.state,
                                              getattr(getattr(args, 'send', None), 'max_chars', None)), renovar
            # Ya estaban hechos: fuera de la cola y a por los siguientes. Vaciarla y volver a mirar daba los mismos, y a la
            # tercera el carril se quedaba sin libros con 1.700 libres detrás (26/12, las cuatro IA 35 min).
            hechos = {b['id'] for b in books}
            self.cola = [b for b in self.cola if b['id'] not in hechos]
            self.liberar_lote(books, renovar)
            if not self.cola:
                return None

    def cola_del_relevo(self):
        """pending() sin catálogo: orden, hash y motivos del relevo; fuera lo que este carril ya agotó (MAX_ATTEMPTS) y lo
        que otro guardó completo desde que se preparó (un fichero cambiado se vuelve a juzgar con su payload)."""
        cola = []
        for e in self.relevo.cola:
            entry = self.state.get(e['id'], {})
            if entry.get('hash') == e['h'] and entry.get('intentos', 0) >= MAX_ATTEMPTS:
                continue
            stale = e['stale']
            if _sello(self.out / (e['id'] + '.json')) != e['stamp']:
                stale = self.pendiente_en_disco(e)
                if stale is None:
                    continue
            self.apuntar_stale(e, stale)
            cola.append(e)
        return cola

    def sigue_pendiente(self, e, p):
        """La comprobación de pending(only=…) tras reservar: otro carril pudo guardarlo desde que se calculó la cola."""
        if p is None:
            return False
        entry = self.state.get(e['id'], {})
        if entry.get('hash') == e['h'] and entry.get('intentos', 0) >= MAX_ATTEMPTS:
            return False
        stale = self.pendiente_en_disco(e, p)
        if stale is None:
            return False
        self.apuntar_stale(e, stale)
        return True

    def pendiente_en_disco(self, e, p=None):
        """None si el texto guardado ya está completo y vigente; si no, los bloques que el validador ya no acepta."""
        path = self.out / (e['id'] + '.json')
        if _sello(path) is None:
            return []
        p = p if p is not None else self.relevo.payload(e['id'])
        if p is None:
            return None  # sin payload no se puede juzgar ni enviar
        summary = saved_summary(path, lambda: p, e['h'])
        if vigente(summary, e['h']) and summary['encargo'] >= ENCARGO:
            return None
        return summary['stale'] if summary else []

    def apuntar_stale(self, e, stale):
        if stale:  # el motivo llega al prompt como «corregir», igual que en _pending_rows
            entry = self.state.get(e['id'], {})
            base = entry if entry.get('hash') == e['h'] else {'hash': e['h'], 'intentos': 0}
            self.state[e['id']] = {**base, 'errores': list(dict.fromkeys([*base.get('errores', []), *stale]))}

    def necesita_relevo(self, con_payload):
        """Otro relevo antes de que falte: quedan pocos libros con payload y la cola sigue, es de otro código o de otro día (la
        urgencia cuenta los días), tiene más de RELEVO_MAX_S o se acabaron sus fichas de autor o de editorial."""
        r = self.relevo
        fichas = getattr(self.args, 'intercalar', 0) or getattr(self.args, 'autores_si_vacio', False)
        # Una lista que salió corta ya llevaba todas las que hay: gastarla no pide otro relevo (una hora de trabajo) mientras
        # quede de otro tipo.
        listas = {t: v for t, v in r.actual.get('fichas', {}).items() if v}
        gastadas = [t for t in listas if r.sin_fichas(t)]
        agotadas = fichas and (any(len(listas[t]) >= RELEVO_FICHAS * CICLO.count(t) for t in gastadas)
                               or bool(gastadas) and len(gastadas) == len(listas))
        return bool((con_payload < RELEVO_MINIMO and len(r.cola) < (r.total or 0)) or agotadas or r.prestado()
                    or time.time() - (r.creado or 0) > RELEVO_MAX_S or r.dia != str(datetime.now(ZoneInfo('Europe/Madrid')).date()))

    def esperando_relevo(self):
        """Sin libros con payload mientras llega (o se reintenta) un relevo: se espera poco en vez de los 10 min de cola vacía."""
        r = self.relevo
        return r is not None and (r.actual is None or self._preparador is not None or relevo_ocupado(r.carpeta)
                                  or len(r.cola) < (r.total or 0))

    def pedir_relevo(self, esperar=False):
        """Lanza el preparador si no hay ya uno en marcha (de este carril o de otro); con `esperar`, hasta que acabe."""
        self.vigilar_relevo()
        if self._preparador is None and time.time() >= self._reintento_en and not relevo_ocupado(self.relevo.carpeta):
            print('Relevo pedido: otro proceso carga el catálogo y prepara los próximos lotes', flush=True)
            self._preparador = lanzar_preparador(self.out, self.relevo.codigo, self.args.refresh_data)
        aviso = time.time() + RELEVO_AVISO_S
        while esperar and (self._preparador is not None or relevo_ocupado(self.relevo.carpeta)):
            if self._preparador is not None and self._preparador.poll() is not None:
                break
            time.sleep(5)
            if time.time() >= aviso:
                print('Esperando la lista de otro proceso (en marcha)', flush=True)
                aviso = time.time() + RELEVO_AVISO_S
            self.vigilar_relevo()
        if esperar:
            self.relevo.mirar()

    def vigilar_relevo(self):
        if self._preparador is None or (rc := self._preparador.poll()) is None:
            return
        self._preparador = None
        if rc == SALIDA_CODIGO_NUEVO:
            print('Código nuevo en disco: el carril acaba su turno y vuelve con él', flush=True)
            self.fin_turno = True
        elif rc:
            print(f'Preparador del relevo fallido ({rc}): sigo con el relevo que tengo y reintento en '
                  f'{RELEVO_REINTENTO_S // 60} min', flush=True)
            self._reintento_en = time.time() + RELEVO_REINTENTO_S

    def refrescar(self):
        self._mirado = time.time()
        if self.relevo is not None:  # sin leer el catálogo: basta saber si main trae otro
            try:
                _commit, clave = catalogo_en_main()
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
                print(f'Catálogo de main sin mirar: {exc}', flush=True)
                return
            if clave != self.relevo.seen:
                print('Catálogo nuevo en main: pido otro relevo', flush=True)
                self.pedir_relevo()
            return
        if self.args.refresh_data:
            try:
                self.data, self.seen = refreshed_catalogue(self.data, self.seen)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError) as exc:  # p. ej. la publicación tiene la referencia bloqueada
                print(f'Catálogo sin refrescar: {exc}', flush=True)

    def siguiente(self, rows):
        """Lo llama la conversación al acabar un lote: lo guarda y da otro, o None para cerrarla."""
        self.en_chat += 1
        ultimo = (self.en_chat >= LOTES_POR_CHAT or time.time() > self.deadline or self.fin_turno
                  or self.done + len(self.payloads) >= self.args.max_books)
        if ultimo or not self.adelantar:
            self.guardar(rows)
            return None if ultimo else self.abrir()
        self.esperar_hilo()
        anterior, proximo = (self.books, self.payloads, self._renovar), self._proximo
        self._proximo = None
        if proximo is None:  # no había más libros al adelantarse: tras guardar puede haberlos
            self.guardar(rows)
            return self.abrir()
        self.books, self.payloads, self._renovar = proximo

        def cerrar_y_preparar():
            self.guardar_lote(rows, *anterior)
            self.preparar()
        self.en_fondo(cerrar_y_preparar)
        return self.payloads


def loop(args):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    provider = getattr(args, 'proveedor', 'chatgpt')
    state_path = getattr(args, 'estado', None) or (
        worker_state(STATE, provider, getattr(args, 'worker_id', None) or os.getpid())
        if provider in ('meta', 'enrutador', 'gemini-web', 'copilot-web') or getattr(args, 'worker_id', None) is not None else STATE)
    state = read_json(state_path, None)
    if state is None:
        state = read_json(STATE, {})
    deadline = time.time() + args.hours * 3600
    since_publish = owed = 0
    publishing, last, retry_at = None, '', 0
    # 24/12: la hora publicada y los textos guardados sin publicar sobreviven al proceso (cuelgue, relanzo o arranque
    # tardío); antes empezaban en vacío y lo guardado antes de morir no contaba para la siguiente hora fija.
    pub_path = publicacion_path(state_path) if getattr(args, 'publish_at', None) else None
    if pub_path:
        last, since_publish = leer_publicacion(pub_path)
    pub_saved = (last, since_publish)
    streak = {}
    salir = getattr(args, 'salir_sin_cupo', False)
    cada = getattr(args, 'intercalar', 0) or 0
    fallidos = intercalado = 0
    out = getattr(args, 'out', None) or OUT
    WORN['dir'], WORN['at'] = out, 0.0
    args.send = None
    args.respaldo_send = None
    if provider == 'enrutador' or getattr(args, 'respaldo_proveedores', False):
        import texto_proveedores
        router = texto_proveedores.make_send(db=Path(out) / '.proveedores/cola.sqlite3')
        if provider == 'enrutador':
            args.send = router
        else:
            args.respaldo_send = router
    if provider == 'meta':
        sys.path.insert(0, str(ROOT / 'scripts'))
        import meta_web
        args.send = meta_web.make_send(args.meta_port)
    elif provider == 'gemini-web':
        from gemini_web import make_send
        args.send = make_send(args.port)
    elif provider == 'copilot-web':
        from copilot_web import make_send
        args.send = make_send(args.port)
    elif provider not in ('chatgpt', 'enrutador'):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import llm_api
        args.send = llm_api.make_send(args.proveedor, args.modelo)
    origen = args.send.origen if args.send else 'chatgpt-web'
    WORN['origen'] = None if provider == 'enrutador' else origen
    dueno = f"{getattr(args, 'origen_lote', origen)}:{getattr(args, 'worker_id', None) or os.getpid()}"
    lote = Lotes(args, out, state, state_path, origen, dueno, deadline)
    lote.adelantar = WORN['en_fondo'] = provider in ('chatgpt', 'meta', 'gemini-web', 'copilot-web') and getattr(args, 'refresh_data', False)
    if (lote.adelantar and not getattr(args, 'catalogo_en_memoria', False) and not getattr(args, 'desde_final', False)
            and not getattr(args, 'parte', None)):
        lote.relevo = Relevo(out, codigo_relevo())  # los carriles de chat web: el catálogo, solo en el preparador
    else:
        # El catálogo es solo de `lote`: con otra referencia aquí, el del arranque seguía en memoria toda la vida del proceso.
        lote.data, lote.seen = catalogo_inicial(getattr(args, 'refresh_data', False))
    args.siguiente = None if getattr(args, 'respaldo_proveedores', False) else lote.siguiente
    while time.time() < deadline and lote.done < args.max_books and not lote.fin_turno:
        now = datetime.now(ZoneInfo('Europe/Madrid'))
        if publishing is not None and publishing.poll() is not None:
            print(f'Publicación terminada ({publishing.returncode})', flush=True)
            back, retry_at = after_publish(publishing.returncode, owed, time.time())
            since_publish += back
            if retry_at:
                print(f'Publicación aplazada: reintento en {PUBLISH_RETRY // 60} min', flush=True)
            publishing = None
        # Los veredictos los deja otra tarea: a la hora de publicar cuentan como pendientes igual que los textos.
        ready = since_publish
        if publishing is None and not ready and (retry_at or (args.publish_at and publish_due(args, now, last))):
            ready = unpublished_verdicts()
        if publishing is None and publish_now(args, now, last, ready, retry_at, time.time()):
            owed = ready
            publishing, last, since_publish, retry_at = start_publish(), now.strftime('%Y-%m-%d %H'), 0, 0
            print('Publicación lanzada en segundo plano', flush=True)
        if pub_path and (last, since_publish + (owed if publishing is not None else 0)) != pub_saved:
            pub_saved = (last, since_publish + (owed if publishing is not None else 0))
            guardar_publicacion(pub_path, *pub_saved)
        lote.en_chat, antes = 0, lote.lotes
        if payloads := lote.abrir():
            try:
                rows = consult_batch(payloads, state, args)
                lote.esperar_hilo()
                ids = [b['id'] for b in lote.books]
                if ids and rows is not SIN_SESION and rows is not None:
                    lote.guardar(rows)
            finally:
                lote.soltar()
            since_publish += lote.sin_publicar
            lote.sin_publicar = 0
            if rows is SIN_SESION:
                if salir:
                    print(f'Sin cupo o sin sesión: cambio de IA (vuelve en {getattr(args, "espera_s", 0) // 60:.0f} min)', flush=True)
                    return SALIDA_SIN_CUPO
                continue
            if rows is None:
                if lote.lotes > antes:  # la conversación ya había dado lotes buenos: no es una IA que falla seguido
                    fallidos = 0
                streak = note_failure(ids, streak, lote.parked)
                fallidos += 1
                if salir and fallidos >= SIN_FRUTO_LOTES - 1:
                    print(f'{fallidos} lotes seguidos fallidos: cambio de IA', flush=True)
                    return SALIDA_SIN_FRUTO
                continue
            streak, args.ocioso = {}, 0
            fallidos = 0
            if salir and lote.lotes >= SIN_FRUTO_LOTES and not lote.guardados:
                print(f'{lote.lotes} lotes sin guardar nada: cambio de IA', flush=True)
                return SALIDA_SIN_FRUTO
            if cada and lote.lotes - intercalado >= cada:
                intercalado = lote.lotes
                ficha_intercalada(args, out, lote.fuente_fichas)
        elif lote.cola:  # todo lo pendiente lo tienen reservado otros bucles: mientras acaban o caduca la reserva, autores
            if autor_si_vacio(args, out, lote.fuente_fichas) is None:
                esperar(args, 60)
        elif lote.esperando_relevo():  # sin libros con payload hasta que llegue el relevo: poco rato, no la espera larga
            if autor_si_vacio(args, out, lote.fuente_fichas) is None:
                esperar(args, 60)
        elif not args.refresh_data:
            # revisión de #1612: sigue vivo el reintento de una aplazada, o hay textos (de una fallida) para la próxima hora fija
            if publishing is not None or retry_at or (args.publish_at and since_publish):
                esperar(args, 60)
                continue
            print('Sin pendientes', flush=True)
            break
        elif autor_si_vacio(args, out, lote.fuente_fichas) is None:  # sin pendientes se esperan los libros nuevos que traiga la ingesta
            esperar(args, espera_vacia(args))
        if not lote.adelantar:
            lote.refrescar()
    lote.cerrar()
    if pub_path and (last, since_publish + (owed if publishing is not None else 0)) != pub_saved:
        guardar_publicacion(pub_path, last, since_publish + (owed if publishing is not None else 0))
    if publishing is not None:
        code = publishing.wait()
        if pub_path and not code:  # salió bien al cerrar: lo que debía ya está en la PR
            guardar_publicacion(pub_path, last, since_publish)
    elif since_publish and not args.publish_at and args.publish_every:
        publish()


def main(argv=None):  # skipcq: PY-R1000 - heredada, refactor con hash idéntico en la orden P2-1
    sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='cmd', required=True)
    sub.add_parser('pending')
    pr = sub.add_parser('prompt')
    pr.add_argument('--ids', nargs='*')
    pr.add_argument('--batch', type=int, help='tamaño de lote (5; con --agrupar-autor: 20)')
    pr.add_argument('--agrupar-autor', action='store_true', help='agrupar pendientes por autor o saga/colección')
    va = sub.add_parser('validate')
    va.add_argument('files', nargs='+', type=Path)
    ru = sub.add_parser('run')
    ru.add_argument('--port', type=int, help='puerto CDP; obligatorio para gemini-web (otros chats: 9240)')
    ru.add_argument('--batch', type=int, help='tamaño de lote (5; con --agrupar-autor: 20)')
    ru.add_argument('--agrupar-autor', action='store_true', help='agrupar pendientes por autor o saga/colección')
    ru.add_argument('--max-books', type=int, default=10 ** 6)
    ru.add_argument('--hours', type=float, default=24)
    ru.add_argument('--wait-min', type=int, default=20)
    ru.add_argument('--publish-every', type=int, default=0, help='0 = solo guardar en .local')
    ru.add_argument('--publish-at', type=int, nargs='*', default=[],
                    help='horas de Madrid a las que publicar en segundo plano (p. ej. 21); sustituye a --publish-every')
    ru.add_argument('--refresh-data', action='store_true', help='releer el catálogo de origin/main tras cada lote')
    ru.add_argument('--autores-si-vacio', action='store_true',
                    help='sin libros pendientes, escribir fichas de autor con el mismo proveedor en vez de esperar')
    ru.add_argument('--salir-sin-cupo', action='store_true',
                    help=f'terminar ({SALIDA_SIN_CUPO}/{SALIDA_SIN_FRUTO}) en vez de esperar cuando la IA se queda sin cupo, '
                         'sin sesión o no saca nada: textos_carril_unico.py pasa a la siguiente')
    ru.add_argument('--intercalar', type=int, default=0,
                    help='una ficha de autor o editorial, por turnos, cada N lotes de libros (0 = nunca)')
    ru.add_argument('--proveedor', choices=['chatgpt', 'gemini', 'gemini-web', 'copilot-web', 'groq', 'meta', 'enrutador'], default='chatgpt',
                    help='chatgpt = chat web por Edge (--port); gemini/groq = API (scripts/llm_api.py); '
                    'meta = chat web por Edge (--meta-port, scripts/meta_web.py); '
                    'gemini-web = Gemini web en navegador propio ya abierto (--port); copilot-web = Copilot Business (M365) igual, en chat temporal; enrutador = API optativa con cola')
    ru.add_argument('--respaldo-proveedores', action='store_true',
                    help='activar enrutador API solo si falla la consulta principal (desactivado por defecto)')
    ru.add_argument('--meta-port', type=int, help='Edge con sesión en Meta AI (por defecto META_PUERTO o 9265)')
    ru.add_argument('--worker-id', type=int, help='identificador estable del trabajador (por defecto PID)')
    ru.add_argument('--estado', type=Path, help='JSON de estado exclusivo de este trabajador')
    ru.add_argument('--modelo', help='modelo de la API (por defecto el de llm_api.PROVEEDORES)')
    ru.add_argument('--out', type=Path, help='carpeta de textos (por defecto .local/reading-texts/out); '
                    'la del bucle GPT para que publique también estos')
    ru.add_argument('--desde-final', action='store_true', help='recorrer la cola de pendientes desde el final')
    ru.add_argument('--parte', type=parte_arg, help='K/N: solo los libros cuyo id cae en la parte K de N, para que '
                    'varios bucles de API (groq, gemini, otro modelo) se repartan la cola sin pisarse')
    ru.add_argument('--catalogo-en-memoria', action='store_true',
                    help='cargar el catálogo en el propio carril, como antes del 26/12, en vez de leer el relevo del preparador')
    pp = sub.add_parser('preparar', help='proceso aparte del carril: carga el catálogo, deja el relevo en disco y sale')
    pp.add_argument('--out', type=Path, default=OUT)
    pp.add_argument('--codigo', help='huella del código del carril que lo pide (codigo_relevo)')
    pp.add_argument('--refresh-data', action='store_true', help='el catálogo de origin/main, no el del árbol')
    pp.add_argument('--horizonte', type=int, default=RELEVO_HORIZONTE)
    pp.add_argument('--fichas', type=int, default=RELEVO_FICHAS)
    au = sub.add_parser('auditar-inferencias', help='cuántos textos publicados caen en INFERENCIAS, por módulo (solo mide)')
    au.add_argument('--como-web', action='store_true', help='contar solo los bloques que hoy pasan valid_blocks (lento)')
    sub.add_parser('discrepancias', help='libros donde ChatGPT no coincide con nuestro género o público')
    sub.add_parser('publish')
    args = parser.parse_args(argv)
    if args.cmd in ('run', 'prompt'):
        if args.batch is None:
            args.batch = 20 if args.agrupar_autor else 5
        if args.batch < 1:
            parser.error('--batch debe ser positivo')
    if args.cmd == 'run':
        if args.proveedor in ('gemini-web', 'copilot-web') and args.port is None:
            parser.error(f'{args.proveedor} requiere --port explícito de un navegador propio')
        if args.port is None:
            args.port = 9240
        # 26/12: este catálogo del árbol seguía vivo en este marco durante todo el bucle, que además carga el suyo: dos
        # catálogos por carril. El bucle carga el que necesita, si lo necesita.
        return loop(args) or 0
    if args.cmd == 'preparar':
        import demanda_google
        demanda_google.renovar()
        return preparar_relevo(args.out, args.codigo, args.refresh_data, args.horizonte, args.fichas)
    data = cargar_catalogo(ROOT / 'data/reading-catalogue.json')
    catalogue.index_categories(data)
    if args.cmd == 'pending':
        rows = pending(data, state=read_json(STATE, {}))
        print(f'{len(rows)} pendientes')
        for b in rows[:20]:
            print(b['id'], b['titulo'])
    elif args.cmd == 'prompt':
        books = ([b for b in published(data) if b['id'] in args.ids] if args.ids else
                 next_batch(pending(data), set(), args.batch, agrupar_autor=args.agrupar_autor))
        print(build_prompt([payload(data, b) for b in books]))
    elif args.cmd == 'validate':
        by_id = {b['id']: b for b in published(data)}
        bad = 0
        base = os.path.realpath(os.getcwd())
        for arg in args.files:
            # Sonar S8707: solo ficheros .json bajo la carpeta actual, no cualquier ruta que llegue por argv.
            path = os.path.realpath(arg)
            if not (path.startswith(base + os.sep) and path.endswith('.json')):
                print(arg, 'fuera de la carpeta actual o no es .json')
                bad += 1
                continue
            t = read_json(Path(path))
            for row in (t['fichas'] if 'fichas' in t else [t]):
                blocks, errors = validate_text(payload(data, by_id[row['id']]), row) if row.get('id') in by_id else ([], ['libro desconocido'])
                bad += bool(errors)
                print(row.get('id'), f'{len(blocks)} bloques', 'OK' if not errors else '; '.join(errors))
        return 1 if bad else 0
    elif args.cmd == 'auditar-inferencias':
        # Solo mide: no retira ni reescribe nada. Lo publicado es lo que sale de publishable_blocks en los libros publicados.
        registros = []
        for b in published(data):
            record = read_json(ROOT / 'data/reading-texts' / f"{b['id']}.json")
            if record and record.get('bloques'):
                registros.append((b['id'], publishable_blocks(payload(data, b), record) if args.como_web else record['bloques']))
        r = auditar_inferencias(registros)
        print(f"{r['fichas']} fichas con texto; {r['fichas_afectadas']} con algún bloque que cae; "
              f"{r['fichas_sin_bloques']} se quedarían sin ninguno")
        for m, (total, caen) in sorted(r['modulos'].items(), key=lambda kv: -kv[1][1]):
            print(f'  {m}: {caen} de {total} ({100 * caen / total:.1f} %)')
        for t, n in sorted(r['tipos'].items(), key=lambda kv: -kv[1]):
            ident, modulo, texto = r['ejemplos'][t]
            print(f'  [{t}] {n} · p. ej. {ident} ({modulo}): {texto[:160]}')
    elif args.cmd == 'discrepancias':
        opinions = {**read_json(ROOT / 'data/reading-classification-gpt.json', {}), **read_json(CLASIFICACION, {})}
        different = {i: o for i, o in opinions.items() if not o['coincide']}
        print(f'{len(different)} discrepancias de {len(opinions)} opiniones')
        for i, o in different.items():
            print(i, '| nuestro:', ', '.join(o['genero_nuestro']) or '-', o['publico_nuestro'], '| GPT:', o['genero_gpt'], o['publico_gpt'], '|', o['motivo'])
    elif args.cmd == 'publish':
        # La autorreparación vigila esta publicación como un workflow más (scripts/estado_local.py).
        sys.path.insert(0, str(ROOT / 'scripts'))
        import estado_local
        with estado_local.vigilado('publicacion-textos', ROOT / '.local/reading-texts/publish.log',
                                   [sys.executable, '-u', str(Path(__file__).resolve()), 'publish'], ROOT) as resultado:
            if publish() == DEFERRED:
                resultado['conclusion'] = 'neutral'  # aplazada: ni éxito (no publicó) ni fallo que reparar
                return PUBLISH_DEFERRED
    return 0


# </carril>
if __name__ == '__main__':
    raise SystemExit(main())
