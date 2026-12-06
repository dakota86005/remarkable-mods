# Cover studio: make real covers off the tablet with the tablet's own engine.
#
# Runs the engine block of covers.qmd (same prompts, same request, same SVG
# cleaning) against a folder of sample documents, sends the requests to the
# real Claude API through a small local relay, and renders every cover with
# Qt SVG (the renderer the tablet uses) at full size and at home-screen tile
# size, plus a contact sheet and an HTML gallery.
#
#   ANTHROPIC_API_KEY=... python3 apps/covers/studio/make.py [outdir]
#       [--mode draw|quick|custom|plate|both] [--layout L] [--style S] [--only name,name] [--docs file.json] [--model M] [--effort E] [--mock]
#
# draw: the 2.0 way (the engine deals and sets the cover, Claude draws the picture).
# quick: 2.0 covers with the built-in motifs, no API at all. custom and plate are the 1.x modes.
#
# --mock answers with the harness samples instead of calling the API.
# --dump DIR writes each request (system prompt, brief, page images, schema) to
#   DIR/<doc>-<mode>/ instead of calling the API, so another Claude can answer it.
# --replies DIR answers each request with DIR/<doc>-<mode>/reply.json (the JSON
#   object the API would have returned as text) and renders the gallery.
# Needs PySide6 and EB Garamond installed for the type to look right.
import argparse, base64, html, json, os, re, shutil, ssl, sys, threading, time, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['QT_QUICK_BACKEND'] = 'software'
os.environ['QML_XHR_ALLOW_FILE_READ'] = '1'
os.environ['QML_XHR_ALLOW_FILE_WRITE'] = '1'

from PySide6.QtCore import QUrl, QTimer, QMetaObject, Q_ARG, Qt, QEventLoop, QRectF
from PySide6.QtGui import QGuiApplication, QImage, QColor, QPainter, QFont, QPen
from PySide6.QtQuick import QQuickView
from PySide6.QtSvg import QSvgRenderer

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
QMD = os.path.join(REPO, 'packages/covers/files/home/root/xovi/exthome/qt-resource-rebuilder/covers.qmd')
SAMPLES = os.path.join(REPO, 'apps/covers/harness/samples')

ap = argparse.ArgumentParser()
ap.add_argument('out', nargs='?', default='/tmp/covers-studio')
ap.add_argument('--mode', default='draw', choices=['draw', 'quick', 'custom', 'plate', 'both'])
ap.add_argument('--layout', default='', help='fix the layout (draw and quick): journal, folio, banded, block, pattern, quarter')
ap.add_argument('--style', default='', help='fix the drawing style (draw and quick): wash, flat, plate')
ap.add_argument('--only', default='')
ap.add_argument('--docs', default='', help='another documents.json to use')
ap.add_argument('--model', default='claude-opus-5-5')
ap.add_argument('--effort', default='medium')
ap.add_argument('--mock', action='store_true')
ap.add_argument('--dump', default='')
ap.add_argument('--replies', default='')
ap.add_argument('--pack', default='southwest', help='pack id to use (settings.json pack)')
ap.add_argument('--pack-dir', action='append', default=[], help='extra pack folder(s) to install, e.g. a pack under development')
ap.add_argument('--timeout', type=int, default=1800, help='seconds for the whole run')
a = ap.parse_args()

key = os.environ.get('ANTHROPIC_API_KEY', '').strip()
if not key and not (a.mock or a.dump or a.replies or a.mode == 'quick'):
    sys.exit('Set ANTHROPIC_API_KEY (or use --mock).')

app = QGuiApplication(sys.argv)
OUT = os.path.abspath(a.out)
shutil.rmtree(OUT, ignore_errors=True)
ENV = os.path.join(OUT, 'env')
COV, DOCS, PLATES = (os.path.join(ENV, d) for d in ('covers', 'xochitl', 'plates'))
for d in (COV, DOCS, PLATES, os.path.join(OUT, 'requests'), os.path.join(OUT, 'covers')):
    os.makedirs(d, exist_ok=True)

