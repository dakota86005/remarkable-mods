# Offscreen harness for covers.qmd. Pulls the engine and tile blocks out of the
# .qmd (between the @@ markers), points them at a fake tablet folder and a mock
# Claude API, runs a scenario and saves screenshots.
#   python3 apps/covers/harness/run.py <outdir>
# Needs PySide6 and, for the type to look right, the EB Garamond font installed.
import json, os, re, shutil, sys, threading, time
from html import unescape as html_unescape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['QT_QUICK_BACKEND'] = 'software'
os.environ['QML_XHR_ALLOW_FILE_READ'] = '1'
os.environ['QML_XHR_ALLOW_FILE_WRITE'] = '1'

from PySide6.QtCore import QUrl, QTimer, QMetaObject, Q_ARG, Q_RETURN_ARG, Qt, QEventLoop
from PySide6.QtGui import QGuiApplication, QImage, QColor, QPainter, QFont
from PySide6.QtQuick import QQuickView

app = QGuiApplication(sys.argv)
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
QMD = os.path.join(REPO, 'packages/covers/files/home/root/xovi/exthome/qt-resource-rebuilder/covers.qmd')
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else '/tmp/covers-harness')
shutil.rmtree(OUT, ignore_errors=True)
ENV = os.path.join(OUT, 'env')
COV, DOCS, NAVE = (os.path.join(ENV, d) for d in ('covers', 'xochitl', 'homescreen/plates'))
for d in (COV, DOCS, NAVE, os.path.join(OUT, 'requests')):
    os.makedirs(d, exist_ok=True)

# ---------------------------------------------------------------- fake tablet
def page_png(path, text, color):
    img = QImage(280, 374, QImage.Format_RGB32)
    img.fill(QColor('white'))
    p = QPainter(img)
    p.setPen(QColor(color))
    p.setFont(QFont('EB Garamond', 18))
    p.drawText(img.rect().adjusted(16, 16, -16, -16), Qt.TextWordWrap, text)
    p.end()
    img.save(path)

def doc(id, name, kind, pages, texts, meta=None, parent='folder-1'):
    json.dump({'visibleName': name, 'parent': parent, 'type': 'DocumentType'}, open(os.path.join(DOCS, id + '.metadata'), 'w'))
    pids = ['%s-p%d' % (id, i) for i in range(pages)]
    c = {'fileType': kind, 'pageCount': pages, 'cPages': {'pages': [{'id': p} for p in pids]}}
    if meta:
        c['documentMetadata'] = meta
    json.dump(c, open(os.path.join(DOCS, id + '.content'), 'w'))
    os.makedirs(os.path.join(DOCS, id + '.thumbnails'), exist_ok=True)
    for pid, t in zip(pids, texts):
        page_png(os.path.join(DOCS, id + '.thumbnails', pid + '.png'), t, '#222')

json.dump({'visibleName': 'Home', 'parent': '', 'type': 'CollectionType'}, open(os.path.join(DOCS, 'folder-1.metadata'), 'w'))
doc('doc-a', 'garden journal 2026', 'notebook', 12, ['Aug 14. Ocotillo leafed out two days after the storm.', 'Planted desert marigold by the wall.', 'Quail family again at dusk.'])
doc('doc-b', 'Sonoran_field_notes_v2.pdf', 'pdf', 40, ['SONORAN DESERT FIELD NOTES', 'Contents'], {'title': 'Field Notes', 'authors': ['A. Naturalist']})
doc('doc-c', 'Broken thing', 'epub', 3, ['Chapter one'])
doc('doc-d', 'Offline thing', 'notebook', 1, ['hello'])
doc('doc-e', 'Slow thing', 'notebook', 1, ['slow'])
# a shelf for the 2.0 dealer: a Clinic folder, a folder inside it, and loose documents
json.dump({'visibleName': 'Clinic', 'parent': '', 'type': 'CollectionType'}, open(os.path.join(DOCS, 'folder-2.metadata'), 'w'))
json.dump({'visibleName': 'Cardiology', 'parent': 'folder-2', 'type': 'CollectionType'}, open(os.path.join(DOCS, 'folder-3.metadata'), 'w'))
SHELF = ['Quick Sheets', 'Cardiology Notes', 'antibiotic_guide_v3.pdf', 'Garden Log', 'Seed Orders', 'Bread Journal',
         'Superstition Hikes', 'Santa Fe 2026', 'Morning Pages', 'Field Notes', 'Reading List', 'Desert Solitaire',
         '2023 ACC AHA Guideline for the Diagnosis and Management of Atrial Fibrillation in Adults', 'Pharmacokinetics',
         'A', 'Electrocardiography & the Heart <draft>', 'meeting notes', 'Untitled']
