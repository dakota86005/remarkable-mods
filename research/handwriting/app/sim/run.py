"""Run the Ink app on a desktop against the real helper, the way AppLoad would on the tablet, and
save screenshots at the Paper Pro's 1620x2160.

    python3 run.py <ocohelper> <xochitl dir> <state dir> <out dir> [word]

<xochitl dir> is laid out like the tablet (make_xochitl.py builds one from the synthetic library).
A stand-in for AppLoad's QML type (net.asivery.AppLoad 1.0: applicationID, sendMessage, messageReceived)
starts the helper with a SOCK_SEQPACKET socket and relays messages, as the real AppLoad does.
Needs PySide6. Synthetic data only.
"""
import json, os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen'); os.environ['QT_QUICK_BACKEND'] = 'software'
from PySide6.QtCore import QObject, Property, Signal, Slot, QUrl, QTimer, QEventLoop, QMetaObject, Q_ARG, QPointF, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick import QQuickView

HERE = os.path.dirname(os.path.abspath(__file__))
helper, xochitl, state, out = map(os.path.abspath, sys.argv[1:5])
word = sys.argv[5] if len(sys.argv) > 5 else None
os.makedirs(out, exist_ok=True)

# The xochitl var-mutation guard: in-place changes to objects held in QML var properties are lost on
# the tablet's Qt (desktop Qt keeps them, so this harness could not catch it at run time).
ui = os.path.join(HERE, '..', 'ui')
bad = []
for f in os.listdir(ui):
    if f.endswith('.qml'):
        for n, line in enumerate(open(os.path.join(ui, f)), 1):
            if re.search(r'\bapp\.\w+(\[[^\]]+\]|\.\w+)\s*(=[^=]|\+=)|\bapp\.\w+\.(push|splice|pop|shift)\(|delete\s+app\.', line):
                bad.append(f'{f}:{n}: {line.strip()}')
if bad: sys.exit('var-mutation guard:\n' + '\n'.join(bad))

stage = tempfile.mkdtemp()
shutil.copytree(ui, os.path.join(stage, 'ui'))
shutil.copytree(os.path.join(HERE, '..', '..', 'mockups', 'fonts'), os.path.join(stage, 'ui', 'fonts'))
# Stand-ins for xochitl, so the probe and "turn to page N" can be exercised (INK_XOCHITL=none leaves them out):
# a Library singleton (com.remarkable + xofm.libs.library) whose entryForId knows every notebook unless told one is
# archived, and an item elsewhere in the window carrying a windowNavigator, as xochitl's home sidebar does.
XMODE = os.environ.get('INK_XOCHITL', 'tree')
fakes = os.path.join(stage, 'fakes')
if XMODE != 'none':
    os.makedirs(os.path.join(fakes, 'com', 'remarkable')); os.makedirs(os.path.join(fakes, 'xofm', 'libs', 'library'))
    open(os.path.join(fakes, 'com', 'remarkable', 'qmldir'), 'w').write('module com.remarkable\nStandIn 1.0 StandIn.qml\n')   # Qt skips a module with no types
    open(os.path.join(fakes, 'com', 'remarkable', 'StandIn.qml'), 'w').write('import QtQuick\nQtObject {}\n')
    open(os.path.join(fakes, 'xofm', 'libs', 'library', 'qmldir'), 'w').write('module xofm.libs.library\nsingleton Library 1.0 Library.qml\n')
    open(os.path.join(fakes, 'xofm', 'libs', 'library', 'Library.qml'), 'w').write(
        'pragma Singleton\nimport QtQuick\nQtObject {\n  property var archived: ({})\n'
        '  function archive(id, on) { var a = Object.assign({}, archived); if (on) a[id] = true; else delete a[id]; archived = a; }\n'
        '  function entryForId(id) { return id ? { archived: !!archived[id], visibleName: "Synthetic notebook" } : null; }\n}\n')
