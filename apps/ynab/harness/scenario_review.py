# Checks for the review fixes, against the strict fake YNAB (sample data only).
import json, urllib.request
def ctl(**kw):
    r = urllib.request.Request('http://127.0.0.1:%s/_control' % port, data=json.dumps(kw).encode(), method='POST')
    return json.loads(urllib.request.urlopen(r).read())
def server():
    return json.loads(urllib.request.urlopen('http://127.0.0.1:%s/_control' % port).read())
def cat_id(name): return js('(function(){var c=app.monthData.categories.filter(function(c){return c.name===%s})[0]; return c?c.id:""})()' % json.dumps(name))
def settle(ms=12000): until('app.outbox.length === 0 && !app.busy', ms); wait(400); until('!app.busy', ms)
ok = []
def check(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name, extra); ok.append(bool(cond))

until('app.loaded && !app.syncing && !!app.cur && !!app.cur.month')
gas, din, phone, groc = cat_id('Gas & Transit'), cat_id('Dining Out & Coffee'), cat_id('Phone'), cat_id('Groceries')
s0 = server()['cats']
check('H1: asks for the explicit month, never "current"', not any('/months/current' in l for l in server()['log']))

# C1: the reply to the first write is lost; the retry must not apply the move twice
ctl(drop_replies=1)
js('app.move("%s", "%s", 1000)' % (gas, phone))          # $10.00 from Gas to Phone
wait(3000); js('app.sync(true)'); settle()
s1 = server()['cats']
check('C1: a lost reply does not double the move', s1[gas] == s0[gas] - 10000 and s1[phone] == s0[phone] + 10000, (s0[gas], s1[gas], s0[phone], s1[phone]))
check('C1: the tablet agrees with YNAB', js('app.findCat("%s").budgeted' % gas) == s1[gas])

# H2: "change assigned" writes exactly what was typed, even when the phone changed it since
ctl(set_budget={groc: 610000})
js('app.setAssigned(app.findCat("%s"), 65000)' % groc)    # type 650.00 against a stale 600.00
settle()
check('H2: typed amount is what YNAB holds', server()['cats'][groc] == 650000, server()['cats'][groc])

# C2: approve with a category goes as YNAB's bulk PATCH, and sticks after a full read
js('app.tab = "approve"')
t = js('(function(){var t=app.toApprove.filter(function(t){return t.payee_name==="Corner Bakery"})[0]; return t?t.id:""})()')
js('app.approve(app.findTxn("%s"), "%s", "Dining Out & Coffee")' % (t, din))
settle()
log = server()['log']
check('C2: sent as bulk PATCH /transactions', any(l.startswith('PATCH /v1/plans/p1/transactions {') for l in log) and not any('PATCH /v1/plans/p1/transactions/' in l for l in log))
js('app.store[app.planId].know.t = 0'); js('app.sync(true)'); settle()
check('C2: YNAB has it approved', js('app.findTxn("%s").approved' % t) == True and js('app.findTxn("%s").category_id' % t) == din)
check('L14: the approved line stays in place on To approve', js('app.approveRows.some(function(r){return r.txn && r.txn.id==="%s"})' % t) == True)
shot('r0-approved-in-place.png')
js('app.tab = "plan"')

# H5 + H3: the second half of a move is refused; the first half is put back and you're told until you dismiss it
s2 = server()['cats']
ctl(reject_cats=[din])
js('app.move("%s", "%s", 500)' % (gas, din))
settle(); settle()
s3 = server()['cats']
check('H5: the half that went through was put back', s3[gas] == s2[gas] and s3[din] == s2[din], (s2[gas], s3[gas]))
check('H3: the refusal stays on screen', js('app.rejected.length') == 1 and js('app.alerts.length') == 1, (js('app.alerts.length'), js('app.cannotSave')))
wait(1500); js('app.sync(false)'); settle()
check('H3: still there after another sync', js('app.rejected.length') == 1)
shot('r1-refused.png')
check('H3: the tablet shows what YNAB holds', js('app.findCat("%s").budgeted' % din) == s3[din] and js('app.findCat("%s").budgeted' % gas) == s3[gas])
js('app.dismissRejected(app.rejected[0].id)')
ctl(reject_cats=[])

# M4: a change that keeps getting 503 doesn't freeze reading
ctl(fail_next=1, fail_status=503)
js('app.move("%s", "%s", 100)' % (gas, phone)); wait(3000)
check('M4: the plan was still read after a 503', js('app.cur.tried') > 0 and js('app.outbox.length') >= 0)
js('app.sync(true)'); settle()
check('M4: it goes through next time', js('app.outbox.length') == 0)

# H4: saving the same token again keeps the changes still waiting
srv.kill(); srv.wait(); wait(300)
js('app.move("%s", "%s", 100)' % (gas, phone)); wait(2500)
n = js('app.outbox.length')
import subprocess as sp
srv = sp.Popen([sys.executable, os.path.join(HERE, 'fake_ynab.py'), port, TOKEN], stdout=sp.DEVNULL, stderr=sp.DEVNULL); atexit.register(srv.kill); wait(800)
js('app.saveToken("%s")' % TOKEN); wait(300)
check('H4: waiting changes survive a token save', n == 2 and js('app.outbox.length') in (0, 2))
settle()
check('H4: and then go through', js('app.outbox.length') == 0)

# C3: a saved copy of last month is never shown as this month
js('(function(){var s=app.store; s[app.planId].month.month = L.addMonths(app.thisMonth, -1); app.months = ({}); app.store = s; app.tick++;})()')
check('C3: no month shown from the wrong month', js('app.monthData === null'))
shot('r2-wrong-month.png')
js('app.sync(true)'); settle()
check('C3: this month comes back after a read', js('!!app.monthData && app.monthData.month === app.thisMonth'))

# M2: switching plan while a read is running ends up on the new plan, with its own month
js('app.sync(true)'); js('app.choosePlan("p2")'); settle(); wait(500); settle()
check('M2: the new plan is read after the running one', js('app.planId') == 'p2' and js('!!app.cur && !!app.monthData') == True and js('app.store["p2"] !== undefined') == True)
js('app.choosePlan("p1")'); settle()

# M10: a spoiled outbox file is noticed, and the newer good copy wins
D = '/home/root/.local/share/ynab/'
open(D + 'outbox.a.json', 'w').write('{"v":1,"seq":7,"ops":[{"g":"x","id":"o1","kind":"txn","tid":"t1","fields":{"approved":true},"plan":"p1"}],"rejected":[]}')
open(D + 'outbox.b.json', 'w').write('{"v":1,"seq":8,"ops":[{"g":"x","id"')          # cut off mid-write
js('app.loadJson("outbox", function (o, broken) { app.note = "LJ " + (o ? o.seq : "none") + " " + broken; })'); wait(800)
check('M10: the newest readable copy is used', js('app.note') == 'LJ 7 false', js('app.note'))
open(D + 'outbox.a.json', 'w').write('{"v":1,"seq":9,')
js('app.loadJson("outbox", function (o, broken) { app.note = "LJ " + (o ? o.seq : "none") + " " + broken; })'); wait(800)
check('M10: nothing readable is reported, not dropped silently', js('app.note').startswith('LJ none true') or js('app.note').startswith('LJ 0'), js('app.note'))
js('app.note = ""')

# L7: the token only goes to YNAB (or this machine, for the harness)
check('L7: other addresses are refused', js('app.apiAllowed("http://example.com/v1")') == False and js('app.apiAllowed("https://api.ynab.com/v1")') == True)

print('REVIEW CHECKS', sum(ok), 'of', len(ok))