for n, name in enumerate(SHELF):
    doc('s%d' % n, name, 'pdf' if name.endswith('.pdf') else 'notebook', 2, ['page one of ' + name, 'page two'],
        parent='folder-2' if n < 6 else ('folder-3' if n < 9 else ''))

# a placeholder plate (Dakota's real plates replace these on the tablet)
plate = QImage(420, 720, QImage.Format_RGB32)
plate.fill(QColor('#e9dfc9'))
p = QPainter(plate)
p.setBrush(QColor('#8a9a7b')); p.setPen(Qt.NoPen); p.drawEllipse(60, 160, 300, 420)
p.setBrush(QColor('#c49a4a')); p.drawEllipse(150, 90, 120, 120)
p.setPen(QColor('#1f1d1a')); p.setFont(QFont('EB Garamond', 20, italic=True))
p.drawText(plate.rect().adjusted(0, 0, 0, -30), Qt.AlignHCenter | Qt.AlignBottom, 'placeholder plate')
p.end()
plate.save(os.path.join(NAVE, 'agave.png'))
json.dump({'plates': [{'file': 'agave.png', 'caption': 'Century plant'}, {'file': 'quail.png', 'caption': 'Gambel quail'}]},
          open(os.path.join(NAVE, 'plates.json'), 'w'))

# ---------------------------------------------------------------- mock API
SAMPLES = os.path.join(HERE, 'samples')
calls = []

class Api(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['content-length'])))
        n = len(calls)
        calls.append({'headers': dict(self.headers), 'body': body})
        json.dump(calls[-1], open(os.path.join(OUT, 'requests', '%02d.json' % n), 'w'), indent=1)
        brief = body['messages'][0]['content'][-1]['text']
        if 'Slow thing' in brief:
            time.sleep(2)
        if 'Broken' in brief:
            return self.reply(500, {'type': 'error', 'error': {'type': 'api_error', 'message': 'boom'}})
        if 'Mode: draw' in brief:
            art = open(os.path.join(SAMPLES, 'art-wash.svg' if 'pen and wash' in brief else 'art-flat.svg')).read()
            art = art.replace('</svg>', '<text x="10" y="10">nope</text><script>x()</script><image href="http://x/y.png"/></svg>')
            out = {'title': 'Quick Sheets' if 'Quick Sheets' in brief else '', 'subject': 'century plant %d' % n, 'note': 'A century plant.', 'bounds': {'x': 60, 'y': 140, 'w': 880, 'h': 940}, 'svg': art}
            return self.reply(200, {'id': 'msg_1', 'type': 'message', 'model': body['model'], 'stop_reason': 'end_turn',
                                    'content': [{'type': 'text', 'text': json.dumps(out)}], 'usage': {'input_tokens': 3000, 'output_tokens': 1500}})
        if 'Mode: plate' in brief:
            out = {'title': 'Field Notes', 'note': 'The century plant plate for a desert field guide.', 'plate': 'agave.png',
                   'plate_box': {'x': 330, 'y': 300, 'w': 960, 'h': 1350}, 'svg': open(os.path.join(SAMPLES, 'plate.svg')).read()}
        else:
            # wrap in junk to exercise clean()
            svg = open(os.path.join(SAMPLES, 'custom.svg')).read()
            svg = svg.replace('<rect x="0"', '<script>alert(1)</script><image href="http://x/y.png"/><rect onclick="x()" x="0"')
            out = {'title': 'Garden Journal', 'note': 'An ocotillo after rain.', 'plate': '',
                   'plate_box': {'x': 0, 'y': 0, 'w': 0, 'h': 0}, 'svg': svg}
        self.reply(200, {'id': 'msg_1', 'type': 'message', 'model': body['model'], 'stop_reason': 'end_turn',
                         'content': [{'type': 'thinking', 'thinking': ''}, {'type': 'text', 'text': json.dumps(out)}],
                         'usage': {'input_tokens': 4321, 'output_tokens': 2345}})

    def reply(self, code, obj):
        data = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