host = ['import QtQuick'] + (['import xofm.libs.library'] if XMODE != 'none' else []) + [
    'Item { id: host; width: 1620; height: 2160',
    '  property bool closed: false',
    '  Loader { id: l; objectName: "loader"; anchors.fill: parent; source: "ui/main.qml" }',
    '  Connections { target: l.item; ignoreUnknownSignals: true; function onClose() { host.closed = true; l.active = false; } }']
if XMODE != 'none':
    host += ['  QtObject { id: nav; objectName: "fakenav"; property string last: ""; function open(p, a) { last = p + " " + JSON.stringify(a); } }',
             '  Item { objectName: "sidebar"; visible: false; Item { property var windowNavigator: nav } }',
             '  Item { objectName: "libctl"; function archive(id, on) { Library.archive(id, on); } }']
open(os.path.join(stage, 'host.qml'), 'w').write('\n'.join(host + ['}']) + '\n')

class AppLoad(QObject):
    """Stand-in for AppLoad's frontend object: one backend per applicationID, started on first use."""
    messageReceived = Signal(int, str)
    _relay = Signal(int, str)
    def __init__(self, parent=None):
        super().__init__(parent); self._id = ''; self.conn = None; self.queue = []
        self._relay.connect(self.messageReceived, Qt.QueuedConnection)
    def getId(self): return self._id
    def setId(self, v):
        self._id = v; self.start()
    applicationID = Property(str, getId, setId)
    def start(self):
        d = tempfile.mkdtemp(); path = os.path.join(d, 'sock'); entry = os.path.join(d, 'entry'); os.symlink(helper, entry)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET); srv.bind(path); srv.listen(1)
        lexicon = os.path.join(HERE, '..', '..', 'linking', 'data', 'lexicon.txt')   # Claude's sample lexicon
        self.proc = subprocess.Popen([entry, path], env=dict(os.environ, OCO_XOCHITL=xochitl, OCO_STATE=state, OCO_LEXICON=lexicon))
        def run():
            self.conn, _ = srv.accept()
            while True:
                h = self.conn.recv(8)
                if len(h) < 8: break
                t, n = struct.unpack('ii', h); body = self.conn.recv(n).decode() if n else ''
                self._relay.emit(t, body)
        threading.Thread(target=run, daemon=True).start()
    @Slot(int, str)
    def sendMessage(self, t, s):
        if not self.conn: return                     # AppLoad drops messages before the backend connects
        b = s.encode(); self.conn.send(struct.pack('ii', t, len(b))); self.conn.send(b)

qmlRegisterType(AppLoad, 'net.asivery.AppLoad', 1, 0, 'AppLoad')
app = QGuiApplication(sys.argv)
view = QQuickView(); view.resize(1620, 2160); errs = []
if XMODE != 'none': view.engine().addImportPath(fakes)
view.engine().warnings.connect(lambda ws: [errs.append(w.toString()) for w in ws])
view.setSource(QUrl.fromLocalFile(os.path.join(stage, 'host.qml'))); view.show()

def wait(ms):
    l = QEventLoop(); QTimer.singleShot(ms, l.quit); l.exec()
# Ink 1.0 hides cf. slips and the Heads, Almanac and Catalog tabs. The research walkthrough turns them all on;
# INK_V1=1 runs Ink as it ships: four tabs, no slips, and the research sections skipped.
V1 = bool(os.environ.get('INK_V1'))
LINKING = not V1
def root():
    return view.rootObject().findChild(QObject, 'loader').property('item')
def settle(limit=8000):
    t0 = time.time()
    while time.time() - t0 < limit / 1000:
        wait(150); r = root()
        if r and bool(r.property('linking')) != LINKING: r.setProperty('linking', LINKING)
        if r and bool(r.property('research')) == V1: r.setProperty('research', not V1)
        if r and r.property('ready') and not r.property('busy'):
            strips = r.property('strips').toVariant() if hasattr(r.property('strips'), 'toVariant') else r.property('strips')
            rows = r.property('rows'); rows = rows.toVariant() if hasattr(rows, 'toVariant') else rows
            sheet = rows[:8] if rows else []
            if all(f"{x['page']}:{x['line']}" in (strips or {}) for x in sheet if 'page' in x): wait(300); return True
    return False