# ---------------------------------------------------------------- sample documents
def page_png(path, lines, hand):
    img = QImage(280, 374, QImage.Format_RGB32)
    img.fill(QColor('white'))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QColor('#222'))
    f = QFont('EB Garamond', 15 if hand else 13)
    f.setItalic(hand)
    p.setFont(f)
    p.drawText(QRectF(18, 18, 244, 338), Qt.TextWordWrap, '\n'.join(lines))
    p.end()
    img.save(path)

DOCS_SPEC = json.load(open(a.docs or os.path.join(HERE, 'documents.json')))
only = [s for s in a.only.split(',') if s]
folders = set()
for d in DOCS_SPEC:
    if only and d['id'] not in only:
        continue
    folders.add(d['folder'])
    json.dump({'visibleName': d['name'], 'parent': 'f-' + d['folder'], 'type': 'DocumentType'},
              open(os.path.join(DOCS, d['id'] + '.metadata'), 'w'))
    pids = ['%s-p%d' % (d['id'], i) for i in range(len(d['pages']))]
    c = {'fileType': d['kind'], 'pageCount': d.get('pageCount', len(pids)), 'cPages': {'pages': [{'id': p} for p in pids]}}
    if d.get('meta'):
        c['documentMetadata'] = d['meta']
    json.dump(c, open(os.path.join(DOCS, d['id'] + '.content'), 'w'))
    os.makedirs(os.path.join(DOCS, d['id'] + '.thumbnails'), exist_ok=True)
    for pid, lines in zip(pids, d['pages']):
        page_png(os.path.join(DOCS, d['id'] + '.thumbnails', pid + '.png'), lines, d['kind'] == 'notebook')
for f in folders:
    json.dump({'visibleName': f, 'parent': '', 'type': 'CollectionType'}, open(os.path.join(DOCS, 'f-' + f + '.metadata'), 'w'))
ids = [d['id'] for d in DOCS_SPEC if not only or d['id'] in only]
names = {d['id']: d['name'] for d in DOCS_SPEC}

# placeholder plates (Dakota's own plates replace these on the tablet)
for fn, cap, colors in [('agave.png', 'Century plant', ('#e9dfc9', '#8a9a7b', '#c49a4a')),
                        ('quail.png', 'Gambel quail', ('#e9dfc9', '#7a5a73', '#b5653f'))]:
    img = QImage(420, 720, QImage.Format_RGB32)
    img.fill(QColor(colors[0]))
    p = QPainter(img)
    p.setBrush(QColor(colors[1])); p.setPen(Qt.NoPen); p.drawEllipse(60, 160, 300, 420)
    p.setBrush(QColor(colors[2])); p.drawEllipse(150, 90, 120, 120)
    p.setPen(QColor('#1f1d1a')); p.setFont(QFont('EB Garamond', 20, italic=True))
    p.drawText(img.rect().adjusted(0, 0, 0, -30), Qt.AlignHCenter | Qt.AlignBottom, 'placeholder: ' + cap)
    p.end()
    img.save(os.path.join(PLATES, fn))
json.dump({'plates': [{'file': 'agave.png', 'caption': 'Century plant'}, {'file': 'quail.png', 'caption': 'Gambel quail'}]},
          open(os.path.join(PLATES, 'plates.json'), 'w'))

# ---------------------------------------------------------------- relay to the API
CA = '/root/.ccr/ca-bundle.crt'
ctx = ssl.create_default_context(cafile=CA if os.path.exists(CA) else None)
log = []