srv = ThreadingHTTPServer(('127.0.0.1', 0), Api)
threading.Thread(target=srv.serve_forever, daemon=True).start()
API = 'http://127.0.0.1:%d' % srv.server_address[1]
json.dump({'model': 'claude-opus-5-5', 'effort': 'medium', 'api': API}, open(os.path.join(COV, 'settings.json'), 'w'))
json.dump({}, open(os.path.join(COV, 'index.json'), 'w'))
EXTRA_PACKS = [os.path.join(HERE, 'samples', 'packs', 'spring')]
# cover packs, as the covers package installs them (plus any --pack-dir extras)
PACKS_SRC = os.path.join(REPO, 'packages/covers/files/home/root/.local/share/covers/packs')
shutil.copytree(PACKS_SRC, os.path.join(COV, 'packs'), dirs_exist_ok=True)
for extra in globals().get('EXTRA_PACKS', []):
    shutil.copytree(extra, os.path.join(COV, 'packs', os.path.basename(os.path.normpath(extra))), dirs_exist_ok=True)
import subprocess
subprocess.run(['sh', os.path.join(REPO, 'packages/covers/files/home/root/.local/share/covers/refresh-packs.sh'), os.path.join(COV, 'packs')], check=True, stdout=subprocess.DEVNULL)


# ---------------------------------------------------------------- QML
src = open(QMD).read()
# 1.0.0 bug: the tablet's Qt drops in-place changes to objects held in var
# properties (this PySide6 keeps them, so it can't reproduce it). Forbid the pattern.
bad = re.findall(r'(aiCovers\.\w+(?:\[[^\]]*\]|\.\w+)+\s*=[^=])', src)
bad += re.findall(r'(aiCovers\.\w+\.(?:push|splice|pop|shift)\()', src)
if bad:
    print('FAIL in-place change of an engine var property:', bad)
    sys.exit(1)
def block(name):
    m = re.search(r'// ---- @@%s-BEGIN[^\n]*\n(.*?)\n\s*// ---- @@%s-END' % (name, name), src, re.S)
    return m.group(1)
engine = block('ENGINE')
engine = engine.replace('file:///home/root/.local/share/covers/', 'file://' + COV + '/')
engine = engine.replace('file:///home/root/.local/share/remarkable/xochitl/', 'file://' + DOCS + '/')
engine = engine.replace('file:///home/root/.local/share/homescreen/plates/', 'file://' + NAVE + '/')
engine = engine.replace('interval: 120000', 'interval: 1500').replace('e.tries * e.tries * 60000', 'e.tries * e.tries * 300')
tile = block('TILE').replace('Entity.Type.File', '1')
desk = block('DESK')

qml = '''import QtQuick
Item {
    id: root
    width: 1404; height: 1872
    property var selection: null
    Rectangle { anchors.fill: parent; color: "white" }
    Item { id: aiCovers; objectName: "aiCovers"; visible: false
%s
    }
    Row { x: 40; y: 40; spacing: 40
        Repeater { model: ["doc-a", "doc-b", "doc-c", "doc-d"]
            delegate: Item { id: gridItem; width: 286; height: 381
                property string entityId: modelData
                property int type: 1
                Rectangle { id: _image; anchors.fill: parent; color: "#eeeeee"
                    Text { anchors.centerIn: parent; text: "stock " + modelData; color: "#888" }
                    Item { id: aiCoverTile; parent: _image; anchors.fill: parent; clip: true
%s
                    }
                }
                Rectangle { anchors.fill: parent; color: "transparent"; border.width: 2.5; border.color: "black"; radius: 5 }
            }
        }
    }
    Grid { x: 40; y: 470; columns: 6; spacing: 24
        Repeater { model: 18
            delegate: Item { id: gridItem; width: 200; height: 267
                property string entityId: "s" + index
                property int type: 1
                Rectangle { id: _image; anchors.fill: parent; color: "#eeeeee"
                    Item { id: aiCoverTile; parent: _image; anchors.fill: parent; clip: true
%s
                    }
                }
            }
        }
    }
    Item { id: aiCoverDesk; objectName: "aiCoverDesk"; anchors.fill: parent; z: 60; visible: aiCovers.deskOpen
%s
    }
}
''' % (engine, tile, tile, desk)
open(os.path.join(OUT, 'test.qml'), 'w').write(qml)

