# Offscreen harness for the YNAB app: a fake api.ynab.com (fake_ynab.py, sample data), the real
# ui/main.qml at 1620x2160, and a scenario script that taps and takes screenshots.
#   python3 harness/run.py <scenario.py> <outdir> [--no-token]
# The app keeps its files in /home/root/.local/share/ynab/, so run this in a throwaway container.
import os, sys, subprocess, time, json, shutil
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['QT_QUICK_BACKEND'] = 'software'
os.environ['QML_XHR_ALLOW_FILE_READ'] = '1'; os.environ['QML_XHR_ALLOW_FILE_WRITE'] = '1'
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.dirname(HERE)
OUT = os.path.abspath(sys.argv[2]); os.makedirs(OUT, exist_ok=True)
DATA = '/home/root/.local/share/ynab'
TOKEN = 'sample-token-0123456789abcdef0123456789'
port = str(8900 + os.getpid() % 90)
shutil.rmtree(DATA, ignore_errors=True); os.makedirs(DATA)
json.dump({'v': 1, 'api': 'http://127.0.0.1:%s/v1' % port, 'cover': os.environ.get('YNAB_COVER', 'never')}, open(os.path.join(DATA, 'settings.json'), 'w'))
open(os.path.join(DATA, 'token'), 'w').write('' if '--no-token' in sys.argv else TOKEN + '\n')
from PySide6.QtCore import QUrl, QTimer, QEventLoop, Qt, QPoint
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtTest import QTest
app = QGuiApplication(sys.argv)
srv = subprocess.Popen([sys.executable, os.path.join(HERE, 'fake_ynab.py'), port, TOKEN], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
import atexit; atexit.register(srv.kill)
time.sleep(0.6)
view = QQuickView(); view.setResizeMode(QQuickView.SizeRootObjectToView); view.resize(1620, 2160)
errs = []
view.engine().warnings.connect(lambda ws: [errs.append(w.toString()) or print('QMLWARN', w.toString()) for w in ws])
if os.environ.get('YNAB_RCC'):
    from PySide6.QtCore import QResource
    assert QResource.registerResource(os.environ['YNAB_RCC'], '/ynab')
    view.setSource(QUrl('qrc:/ynab/ui/main.qml'))
else:
    view.setSource(QUrl.fromLocalFile(os.path.join(APP, 'ui/main.qml')))
view.show()
root = view.rootObject()
assert root is not None, 'QML failed to load'
def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
def js(expr):
    from PySide6.QtQml import QQmlExpression, QQmlEngine
    e = QQmlExpression(QQmlEngine.contextForObject(root), root, expr); v = e.evaluate()
    if e.hasError(): print('JSERR', e.error().toString())
    return v[0] if isinstance(v, tuple) else v
def until(expr, ms=15000):
    t = time.time()
    while time.time() - t < ms / 1000:
        if js(expr): return True
        wait(100)
    print('TIMEOUT waiting for', expr); return False
def shot(name):
    wait(300); p = os.path.join(OUT, name); view.grabWindow().save(p); print('shot', p)
def tap(x, y):
    QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(int(x), int(y))); wait(200)
def find_text(t, nth=0):
    stack = [root]; hits = []
    while stack:
        it = stack.pop(0)
        if it.property('text') == t and it.isVisible() and it.property('font') is not None:
            p = it.mapToScene(it.boundingRect().center()); hits.append((p.x(), p.y()))
        stack.extend(it.childItems())
    return hits[nth] if len(hits) > nth else None
def tap_text(t, nth=0):
    p = find_text(t, nth)
    if not p: print('NOT FOUND', t); return False
    tap(*p); return True
try:
    exec(open(sys.argv[1]).read())
finally:
    print('WARNINGS', len(errs))
    srv.kill()