def shot(name):
    view.grabWindow().save(os.path.join(out, name)); print('shot', name)

t0 = time.time(); ok = settle(); print('first screen ready' if ok else 'timed out', round(time.time() - t0, 2), 's', root().property('screen'))
from PySide6.QtTest import QTest
from PySide6.QtQuick import QQuickItem
def items(it):
    for c in it.childItems():
        yield c; yield from items(c)
def go(name, arg):
    QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', name), Q_ARG('QVariant', arg)); settle(); wait(400)
def visible_texts(prefix):
    return [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText')
            and i.isVisible() and str(i.property('text')).startswith(prefix)]
def tap(item):
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint()); settle(); wait(400)
# INK_INDEX_ONLY=1 skips the cuttings walkthrough (for a library with no ink, to check the index's layout)
if not os.environ.get('INK_INDEX_ONLY'):
    QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'loose'), Q_ARG('QVariant', '')); settle()
    shot('01-loose-ends.png')
    QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'contents'), Q_ARG('QVariant', '')); settle(); shot('02-contents.png')

    # "Turn to page N" (needs the probe to find xochitl's Library and a window navigator; INK_XOCHITL=none has neither).
    # On the second sheet of Contents: an archived notebook only says so; a present one opens at the page and Ink
    # closes; reopened, Ink is back on the same screen and sheet. Real taps, no settle once Ink has closed.
    def click(item):
        QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
    def prop(o, name):
        v = o.property(name); return v.toVariant() if hasattr(v, 'toVariant') else v
    wait(300); print('probe', root().property('xochitlProbe'))
    if len(prop(root(), 'rows')) > 8: QMetaObject.invokeMethod(root(), 'turn', Q_ARG('QVariant', 1)); settle(); wait(300)
    labels = [i for i in items(view.rootObject()) if i.objectName() == 'pageLabel' and i.isVisible() and i.property('text')]
    live = [i for i in labels if i.property('live')]
    print('page labels', len(labels), 'live', len(live), '|', labels[0].property('text') if labels else None)
    shot('02b-turn-to-page.png')
    if live:
        host = view.rootObject(); nav = host.findChild(QObject, 'fakenav'); libctl = host.findChild(QObject, 'libctl')
        sheet = root().property('sheet'); row = prop(root(), 'rows')[sheet * 8]
        QMetaObject.invokeMethod(libctl, 'archive', Q_ARG('QVariant', row['doc']), Q_ARG('QVariant', True))
        click(live[0]); wait(600)
        print('archived ->', repr(root().property('note')), '| opened:', repr(nav.property('last')), '| closed:', host.property('closed'))
        QMetaObject.invokeMethod(libctl, 'archive', Q_ARG('QVariant', row['doc']), Q_ARG('QVariant', False))
        click(live[0]); wait(800)
        last = nav.property('last'); a = json.loads(last.split(' ', 1)[1]) if last else {}
        print('open ->', last.split(' ')[0] if last else None, '| doc ok:', a.get('documentId') == row['doc'], '| page', a.get('page'), 'for n', row['n'],
              '| closed:', host.property('closed'))
        host.findChild(QObject, 'loader').setProperty('active', True); settle(); wait(300)
        print('reopened ->', root().property('screen'), 'sheet', root().property('sheet'), '(was', sheet, ')')
    if os.environ.get('INK_OPEN_ONLY'):
        print('\n'.join(errs[:20])); print('WARNINGS', len(errs)); sys.exit(0)
    if not word:   # the first written word of the first loose end that has 5+ letters, as if tapped
        QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'loose'), Q_ARG('QVariant', '')); settle()
        r = root(); rows = r.property('rows'); rows = rows.toVariant() if hasattr(rows, 'toVariant') else rows
        strips = r.property('strips'); strips = strips.toVariant() if hasattr(strips, 'toVariant') else strips
        for x in rows:
            s = strips.get(f"{x['page']}:{x['line']}")
            for w in (s or {}).get('words', []):
                if len(w['n']) >= 5 and w['n'].isalpha(): word = w['n']; break
            if word: break
    QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'concordance'), Q_ARG('QVariant', word)); settle(); shot('03-concordance.png')
    print('word', word)

    # A real tap, through InkStrip's MouseArea: the longest other word in the first cutting of the concordance.
    strip = next(i for i in items(view.rootObject()) if i.objectName() == 'inkstrip' and i.property('bb'))
    data = strip.property('strip'); data = data.toVariant() if hasattr(data, 'toVariant') else data
    w = max((x for x in data['words'] if x['n'] != word and x['n'].isalpha()), key=lambda x: len(x['n']))
    k, ox, oy = strip.property('k'), strip.property('ox'), strip.property('oy')
    pt = strip.mapToScene(QPointF((w['bbox'][0] + w['bbox'][2]) / 2 * k + ox, (w['bbox'][1] + w['bbox'][3]) / 2 * k + oy))
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, pt.toPoint()); settle()
    r = root(); tapped = r.property('word')
    print('tap', w['text'], '->', r.property('screen'), tapped, 'ok' if tapped == w['n'] else 'MISMATCH')
    shot('04-after-tap.png')

    # The concept layer: a concordance whose word belongs to a lexicon concept shows "Also under …";
    # a real tap on that line opens the concept page.
    go('concordance', 'ketones')
    also = visible_texts('Also under')
    print('also', also[0].property('text') if also else None)
    shot('05-also-under.png')
    if also:
        tap(also[0]); c = root().property('concept'); c = c.toVariant() if hasattr(c, 'toVariant') else c
        print('concept page', root().property('screen'), c and c['name'], len(root().property('rows').toVariant() if hasattr(root().property('rows'), 'toVariant') else root().property('rows')), 'rows')
        shot('06-concept.png')
    if not LINKING:   # Ink 1.0: no slips anywhere, and no related() asked of the helper
        shown = 0
        for w in ['creosote', 'ocotillo', 'advent', 'lamps', 'parable', 'cloth', 'lipids', 'storm']:
            go('concordance', w); shown += len(visible_texts('cf. '))
        rel = root().property('related'); rel = rel.toVariant() if hasattr(rel, 'toVariant') else rel
        print('linking off: slips shown', shown, '; related asked', len(rel or {}))
        assert shown == 0 and not rel
    # a cf. slip: the first of these words whose cuttings carry one
    for w in ['creosote', 'ocotillo', 'advent', 'lamps', 'parable', 'cloth', 'lipids', 'storm']:
        go('concordance', w); slips = visible_texts('cf. ')
        if slips:
            print('slip', w, '->', slips[0].property('text')); shot('07-cf-slip.png')
            tap(slips[0]); rs = root().property('rows'); rs = rs.toVariant() if hasattr(rs, 'toVariant') else rs
            print('after slip', root().property('screen'), root().property('word'), [(r['title'], r['n'], r['line']) for r in rs]); shot('08-after-slip.png')
            # "Not related", then Undo: the helper keeps the mark in yours.db and related() skips the pair
            nr = visible_texts('<u>Not related')
            if nr:
                pa, pb = rs[0]['page'], rs[1]['page']
                def offered():
                    o = subprocess.run([helper, 'q', os.path.join(state, 'ocotillo.db'), 'related', pa, '3'], capture_output=True, text=True).stdout
                    return any(pb in l for l in o.splitlines())
                tap(nr[0]); print('not related ->', root().property('cfGone'), '; pair still offered:', offered())
                undo = visible_texts('Noted')
                if undo: tap(undo[0]); print('undo ->', root().property('cfGone'), '; pair offered again:', offered())
            break
    # The concept-explained two-lines view. No concept slip clears the threshold on the 28-page library, so this one
    # is built by hand from two real DKA rows (their forms "AG" and "ketosis"), to draw that branch: summary and washes.
    o = subprocess.run([helper, 'q', os.path.join(state, 'ocotillo.db'), 'concept', 'ketones'], capture_output=True, text=True).stdout.splitlines()
    rows = [json.loads(l) for l in o[1:]] if LINKING else []
    ra = next((r for r in rows if 'AG' in r['forms']), None); rb = next((r for r in rows if 'ketosis' in r['forms']), None)
    if ra and rb:
        slip = {'why': 'concept', 'name': 'diabetic ketoacidosis', 'concept': 'DKA', 'here': 'AG', 'there': 'ketosis',
                'page': rb['page'], 'line': rb['line'], 'n': rb['n'], 'title': rb['title'], 'doc': rb.get('doc', '')}
        here = {'page': ra['page'], 'line': ra['line'], 'n': ra['n'], 'title': ra['title'], 'doc': ra.get('doc', '')}
        QMetaObject.invokeMethod(root(), 'followSlip', Q_ARG('QVariant', slip), Q_ARG('QVariant', here)); settle(); wait(400)
        washed = [len(i.property('wash').toVariant() if hasattr(i.property('wash'), 'toVariant') else i.property('wash'))
                  for i in items(view.rootObject()) if i.objectName() == 'inkstrip' and i.isVisible() and i.property('strip')]
        print('concept cf ->', root().property('screen'), root().property('word'), '| washes per line', washed)
        shot('08b-concept-cf.png')
    # Errata: words the reader may have misread, from the Errata tab (a real tap on the pill)
    QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'loose'), Q_ARG('QVariant', '')); settle()
    pill = [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText') and i.property('text') == 'Errata']
    tap(pill[0].parentItem())
    rows = root().property('rows'); rows = rows.toVariant() if hasattr(rows, 'toVariant') else rows
    print('errata', root().property('screen'), [(r['read'], r['suggest']) for r in rows])
    foot = visible_texts('Cut from your pages')
    print('footer', foot[0].property('text') if foot else None)
    shot('09-errata.png')

# The Register: the Index tab (a real tap on the pill), every letter and sheet checked for overflow,
# a real tap on a letter of the thumb index, then on entries of each kind.
def var(name):
    v = root().property(name); return v.toVariant() if hasattr(v, 'toVariant') else v
pill = [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText') and i.property('text') == 'Index']
tap(pill[0].parentItem()); wait(300)
head = var('regHead'); print('index', root().property('screen'), head and head['entries'], 'entries', head and ''.join(head['letters']))
shot('10-index.png')
cols = lambda: [i for i in items(view.rootObject()) if i.objectName().startswith('regcol')]
worst, over, sheets = 0, [], 0
for L in head['letters']:
    QMetaObject.invokeMethod(root(), 'loadIndex', Q_ARG('QVariant', L), Q_ARG('QVariant', False)); settle(); wait(200)
    for k in range(len(var('regSheets'))):
        root().setProperty('indexSheet', k); wait(120); sheets += 1
        for c in cols():
            h = c.property('height'); worst = max(worst, h)
            if h > root().property('colCap') + 60: over.append((L, k, c.objectName(), round(h)))
print('sheets', sheets, 'tallest column', round(worst), 'of', root().property('colCap'), 'overflow', over or 'none')
tabs = [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText') and i.property('text') == 'M' and i.isVisible()]
if tabs: tap(tabs[0].parentItem()); print('letter tap ->', root().property('letter'), len(var('entries')), 'entries'); shot('11-index-letter.png')
QMetaObject.invokeMethod(root(), 'loadIndex', Q_ARG('QVariant', 'A'), Q_ARG('QVariant', False)); settle(); wait(200)
def tap_entry(kind):
    for L in var('regHead')['letters']:
        QMetaObject.invokeMethod(root(), 'loadIndex', Q_ARG('QVariant', L), Q_ARG('QVariant', False)); settle(); wait(150)
        es = var('entries'); sh = var('regSheets')
        for k, (a, m, b) in enumerate(sh):
            for e in es[a:b]:
                if e['kind'] != kind: continue
                root().setProperty('indexSheet', k); wait(150)
                t = [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText') and i.isVisible()
                     and str(i.property('text')).startswith(e['term'].replace('&', '&amp;') + ',')]
                if t: tap(t[0]); return e
    return None
for kind, name in (('word', None), ('see', None), ('heading', None), ('pair', '12-index-pair.png')):
    QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'index'), Q_ARG('QVariant', '')); settle()
    e = tap_entry(kind)
    print('tap', kind, e and e['term'], '->', root().property('screen'), root().property('word'), len(var('rows')), 'rows')
    if name: shot(name)
# a real tap on a name in a "see also" line: one that names a concept, one that names a word
def tap_also(prefix):
    for L in var('regHead')['letters']:
        QMetaObject.invokeMethod(root(), 'loadIndex', Q_ARG('QVariant', L), Q_ARG('QVariant', False)); settle(); wait(150)
        es = var('entries'); sh = var('regSheets')
        for k, (a, m, b) in enumerate(sh):
            for e in es[a:b]:
                for nm, ref in zip(e.get('also', []), e.get('ak', [])):
                    if not ref.startswith(prefix): continue
                    root().setProperty('indexSheet', k); wait(150)
                    t = [i for i in items(view.rootObject()) if i.objectName() == 'alsoName' and i.isVisible()
                         and str(i.property('text')).rstrip(',') == nm]
                    if t: tap(t[0]); return e['term'], nm, ref
    return None
for prefix in ('c:', 'w:'):
    QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'index'), Q_ARG('QVariant', '')); settle()
    got = tap_also(prefix); c = var('concept')
    print('see also', got, '->', root().property('screen'), root().property('word'), c and c.get('name'), len(var('rows')), 'rows')
QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'index'), Q_ARG('QVariant', '')); settle()
print('back to index at', root().property('letter'), root().property('indexSheet'))

# Ink 1.0: exactly four tabs
pills = [i.property('text') for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText')
         and i.isVisible() and i.parentItem() and i.parentItem().metaObject().className().startswith('QQuickRectangle') and i.property('text') in ('Index', 'Loose ends', 'Contents', 'Heads', 'Almanac', 'Errata', 'Catalog')]
print('tabs', pills)
if V1: assert pills == ['Index', 'Loose ends', 'Contents', 'Errata'], pills
if not V1:
    # The catalog: a real tap on its pill, every sheet of cards checked for clipped notes, then real taps on a
    # subject, a contents heading and a "see also" notebook.
    def named(n): return [i for i in items(view.rootObject()) if i.objectName() == n and i.isVisible()]
    pill = [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText') and i.property('text') == 'Catalog']
    tap(pill[0].parentItem()); wait(300)
    cards = var('cards'); print('catalog', root().property('screen'), len(cards), 'cards,', sum(1 for c in cards if c['d'] < 0), 'not read at all')
    shot('13-catalog.png')
    clipped = []
    for k in range((len(cards) + 5) // 6):
        root().setProperty('catSheet', k); wait(150)
        if k == 1: shot('13b-catalog-sheet2.png')
        for part in ('cardContents', 'cardAlso', 'cardTracings'):
            for it in named(part):
                if it.property('need') > it.property('height') + 1: clipped.append((k, part, round(it.property('need'))))
    print('card sheets', (len(cards) + 5) // 6, 'clipped', clipped or 'none')
    root().setProperty('catSheet', 0); wait(150)
    for part, what in (('cardSubj', 'subject'), ('cardHead', 'heading'), ('cardSee', 'see also')):
        QMetaObject.invokeMethod(root(), 'show', Q_ARG('QVariant', 'catalog'), Q_ARG('QVariant', '')); settle(); wait(200)
        t = named(part)
        if not t: print('card', what, 'none on this sheet'); continue
        label = t[0].property('text'); tap(t[0]); c = var('concept')
        print('card', what, label, '->', root().property('screen'), root().property('word'), c and c.get('name'), len(var('rows')), 'rows',
              'sheet', root().property('catSheet'), 'mark', root().property('catMark'))
        if part == 'cardHead': shot('14-card-heading.png')
    # Heads: a real tap on its pill; every tick of every head must land on its strip; then a real tap on the first
    # head opens every line on it, which must come oldest first, each dated.
    root().setProperty('today', 20790)   # Dec 3, 2026: the synthetic library's first page is from Nov 30, 2025
    pill = [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText') and i.property('text') == 'Heads']
    tap(pill[0].parentItem()); wait(600)
    heads = var('rows'); hh = var('headsHead')
    print('heads', root().property('screen'), len(heads), 'heads |', ', '.join(f"{h['term']} {h['days']}d" for h in heads[:6]))
    shot('15-heads.png')
    off = [(h['term'], d) for h in heads for d in h['when'] if not (hh['from'] <= d <= hh['to'])]
    ticks = [i for i in items(view.rootObject()) if i.isVisible() and i.metaObject().className().startswith('QQuickRectangle')
             and i.parentItem() and i.parentItem().property('a') is not None and i.property('width') == 3]
    outside = [round(t.property('x')) for t in ticks if not (-2 <= t.property('x') <= t.parentItem().property('width'))]
    print('ticks drawn', len(ticks), 'of', sum(len(h['when']) for h in heads[:8]), '| off scale', off or 'none', '| outside strip', outside or 'none')
    ec = named('echoCaption'); es = named('echoStrip'); ed = es and es[0].property('strip')
    ed = ed.toVariant() if hasattr(ed, 'toVariant') else ed
    print('echo', ec[0].property('text') if ec else None, '| its ink drawn:', bool(ed and ed.get('strokes')), '| bottom', round(ec[0].parentItem().property('y') + ec[0].parentItem().property('height')) if ec else None)
    rows = named('headTerm')
    if rows:
        label = rows[0].property('text'); tap(rows[0].parentItem())
        rs = var('rows'); ts = [r.get('t') for r in rs]
        print('head', label, '->', root().property('screen'), root().property('word'), len(rs), 'rows | oldest first:', ts == sorted(ts),
              '| summary:', visible_texts('Written on')[0].property('text') if visible_texts('Written on') else None)
        shot('16-head.png')
        back = visible_texts('‹')
        if back: tap(back[0]); print('back ->', root().property('screen'), len(var('rows')), 'heads')
    # The Almanac: a real tap on its pill; twelve months with their subjects; a real tap on a subject, back,
    # then the year turned back by a real tap on the turner.
    pill = [i for i in items(view.rootObject()) if i.metaObject().className().startswith('QQuickText') and i.property('text') == 'Almanac']
    tap(pill[0].parentItem()); wait(300)
    al = var('almanac'); ms = var('months')
    print('almanac', root().property('screen'), al and al['year'], al and al['pages'], 'pages |', len(named('almMonth')), 'months drawn,',
          sum(1 for m in ms if m['subjects']), 'with subjects')
    shot('17-almanac.png')
    subj = named('almSubject')
    if subj:
        label = subj[0].property('text'); tap(subj[0]); c = var('concept')
        print('almanac subject', label, '->', root().property('screen'), root().property('word'), c and c.get('name'), len(var('rows')), 'rows')
        back = visible_texts('‹')
        if back: tap(back[0]); print('back ->', root().property('screen'), var('almanac')['year'])
    prev = [i for i in visible_texts('‹') if i.parentItem() and i.parentItem().property('ys') is not None]
    if prev:
        tap(prev[0]); al = var('almanac'); print('year back ->', al['year'], al['pages'], 'pages', sum(1 for m in var('months') if m['pages']), 'months written')
        shot('17b-almanac-earlier.png')
print('\n'.join(errs[:20])); print('WARNINGS', len(errs))