view = QQuickView()
view.setSource(QUrl.fromLocalFile(os.path.join(OUT, 'test.qml')))
if view.status() != QQuickView.Ready:
    for e in view.errors():
        print('QML ERROR', e.toString())
    sys.exit(1)
view.show()
eng = view.rootObject().findChild(object, 'aiCovers')

def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

def until(cond, ms=15000):
    t = time.time()
    while time.time() - t < ms / 1000:
        wait(100)
        if cond():
            return True
    return False

def index():
    # the engine may be mid-write; try again shortly
    for _ in range(20):
        try:
            return json.load(open(os.path.join(COV, 'index.json')))
        except ValueError:
            wait(50)
    return {}

ARITY = {'request': 5, 'openDesk': 2}
def call(fn, *args):
    args = list(args) + [None] * (ARITY.get(fn, 0) - len(args))
    QMetaObject.invokeMethod(eng, fn, *[Q_ARG('QVariant', a) for a in args])

def ask(fn, *args):
    v = QMetaObject.invokeMethod(eng, fn, Q_RETURN_ARG('QVariant'), *[Q_ARG('QVariant', a) for a in args])
    return v.toVariant() if hasattr(v, 'toVariant') else v

def shot(name):
    wait(600)
    view.grabWindow().save(os.path.join(OUT, name))

results = []
def check(name, ok, detail=''):
    results.append((name, ok))
    print(('PASS ' if ok else 'FAIL ') + name + ((' : ' + str(detail)) if detail and not ok else ''))

until(lambda: eng.property('loaded'))

# 1. no key: request waits, tile says so
call('tap', ['{doc-a}'], 'custom', None)
check('no key -> waits for key', until(lambda: index().get('doc-a', {}).get('err') == 'key'), index())
shot('1-no-key.png')
check('no request sent without a key', len(calls) == 0)

# 2. key arrives -> custom cover made
open(os.path.join(COV, 'api-key'), 'w').write('sk-ant-test-key\n')
call('next')
check('custom cover ready', until(lambda: index().get('doc-a', {}).get('state') == 'ready'), index())
svg = open(os.path.join(COV, 'doc-a.svg')).read() if os.path.exists(os.path.join(COV, 'doc-a.svg')) else ''
check('svg cleaned', svg and '<script' not in svg and '<image' not in svg and 'onclick' not in svg, svg[:300])
b = calls[0]['body']; h = {k.lower(): v for k, v in calls[0]['headers'].items()}
check('request: key + version headers', h.get('x-api-key') == 'sk-ant-test-key' and h.get('anthropic-version') == '2023-06-01')
check('request: fallbacks on opus 5.5', b.get('fallbacks') == 'default' and 'server-side-fallback' in h.get('anthropic-beta', ''))
check('request: 3 page images', sum(1 for c in b['messages'][0]['content'] if c['type'] == 'image') == 3)
check('request: structured output schema', b['output_config']['format']['type'] == 'json_schema')
check('request: brief has name + folder', 'garden journal 2026' in b['messages'][0]['content'][-1]['text'] and 'folder: Home' in b['messages'][0]['content'][-1]['text'])

# 3. plate cover
call('request', ['doc-b'], 'plate')
check('plate cover ready', until(lambda: index().get('doc-b', {}).get('state') == 'ready'), index())
e = index().get('doc-b', {})
check('plate chosen + box', e.get('plate') == 'agave.png' and e.get('box', {}).get('w') == 960, e)
bb = calls[-1]['body']
check('plate enum offered', 'agave.png' in json.dumps(bb['output_config']['format']['schema']))
check('plate brief lists captions', 'Century plant' in bb['messages'][0]['content'][-1]['text'])

# 4. server errors: 3 tries then failed, quietly
call('request', ['doc-c'], 'custom')
check('500 x3 -> failed', until(lambda: index().get('doc-c', {}).get('state') == 'failed', 20000), index().get('doc-c'))