class Relay(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        raw = self.rfile.read(int(self.headers['content-length']))
        body = json.loads(raw)
        n = len(log)
        log.append({'t': time.time()})
        json.dump({'body': body}, open(os.path.join(OUT, 'requests', '%02d-request.json' % n), 'w'), indent=1)
        brief = body['messages'][0]['content'][-1]['text']
        mname = re.search(r'name in the file list: (.*)', brief)
        did = next((i for i in ids if mname and names[i] == mname.group(1).strip()), 'doc%02d' % n)
        slot = '%s-%s' % (did, 'draw' if 'Mode: draw' in brief else ('plate' if 'Mode: plate' in brief else 'custom'))
        if a.dump:
            d = os.path.join(os.path.abspath(a.dump), slot)
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, 'system.txt'), 'w').write(body['system'])
            open(os.path.join(d, 'brief.txt'), 'w').write(brief)
            json.dump(body['output_config']['format']['schema'], open(os.path.join(d, 'schema.json'), 'w'), indent=1)
            k = 0
            for c in body['messages'][0]['content']:
                if c['type'] == 'image':
                    k += 1
                    ext = 'png' if 'png' in c['source']['media_type'] else 'jpg'
                    open(os.path.join(d, 'page-%d.%s' % (k, ext)), 'wb').write(base64.b64decode(c['source']['data']))
            json.dump({k2: v for k2, v in body.items() if k2 not in ('system', 'messages')}, open(os.path.join(d, 'request-meta.json'), 'w'), indent=1)
            print('  dumped', slot, flush=True)
            return self.reply(400, json.dumps({'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'dumped'}}).encode())
        if a.replies:
            rp = os.path.join(os.path.abspath(a.replies), slot, 'reply.json')
            if not os.path.exists(rp):
                return self.reply(400, json.dumps({'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'no reply for ' + slot}}).encode())
            res = {'type': 'message', 'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': open(rp).read()}],
                   'usage': {'input_tokens': 0, 'output_tokens': 0}}
            return self.reply(200, json.dumps(res).encode())
        if a.mock and 'Mode: draw' in brief:
            out = {'title': '', 'subject': 'sample', 'note': 'mock reply', 'bounds': {'x': 60, 'y': 140, 'w': 880, 'h': 940},
                   'svg': open(os.path.join(SAMPLES, 'art-wash.svg' if 'pen and wash' in brief else 'art-flat.svg')).read()}
            res = {'type': 'message', 'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': json.dumps(out)}],
                   'usage': {'input_tokens': 0, 'output_tokens': 0}}
            return self.reply(200, json.dumps(res).encode())
        if a.mock:
            plate = 'Mode: plate' in brief
            out = {'title': 'Sample', 'note': 'mock reply', 'plate': 'agave.png' if plate else '',
                   'plate_box': {'x': 330, 'y': 300, 'w': 960, 'h': 1350} if plate else {'x': 0, 'y': 0, 'w': 0, 'h': 0},
                   'svg': open(os.path.join(SAMPLES, 'plate.svg' if plate else 'custom.svg')).read()}
            res = {'type': 'message', 'stop_reason': 'end_turn', 'content': [{'type': 'text', 'text': json.dumps(out)}],
                   'usage': {'input_tokens': 0, 'output_tokens': 0}}
            return self.reply(200, json.dumps(res).encode())
        hdrs = {k: v for k, v in self.headers.items() if k.lower() in ('x-api-key', 'anthropic-version', 'anthropic-beta', 'content-type')}
        req = urllib.request.Request('https://api.anthropic.com/v1/messages', data=raw, headers=hdrs, method='POST')
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=600) as r:
                code, data = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, data = e.code, e.read()
        except Exception as e:
            code, data = 502, json.dumps({'type': 'error', 'error': {'type': 'relay', 'message': str(e)}}).encode()
        open(os.path.join(OUT, 'requests', '%02d-response.json' % n), 'wb').write(data)
        log[-1].update(code=code, secs=round(time.time() - log[-1]['t']))
        try:
            u = json.loads(data).get('usage', {})
            log[-1].update(inp=u.get('input_tokens', 0), outp=u.get('output_tokens', 0))
        except Exception:
            pass
        print('  API %s in %ss' % (code, log[-1]['secs']), flush=True)
        self.reply(code, data)

    def reply(self, code, data):
        self.send_response(code)
        self.send_header('content-type', 'application/json')
        self.send_header('content-length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

srv = ThreadingHTTPServer(('127.0.0.1', 0), Relay)
threading.Thread(target=srv.serve_forever, daemon=True).start()
EXTRA_PACKS = a.pack_dir
json.dump({'model': a.model, 'effort': a.effort, 'pack': a.pack, 'api': 'http://127.0.0.1:%d' % srv.server_address[1]},
          open(os.path.join(COV, 'settings.json'), 'w'))
json.dump({}, open(os.path.join(COV, 'index.json'), 'w'))
# cover packs, as the covers package installs them (plus any --pack-dir extras)
PACKS_SRC = os.path.join(REPO, 'packages/covers/files/home/root/.local/share/covers/packs')
shutil.copytree(PACKS_SRC, os.path.join(COV, 'packs'), dirs_exist_ok=True)
for extra in globals().get('EXTRA_PACKS', []):
    shutil.copytree(extra, os.path.join(COV, 'packs', os.path.basename(os.path.normpath(extra))), dirs_exist_ok=True)
import subprocess
subprocess.run(['sh', os.path.join(REPO, 'packages/covers/files/home/root/.local/share/covers/refresh-packs.sh'), os.path.join(COV, 'packs')], check=True, stdout=subprocess.DEVNULL)

open(os.path.join(COV, 'api-key'), 'w').write((key or 'mock') + '\n')

# ---------------------------------------------------------------- the engine, as on the tablet
src = open(QMD).read()
m = re.search(r'// ---- @@ENGINE-BEGIN[^\n]*\n(.*?)\n\s*// ---- @@ENGINE-END', src, re.S)
engine = m.group(1)
engine = engine.replace('file:///home/root/.local/share/covers/', 'file://' + COV + '/')
engine = engine.replace('file:///home/root/.local/share/remarkable/xochitl/', 'file://' + DOCS + '/')
engine = engine.replace('file:///home/root/.local/share/homescreen/plates/', 'file://' + PLATES + '/')
engine = engine.replace('file:///home/root/.local/share/covers/plates/', 'file://' + PLATES + '/')
qml = 'import QtQuick\nItem {\n    Item { id: aiCovers; objectName: "aiCovers"\n%s\n    }\n}\n' % engine
open(os.path.join(OUT, 'studio.qml'), 'w').write(qml)
view = QQuickView()
view.setSource(QUrl.fromLocalFile(os.path.join(OUT, 'studio.qml')))
if view.status() != QQuickView.Ready:
    for e in view.errors():
        print('QML ERROR', e.toString())
    sys.exit(1)
eng = view.rootObject().findChild(object, 'aiCovers')

def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()

def index():
    for _ in range(20):
        try:
            return json.load(open(os.path.join(COV, 'index.json')))
        except ValueError:
            wait(50)
    return {}

t0 = time.time()
while not eng.property('loaded') and time.time() - t0 < 10:
    wait(100)

# ---------------------------------------------------------------- render
TILE_W = 290

def render(svg_path, plate, box, w):
    h = round(w * 2160 / 1620)
    img = QImage(w, h, QImage.Format_RGB32)
    img.fill(QColor('white'))
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    s = w / 1620
    if plate and box and box.get('w'):
        pi = QImage(os.path.join(PLATES, plate))
        if not pi.isNull():
            bw, bh = box['w'] * s, box['h'] * s
            k = max(bw / pi.width(), bh / pi.height())
            sw, sh = bw / k, bh / k
            p.drawImage(QRectF(box['x'] * s, box['y'] * s, bw, bh), pi,
                        QRectF((pi.width() - sw) / 2, (pi.height() - sh) / 2, sw, sh))
    r = QSvgRenderer(svg_path)
    r.render(p, QRectF(0, 0, w, h))
    p.end()
    return img

def run(mode):
    print('== %s covers for %d documents' % (mode, len(ids)), flush=True)
    pins = {k: v for k, v in (('layout', a.layout), ('style', a.style)) if v}
    QMetaObject.invokeMethod(eng, 'request', Q_ARG('QVariant', ids), Q_ARG('QVariant', mode), Q_ARG('QVariant', pins), Q_ARG('QVariant', None), Q_ARG('QVariant', None))
    deadline = time.time() + a.timeout
    last = ''
    while time.time() < deadline:
        wait(1000)
        idx = index()
        states = [idx.get(i, {}).get('state', '?') for i in ids]
        line = ' '.join('%s:%s' % (i, s) for i, s in zip(ids, states))
        if line != last:
            print(' ', line, flush=True); last = line
        if all(s in ('ready', 'failed') for s in states):
            break
    res = []
    idx = index()
    for i in ids:
        e = idx.get(i, {})
        svg = os.path.join(COV, i + '.svg')
        item = {'id': i, 'name': names[i], 'mode': mode, 'state': e.get('state'), 'title': e.get('title', ''),
                'note': e.get('note', ''), 'plate': e.get('plate', ''), 'err': e.get('err', ''), 'hand': e.get('hand')}
        if e.get('state') == 'ready' and os.path.exists(svg):
            base = '%s-%s' % (i, mode)
            shutil.copy(svg, os.path.join(OUT, 'covers', base + '.svg'))
            render(svg, e.get('plate'), e.get('box'), 1620).save(os.path.join(OUT, 'covers', base + '.png'))
            render(svg, e.get('plate'), e.get('box'), TILE_W).save(os.path.join(OUT, 'covers', base + '-tile.png'))
            item['base'] = base
        res.append(item)
    return res

items = []
for mode in (['custom', 'plate'] if a.mode == 'both' else [a.mode]):
    items += run(mode)
    if mode == 'custom' and a.mode == 'both':
        # start plate mode fresh
        json.dump({}, open(os.path.join(COV, 'index.json'), 'w'))
        QMetaObject.invokeMethod(eng, 'load')
        wait(1500)

# contact sheet: tiles at true tile size, as on the home screen
ok = [i for i in items if i.get('base')]
cols = 4
gap, lab = 36, 46
th = round(TILE_W * 2160 / 1620)
rows = max(1, (len(ok) + cols - 1) // cols)
sheet = QImage(cols * TILE_W + (cols + 1) * gap, rows * (th + lab + gap) + gap, QImage.Format_RGB32)
sheet.fill(QColor('#f4f4f2'))
p = QPainter(sheet)
p.setRenderHint(QPainter.Antialiasing)
for n, it in enumerate(ok):
    x = gap + (n % cols) * (TILE_W + gap)
    y = gap + (n // cols) * (th + lab + gap)
    p.drawImage(x, y, QImage(os.path.join(OUT, 'covers', it['base'] + '-tile.png')))
    p.setPen(QPen(QColor('#000'), 2)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(x, y, TILE_W, th, 4, 4)
    p.setPen(QColor('#333')); p.setFont(QFont('Noto Sans', 11))
    p.drawText(QRectF(x, y + th + 6, TILE_W, lab - 6), Qt.AlignHCenter | Qt.TextWordWrap, it['name'])
p.end()
sheet.save(os.path.join(OUT, 'tiles.png'))

cards = []
for it in items:
    if it.get('base'):
        b = it['base']
        cards.append('<figure><a href="covers/%s.png"><img src="covers/%s-tile.png" width="%d"></a>'
                     '<figcaption><b>%s</b><br>%s · %s<br><i>%s</i></figcaption></figure>'
                     % (b, b, TILE_W, html.escape(it['name']), it['mode'] + (' · %s, %s, %s' % (it['hand']['layout'], it['hand']['cloth'], it['hand']['style']) if it.get('hand') else ''),
                        html.escape(it['plate'] or 'no plate'), html.escape(it['note'])))
    else:
        cards.append('<figure><div class="fail">%s</div><figcaption><b>%s</b><br>%s</figcaption></figure>'
                     % (html.escape(str(it['state'])), html.escape(it['name']), html.escape(it['err'])))
open(os.path.join(OUT, 'index.html'), 'w').write(
    '<!doctype html><meta charset="utf-8"><title>Cover studio</title><style>body{font:14px system-ui;background:#f4f4f2;margin:24px}'
    'main{display:flex;flex-wrap:wrap;gap:28px}figure{margin:0;width:%dpx}img{border:2px solid #000;border-radius:4px;display:block}'
    '.fail{height:386px;border:2px dashed #999;display:grid;place-items:center}figcaption{margin-top:6px}</style>'
    '<h1>Cover studio · %s · %s</h1><main>%s</main>' % (TILE_W, a.model, a.effort, ''.join(cards)))

tin = sum(l.get('inp', 0) for l in log); tout = sum(l.get('outp', 0) for l in log)
summary = {'items': items, 'calls': len(log), 'input_tokens': tin, 'output_tokens': tout}
json.dump(summary, open(os.path.join(OUT, 'summary.json'), 'w'), indent=1)
print('done: %d/%d covers, %d calls, %d in / %d out tokens -> %s' % (len(ok), len(items), len(log), tin, tout, OUT))
