# No token yet: the welcome page, a wrong token, the right one, then offline and a revoked token.
until('app.loaded'); shot('w1-welcome.png')
js('welcomeField.input.text = "nope"'); tap_text('Save token'); shot('w2-bad-token.png')
assert js('app.token') == ''
js('welcomeField.input.text = "Bearer %s"' % TOKEN); tap_text('Save token')
until('!app.syncing && !!app.cur && !!app.cur.month'); assert js('app.planName') == 'Household', js('app.planName')
print('token file', repr(open('/home/root/.local/share/ynab/token').read()))
srv.kill(); srv.wait(); tap_text('Refresh'); until('!app.syncing', 50000); print('offline note:', js('app.note')); shot('w3-offline.png')
assert 'saved copy' in js('app.note') and js('app.rows.length') > 0
srv2 = subprocess.Popen([sys.executable, os.path.join(HERE, 'fake_ynab.py'), port, 'another-token-zzzzzzzzzzzzzzzzzzzzzz'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
atexit.register(srv2.kill); wait(700)
tap_text('Refresh'); until('!app.syncing'); print('revoked note:', js('app.note'))
assert 'token' in js('app.note')