# 5. offline: stays pending, no tries used
good = API
settings = json.load(open(os.path.join(COV, 'settings.json')))
settings['api'] = 'http://127.0.0.1:9'
json.dump(settings, open(os.path.join(COV, 'settings.json'), 'w'))
call('request', ['doc-d'], 'custom')
check('offline -> pending, no try used', until(lambda: index().get('doc-d', {}).get('err') == 'offline'), index().get('doc-d'))
check('offline tries stay 0', index().get('doc-d', {}).get('tries') == 0)
shot('2-covers.png')
settings['api'] = good
json.dump(settings, open(os.path.join(COV, 'settings.json'), 'w'))
check('back online -> made by the retry timer', until(lambda: index().get('doc-d', {}).get('state') == 'ready', 10000), index().get('doc-d'))

# 6. redo keeps old cover visible; reset goes back to stock
call('request', ['doc-a'], 'custom')
check('redo -> ready again, version bumped', until(lambda: index().get('doc-a', {}).get('v') == 2), index().get('doc-a'))
# selection shapes from C++: a set keyed by uuid, and a comma string
U = '1b2c3d4e-0000-4000-8000-00000000abcd'
call('tap', {'{' + U + '}': True}, 'plate', None)
check('selection as map keyed by uuid', until(lambda: U in index()), list(index().keys()))
call('tap', [], 'reset', {'selectedIds': 'doc-z1,doc-z2'})
def logtext():
    p = os.path.join(COV, 'log.txt')
    return open(p).read() if os.path.exists(p) else ''
check('falls back to selection object', until(lambda: 'reset for 2 document(s)' in logtext()), logtext()[-400:])
# xochitl's EntitySelection: opaque selectedIds, firstSelectedId + size
call('tap', 'QVariant(xofm::libs::explorer::Selection<EntityId>, )', 'reset', {'size': 1, 'firstSelectedId': '{doc-q}', 'selectedIds': None})
check('reads firstSelectedId', until(lambda: 'reset for 1 document(s) doc-q' in logtext()), logtext()[-400:])
# cover packs: the style item cycles packs, a request records its pack, the prompt is the pack's
def packs_listed():
    v = eng.property('packList')
    v = v.toVariant() if hasattr(v, 'toVariant') else v
    return len(v or [])
check('two packs listed', until(lambda: packs_listed() == 2), packs_listed())
call('cyclePack')
check('style switched to spring', until(lambda: json.load(open(os.path.join(COV, 'settings.json'))).get('pack') == 'spring'), open(os.path.join(COV, 'settings.json')).read())
n0 = len(calls)
call('tap', ['doc-b'], 'custom', None)
check('request records pack', until(lambda: index().get('doc-b', {}).get('pack') == 'spring'), index().get('doc-b'))
check('spring prompt sent', until(lambda: len(calls) > n0 and 'TEST-SPRING-TASTE' in calls[-1]['body']['system'] and 'blossom: ' in calls[-1]['body']['messages'][0]['content'][-1]['text']), calls[-1]['body']['system'][:200] if calls else '')
check('spring has no plates', len(calls) > n0 and calls[-1]['body']['output_config']['format']['schema']['properties']['plate']['enum'] == [''])
call('cyclePack')
check('style back to southwest', until(lambda: json.load(open(os.path.join(COV, 'settings.json'))).get('pack') == 'southwest'))
call('tap', ['doc-d'], 'reset', None)
check('reset removes entry', until(lambda: 'doc-d' not in index()))
shot('3-final.png')

