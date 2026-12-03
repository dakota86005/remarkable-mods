# Render Mock.qml screens offscreen at 1620x2160: python3 render.py outdir [screen ...]
import os, sys
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen'); os.environ['QT_QUICK_BACKEND'] = 'software'
os.environ['QML_XHR_ALLOW_FILE_READ'] = '1'
from PySide6.QtCore import QUrl, QTimer, QEventLoop
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickView
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.abspath(sys.argv[1]); os.makedirs(OUT, exist_ok=True)
SCREENS = sys.argv[2:] or ["home", "register", "concordance", "source", "cards", "contact", "head", "heads", "margin",
    "loose", "daybook", "desk", "almanac", "state-empty", "state-reading", "state-offline", "state-unread"]
app = QGuiApplication(sys.argv)
view = QQuickView(); view.resize(1620, 2160); errs = []
view.engine().warnings.connect(lambda ws: [errs.append(w.toString()) for w in ws])
view.setSource(QUrl.fromLocalFile(os.path.join(HERE, 'Mock.qml'))); view.show()
root = view.rootObject(); assert root, 'load failed'
def wait(ms):
    l = QEventLoop(); QTimer.singleShot(ms, l.quit); l.exec()
for i, s in enumerate(SCREENS):
    root.setProperty('screen', s); wait(600)
    view.grabWindow().save(os.path.join(OUT, f'{i+1:02d}-{s}.png')); print('shot', s)
print('\n'.join(errs[:30])); print('WARNINGS', len(errs))
