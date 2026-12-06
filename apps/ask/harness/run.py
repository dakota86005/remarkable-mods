# Offscreen harness for the Ask app: a fake Paper Notes server and the real ui/main.qml at
# 1620x2160. Writes screenshots of each state.   python3 harness/run.py <outdir> [--no-config]
# The app reads /home/root/.local/share/paper-notes/config, so run this in a throwaway container.
import os, sys, json, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ['QT_QUICK_BACKEND'] = 'software'
os.environ['QML_XHR_ALLOW_FILE_READ'] = '1'
HERE = os.path.dirname(os.path.abspath(__file__)); APP = os.path.dirname(HERE)
OUT = os.path.abspath(sys.argv[1]); os.makedirs(OUT, exist_ok=True)
KEY = 'k' * 48
ANSWER = ("The AAFP update recommends screening adults with the PHQ-9 and treats a score of 10 or more "
          "as suggesting major depression [AAFP Depression screening update p. 2]. You highlighted that cutoff, "
          "and wrote beside it: \"ask Dr. Lee re: PHQ-9 cutoff\" [AAFP Depression screening update p. 2].\n\n"
          "- Rescreen after any change in treatment [p. 4]\n- Use the PHQ-2 first in busy clinics [p. 3]")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get('content-length') or 0); body = json.loads(self.rfile.read(n) or b'{}')
        if self.headers.get('authorization') != 'Bearer ' + KEY:
            self.send_response(401); self.end_headers(); self.wfile.write(b'{"error":"unauthorized"}'); return
        time.sleep(float(os.environ.get('ASK_DELAY', '1.5')))
        out = {'answer': ANSWER, 'sources': [{'document': 'Articles/AAFP Depression screening update', 'from': 1, 'to': 4},
                                             {'document': 'Work/Rotations/Ward notes', 'from': None, 'to': None}]}
        data = json.dumps(out).encode()
        self.send_response(200); self.send_header('content-type', 'application/json'); self.end_headers(); self.wfile.write(data)

srv = ThreadingHTTPServer(('127.0.0.1', 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
CFG = '/home/root/.local/share/paper-notes'; os.makedirs(CFG, exist_ok=True)
if '--no-config' in sys.argv:
    try: os.remove(CFG + '/config')
    except FileNotFoundError: pass
else:
    open(CFG + '/config', 'w').write('URL=http://127.0.0.1:%d/\nKEY=%s\n' % (srv.server_port, KEY))

from PySide6.QtCore import QUrl, QTimer, QEventLoop
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
from PySide6.QtQml import QQmlExpression, QQmlEngine
app = QGuiApplication(sys.argv)
view = QQuickView(); view.setResizeMode(QQuickView.SizeRootObjectToView); view.resize(1620, 2160)
errs = []
view.engine().warnings.connect(lambda ws: [errs.append(w.toString()) or print('QMLWARN', w.toString()) for w in ws])
view.setSource(QUrl.fromLocalFile(os.path.join(APP, 'ui/main.qml'))); view.show()
root = view.rootObject(); assert root is not None, 'QML failed to load'
def wait(ms):
    loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()
def js(expr):
    e = QQmlExpression(QQmlEngine.contextForObject(root), root, expr); v = e.evaluate()
    if e.hasError(): print('JSERR', e.error().toString())
    return v[0] if isinstance(v, tuple) else v
def shot(name):
    wait(400); p = os.path.join(OUT, name); view.grabWindow().save(p); print('shot', p)
def until(expr, ms=10000):
    t = time.time()
    while time.time() - t < ms / 1000:
        if js(expr): return True
        wait(100)
    print('TIMEOUT', expr); return False

until('app.loaded'); shot('1-idle.png')
js('app.ask("What PHQ-9 cutoff did the AAFP article use?")'); wait(300); js('app.waited = 35'); shot('2-asking.png')
until('app.phase === "answer"' if '--no-config' not in sys.argv else 'app.phase === "error"'); shot('3-answer.png')
js('app.reset()'); shot('4-idle-with-recent.png')
print('QML warnings:', len(errs))