# full-size renders of the two sample covers for the reviewer
for name in ('custom', 'plate'):
    from PySide6.QtSvg import QSvgRenderer
    r = QSvgRenderer(os.path.join(SAMPLES, name + '.svg'))
    img = QImage(810, 1080, QImage.Format_RGB32); img.fill(QColor('white'))
    pp = QPainter(img)
    if name == 'plate':
        from PySide6.QtCore import QRect
        pl = QImage(os.path.join(NAVE, 'agave.png')).scaled(480, 675, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        pp.drawImage(QRect(165, 150, 480, 675), pl, QRect((pl.width() - 480) // 2, (pl.height() - 675) // 2, 480, 675))
    r.render(pp); pp.end()
    img.save(os.path.join(OUT, 'full-' + name + '.png'))

lg = open(os.path.join(COV, 'log.txt')).read() if os.path.exists(os.path.join(COV, 'log.txt')) else ''
check('log records each step', all(k in lg for k in ('menu: custom for 1 document(s) doc-a', 'reading the pages', 'sending custom request', 'reply HTTP 200', 'cover saved')), lg[-600:])
# 7. redo while Claude is drawing: the old cover stays up, the newest request wins
call('request', ['doc-e'], 'custom')
check('slow cover ready', until(lambda: index().get('doc-e', {}).get('state') == 'ready'), index().get('doc-e'))
e1 = index().get('doc-e', {})
n0 = len(calls)
call('request', ['doc-e'], 'custom')
until(lambda: len(calls) > n0, 5000)
e = index().get('doc-e', {})
check('redo keeps the old cover (keep, title, v)', e.get('state') == 'pending' and e.get('keep') is True and e.get('title') == e1.get('title') and e.get('v') == e1.get('v'), e)
call('request', ['doc-e'], 'plate')
check('redo during flight -> newest request wins', until(lambda: index().get('doc-e', {}).get('state') == 'ready' and index().get('doc-e', {}).get('mode') == 'plate', 15000), index().get('doc-e'))
check('stale reply dropped', index().get('doc-e', {}).get('v') == (e1.get('v') or 0) + 1 and 'reply dropped' in logtext(), index().get('doc-e'))

# 8. SVG cleaning: styling tspans stay on one line; positioned ones become one text each
def clean(svg):
    return QMetaObject.invokeMethod(eng, 'clean', Q_RETURN_ARG('QVariant'), Q_ARG('QVariant', svg))
out = clean("<svg viewBox='0 0 1620 2160'><text x='810' y='400' font-size='200' text-anchor='middle'>The <tspan font-style='italic'>Monsoon</tspan></text></svg>")
check('inline tspan stays one line', out.count('<text') == 1 and 'The Monsoon' in out, out)
out = clean("<svg viewBox='0 0 1620 2160'><text font-size='200' text-anchor='middle'><tspan x='810' y='400'>Big</tspan><tspan x='810' dy='220'>Sky</tspan></text></svg>")
check('positioned tspans split into texts', out.count('<text') == 2 and "y='620'" in out and '<tspan' not in out, out)
check('truncated svg rejected', clean("<svg viewBox='0 0 1620 2160'><rect x='0'") == '')

# 9. missing packs: fall back without looping
sw = os.path.join(COV, 'packs', 'southwest', 'pack.json')
os.rename(sw, sw + '.off')
eng.setProperty('packList', [{'id': 'ghost', 'name': 'Ghost'}, {'id': 'southwest', 'name': 'Southwest'}])
call('usePack', 'ghost', None, None)
wait(1500)
check('missing packs: no fallback loop', logtext().count('not found') == 2 and 'no usable pack' in logtext(), logtext()[-400:])
os.rename(sw + '.off', sw)

# 10. refresh-packs.sh (BusyBox when there is one): names with commas and quotes, odd folders
RP = os.path.join(OUT, 'packs-test')
for d, txt in (('a', '{"id": "a", "name": "Field notes, Sonoran \\"desk\\" ed.", "taste": "x"}'),
               ('b', '{\n "name"  :  "Plain",\r\n "custom": ["Mode: custom."]\n}\n'), ('c', '{"taste": "no name"}'),
               ('bad name', '{"name": "x", "taste": "y"}'), ('notapack', '{"name": "Nope"}')):
    os.makedirs(os.path.join(RP, d), exist_ok=True)
    open(os.path.join(RP, d, 'pack.json'), 'w').write(txt)
shell = ['busybox', 'sh'] if shutil.which('busybox') else ['sh']
subprocess.run(shell + [os.path.join(REPO, 'packages/covers/files/home/root/.local/share/covers/refresh-packs.sh'), RP], stdout=subprocess.DEVNULL)
try:
    pj = json.load(open(os.path.join(RP, 'packs.json')))
except Exception as ex:
    pj = {'error': str(ex)}
check('refresh-packs.sh: valid JSON, names kept', pj == {'packs': [{'id': 'a', 'name': 'Field notes, Sonoran "desk" ed.'}, {'id': 'b', 'name': 'Plain'}, {'id': 'c', 'name': 'c'}]}, pj)

exec(open(os.path.join(HERE, 'v2.py')).read())

print('%d/%d passed' % (sum(1 for _, ok in results if ok), len(results)))
print('log.txt:\n' + (open(os.path.join(COV, 'log.txt')).read() if os.path.exists(os.path.join(COV, 'log.txt')) else '(none)'))
srv.shutdown()
sys.exit(0 if all(ok for _, ok in results) else 1)
