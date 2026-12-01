# Offline: a change made with no connection waits in the outbox, survives a restart file, and goes once YNAB is back.
until('app.loaded && !app.syncing && !!app.cur && !!app.cur.month')
srv.kill(); srv.wait(); wait(300)
tap_text('Cover it →'); wait(300)
def tap_prefix(pre):
    stack=[root]
    while stack:
        it=stack.pop(0); t=it.property('text')
        if isinstance(t,str) and t.startswith(pre) and it.isVisible() and it.property('font') is not None:
            p=it.mapToScene(it.boundingRect().center()); tap(p.x(),p.y()); return t
        stack.extend(it.childItems())
tap_prefix('Cover $'); wait(3000)
print('outbox', js('app.outbox.length'), 'note', repr(js('app.note')))
import glob; print('saved', [open(f).read()[:160] for f in sorted(glob.glob('/home/root/.local/share/ynab/outbox.*.json'))])
shot('01-offline.png')
js('app.openSheet({kind:"settings"})'); shot('02-settings-waiting.png'); js('app.closeSheet()')
import subprocess as sp
srv = sp.Popen([sys.executable, os.path.join(HERE, 'fake_ynab.py'), port, TOKEN], stdout=sp.DEVNULL, stderr=sp.DEVNULL); atexit.register(srv.kill); wait(800)
js('app.sync()'); until('app.outbox.length === 0 && !app.syncing', 10000)
print('after', js('app.outbox.length'), repr(js('app.note')), js('JSON.stringify(app.monthData.categories.filter(function(c){return c.name==="Phone"}).map(function(c){return [c.budgeted,c.balance]}))'))
shot('03-back-online.png')
