# 1.4.1 bug sweep: the fixes, against the fake YNAB (made-up sample data only).
import json, socket, threading, urllib.request
def ctl(**kw):
    r = urllib.request.Request('http://127.0.0.1:%s/_control' % port, data=json.dumps(kw).encode(), method='POST')
    return json.loads(urllib.request.urlopen(r).read())
def server():
    return json.loads(urllib.request.urlopen('http://127.0.0.1:%s/_control' % port).read())
def cat_id(name): return js('(function(){var c=app.monthData.categories.filter(function(c){return c.name===%s})[0]; return c?c.id:""})()' % json.dumps(name))
def settle(ms=15000): until('app.outbox.length === 0 && !app.busy', ms); wait(400); until('!app.busy', ms)
ok = []
def check(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name, extra); ok.append(bool(cond))

until('app.loaded && !app.syncing && !!app.cur && !!app.cur.month')
gas, phone, health = cat_id('Gas & Transit'), cat_id('Phone'), cat_id('Health')

# two waiting moves out of the same category both show (each change is applied once, not only the first)
ctl(fail_next=40, fail_status=503)
b0 = js('app.findCat("%s").budgeted' % gas)
js('app.move("%s", "%s", 1000)' % (gas, phone)); wait(400)
js('app.move("%s", "%s", 500)' % (gas, health)); wait(400)
check('two waiting moves from one category both show', js('app.findCat("%s").budgeted' % gas) == b0 - 15000, (b0, js('app.findCat("%s").budgeted' % gas)))
js('app.rebase(app.planId)'); js('app.rebase(app.planId)'); js('app.tick++')
check('and still once each after rebasing', js('app.findCat("%s").budgeted' % gas) == b0 - 15000)
ctl(fail_next=0); js('app.sync(true)'); settle()
check('YNAB has both, and the tablet agrees', server()['cats'][gas] == b0 - 15000 and js('app.findCat("%s").budgeted' % gas) == b0 - 15000)

# one bad line in a bulk edit: the lines go one at a time, the good one lands, the bad one is refused, no loop
ctl(fail_next=40, fail_status=503)
shell = js('app.cur.txns.filter(function(t){return t.payee_name==="Shell" && t.id.charAt(0)==="t"})[0].id')
js('app.editTxn(app.findTxn("%s"), { memo: "sweep" }, "a memo")' % shell); wait(300)
js('app.queue([{ kind: "txn", tid: "t-missing", fields: { memo: "x" } }], "a memo on a lost one")'); wait(300)
n0 = len(server()['log'])
ctl(fail_next=0); js('app.sync(true)'); settle()
sv = server(); patches = [l for l in sv['log'][n0:] if l.startswith('PATCH') and '/transactions' in l]
check('bulk: the good line lands', next(t for t in sv['tx'] if t['id'] == shell)['memo'] == 'sweep')
check('bulk: the bad one is refused once, nothing left waiting', js('app.outbox.length') == 0 and js('app.rejected.length') == 1, js('JSON.stringify(app.rejected)'))
check('bulk: a handful of requests, not a loop', len(patches) <= 4, len(patches))
js('app.dismissRejected(app.rejected[0].id)')

# a repeat entered for a day last month schedules its next one after today (YNAB takes only future dates)
past = js('L.addDays(app.isoToday(), -40)')
js('app.addEntry({ acct: "a1", acctName: "Checking", payee: "Sweep Gym", cat: "%s", catName: "Health", date: "%s", freq: "monthly", cents: 2500, inflow: false })' % (health, past))
settle()
sv = server(); gym = [x for x in sv['sched'] if x.get('payee_name') == 'Sweep Gym']
check('repeat from the past: one schedule, dated after today', len(gym) == 1 and gym[0]['date_next'] > js('app.isoToday()'), [x['date_next'] for x in gym])
check('repeat from the past: the transaction itself on its day', any(t['payee_name'] == 'Sweep Gym' and t['date'] == past for t in sv['tx']))
check('nothing refused', js('app.rejected.length') == 0, js('JSON.stringify(app.rejected)'))

# months asked for while one is being read: the last one asked for is read
m1, m2 = js('L.addMonths(app.thisMonth, -2)'), js('L.addMonths(app.thisMonth, -3)')
js('app.showMonth("%s"); app.showMonth("%s")' % (m1, m2)); wait(2500); until('!app.loadingMonth')
check('the month shown is the one read', js('app.month') == m2 and js('!!app.monthFor(app.month)'))
js('app.showMonth(app.thisMonth)'); until('!app.loadingMonth')

# a request that never answers is ended by the watchdog exactly once
hang = socket.socket(); hang.bind(('127.0.0.1', 0)); hang.listen(5); held = []
threading.Thread(target=lambda: [held.append(hang.accept()) for _ in range(3)], daemon=True).start()
real = js('app.apiBase')
js('app.apiBase = "http://127.0.0.1:%d/v1"; app.note = ""' % hang.getsockname()[1])
js('app.call("GET", "/nothing", null, function (st) { app.note = app.note === "" ? "hung " + st + " 1" : "hung again"; })')
js('app.apiBase = %s' % json.dumps(real))
wait(300); js('app.inflight.forEach(function (e) { e.at = 0; })'); wait(6000)
note1 = js('app.note'); wait(5500)
check('watchdog: the hung request ends, once', note1 == 'hung 0 1' and js('app.note') == 'hung 0 1' and js('app.inflight.length') == 0, (note1, js('app.note')))
hang.close()

# captions.json, however it was written: never a warning, only real words shown
import os
os.makedirs(os.path.join(DATA, 'plates'), exist_ok=True)
cap = os.path.join(DATA, 'plates', 'captions.json')
mm = js('app.thisMonth.slice(5,7)')
for bad in ['null', '[1,2]', '"words"', '{"%s": 7}' % mm, '{nope']:
    open(cap, 'w').write(bad); js('app.readCaptions()'); wait(200)
    check('captions %s: nothing shown' % bad, js('JSON.stringify(app.captions)') == '{}', js('JSON.stringify(app.captions)'))
open(cap, 'w').write(json.dumps({str(int(mm)): 'Unpadded month'})); js('app.readCaptions()'); wait(200)
check('captions: "1".."12" work as well as "01"', js('app.captions["%s"]' % mm) == 'Unpadded month')

# an older line read for the six-month register can be found and changed like any other
js('app.loadOlder("a1")'); until('!app.loadingOlder')
old = js('(function(){var l=(app.older.a1||[]).filter(function(t){return t.date < app.cur.since}); return l.length ? l[0].id : ""})()')
check('six-month lines are found for editing', not old or js('!!app.findTxn("%s")' % old), old)
# a move that has learned its target, re-applied over a copy that already shows a later move from the same category
ctl(fail_next=40, fail_status=503)
b1 = js('app.findCat("%s").budgeted' % gas)
js('app.move("%s", "%s", 1000)' % (gas, phone)); wait(400)
js('app.move("%s", "%s", 500)' % (gas, health)); wait(400)
js('(function(){var o=app.outbox[0]; app.patchOps([o.id], function(y){ y.base=%d; y.target=%d+o.delta; });})()' % (b1, b1))
js('app.rebase(app.planId); app.tick++')
check('a target re-applied keeps the later move', js('app.findCat("%s").budgeted' % gas) == b1 - 15000, js('app.findCat("%s").budgeted' % gas))
ctl(fail_next=0); js('app.sync(true)'); settle()
check('and YNAB ends with both', server()['cats'][gas] == b1 - 15000)
print('RESULT %d/%d' % (sum(ok), len(ok)))
