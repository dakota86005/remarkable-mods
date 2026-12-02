# YNAB 1.2: reconcile, new transactions, schedules, targets and transaction edits, against the strict
# fake YNAB (made-up sample data only). Screenshots land in the out dir.
import json, urllib.request
from PySide6.QtTest import QTest
def ctl(**kw):
    r = urllib.request.Request('http://127.0.0.1:%s/_control' % port, data=json.dumps(kw).encode(), method='POST')
    return json.loads(urllib.request.urlopen(r).read())
def server():
    return json.loads(urllib.request.urlopen('http://127.0.0.1:%s/_control' % port).read())
def cat_id(name): return js('(function(){var c=app.monthData.categories.filter(function(c){return c.name===%s})[0]; return c?c.id:""})()' % json.dumps(name))
def settle(ms=15000): until('app.outbox.length === 0 && !app.busy', ms); wait(400); until('!app.busy', ms)
def acct(sv, aid): return next(a for a in sv['accts'] if a['id'] == aid)
ok = []
def check(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name, extra); ok.append(bool(cond))
def iso(k): return js('L.addDays(app.isoToday(), %d)' % k)

until('app.loaded && !app.syncing && !!app.cur && !!app.cur.month')
gas, phone, health, pets, groc = cat_id('Gas & Transit'), cat_id('Phone'), cat_id('Health'), cat_id('Pets'), cat_id('Groceries')

# ---- each waiting change is shown once, however often fresh data is laid under it
ctl(fail_next=40, fail_status=503)
b0 = js('app.findCat("%s").budgeted' % gas)
js('app.move("%s", "%s", 1000)' % (gas, phone)); wait(600)
js('app.rebase(app.planId)'); js('app.rebase(app.planId)'); js('app.tick++')
check('_ap: a waiting move is applied once, however often rebased', js('app.findCat("%s").budgeted' % gas) == b0 - 10000, js('app.findCat("%s").budgeted' % gas))
bal0 = js('app.findAccount("a1").balance')
shell = js('app.cur.txns.filter(function(t){return t.payee_name==="Shell" && t.id.charAt(0)==="t"})[0].id')
js('app.editTxn(app.findTxn("%s"), { amount: -51020 }, "test")' % shell); wait(300)
js('app.rebase(app.planId)'); js('app.rebase(app.planId)')
check('_ap: a new amount moves the account once', js('app.findAccount("a1").balance') == bal0 - 10000, (bal0, js('app.findAccount("a1").balance')))
ctl(fail_next=0); js('app.sync(true)'); settle()
sv = server()
check('the waiting move and amount went through', sv['cats'][gas] == b0 - 10000 and next(t for t in sv['tx'] if t['id'] == shell)['amount'] == -51020)
check('tablet agrees with YNAB on Checking after the read', js('app.findAccount("a1").balance') == acct(sv, 'a1')['balance'], (js('app.findAccount("a1").balance'), acct(sv, 'a1')['balance']))

# ---- reconcile Checking: the bank shows $5.00 more than YNAB's cleared balance
js('app.stack = []; app.tab = "accounts"'); wait(300)
tap_text('Checking'); wait(400)
shot('12-01-register.png')
tap_text('Reconcile'); wait(400)
check('reconcile opens from the register', js('app.sheetTop.kind') == 'reconcile')
shot('12-02-reconcile-matches.png')
cl = js('app.findAccount("a1").cleared_balance')
js('app.slipSet({ cents: %d, fresh: false })' % ((cl + 5000) // 10)); wait(300)
shot('12-03-reconcile-adjust.png')
ctl(drop_replies=1)                    # the adjustment's reply is lost: the retry must not add a second one
tap_text('Reconcile and adjust'); wait(2500); js('app.sync(true)'); settle()
sv = server()
adj = [t for t in sv['tx'] if t['payee_name'] == 'Reconciliation Balance Adjustment']
check('reconcile: one adjustment of +5.00, reconciled', len(adj) == 1 and adj[0]['amount'] == 5000 and adj[0]['cleared'] == 'reconciled', [(t['amount'], t['cleared']) for t in adj])
check('reconcile: nothing on Checking is left merely cleared', not any(t['account_id'] == 'a1' and t['cleared'] == 'cleared' for t in sv['tx']))
check('reconcile: YNAB cleared balance is the bank\'s', acct(sv, 'a1')['cleared_balance'] == cl + 5000)
check('reconcile: the register says today', js('app.reconciledAt(app.findAccount("a1")).toDateString() === new Date().toDateString()'))
shot('12-04-register-after.png')

# a reconcile whose balance moved in YNAB meanwhile is refused, and said so
ctl(fail_next=3, fail_status=503)
js('app.reconcile(app.findAccount("a2"), app.findAccount("a2").cleared_balance + 1000)'); wait(800)
ctl(fail_next=0, bump_cleared={'a2': 2500})
js('app.sync(true)'); settle()
check('reconcile: a stale cleared balance is refused, not forced',
      not any(t['account_id'] == 'a2' and t['payee_name'] == 'Reconciliation Balance Adjustment' for t in server()['tx'])
      and js('app.rejected.length') == 1 and 'changed while it waited' in js('app.rejected[0].text'), js('JSON.stringify(app.rejected)'))
shot('12-04b-reconcile-refused.png')
js('app.dismissRejected(app.rejected[0].id)')
js('app.stack = []')

# ---- a new transaction through the Add sheet
js('app.tab = "plan"'); wait(300)
tap_text('Add'); wait(500)
check('Add opens the new-transaction sheet on Checking', js('app.sheetTop.kind') == 'entry' and js('app.sheetTop.acctName') == 'Checking')
shot('12-05-add-empty.png')
p = find_text('Who was it?')
from PySide6.QtGui import QKeyEvent
from PySide6.QtCore import QEvent
if p:
    tap(*p)
    for ch in 'Spr':
        QGuiApplication.sendEvent(view, QKeyEvent(QEvent.KeyPress, 0, Qt.NoModifier, ch)); wait(80)
    wait(500)
check('typing a payee offers the ones used before', js('app.sheetTop.payee') == 'Spr', js('app.sheetTop.payee'))
tap_text('Sprouts'); wait(300)
check('choosing a payee fills its usual category', js('app.sheetTop.catName') == 'Groceries', js('app.sheetTop.catName'))
for k in ['4', '2', '1', '7']: tap_text(k)
wait(300)
shot('12-06-add-filled.png')
check('keypad fills from the right', js('app.sheetTop.cents') == 4217, js('app.sheetTop.cents'))
ctl(drop_replies=1)                    # the new transaction's reply is lost: the retry gets 409 and stops there
js('app.addEntry(app.sheetTop); app.closeSheet()'); wait(2500); js('app.sync(true)'); settle()
sv = server()
mine = [t for t in sv['tx'] if t['payee_name'] == 'Sprouts' and t['amount'] == -42170]
check('add: exactly one copy in YNAB after a lost reply', len(mine) == 1 and mine[0]['category_id'] == groc and (mine[0]['import_id'] or '').startswith('RM:'), len(mine))
check('add: the stand-in is gone, the real one is shown', js('app.cur.txns.filter(function(t){return t.payee_name==="Sprouts" && t.amount===-42170}).length') == 1)

# a transfer, and a future date becoming a schedule (repeating monthly)
js('app.openEntry("a1"); app.slipSet({ payee: "Transfer : Savings", payeeId: "tp2", transfer: "a2", cents: 10000, fresh: false })'); wait(300)
js('app.addEntry(app.sheetTop); app.closeSheet()'); settle()
sv = server()
check('add: a transfer goes by its payee id', any(t.get('transfer_account_id') == 'a2' and t['amount'] == -100000 for t in sv['tx']))
js('app.openEntry("a1"); app.slipSet({ payee: "Book club", cents: 1500, fresh: false, date: L.addDays(app.isoToday(), 10), freq: "monthly", cat: "%s", catName: "Fun" })' % cat_id('Fun')); wait(300)
shot('12-07-add-scheduled.png')
js('app.addEntry(app.sheetTop); app.closeSheet()'); settle()
sv = server()
bc = [x for x in sv['sched'] if x['payee_name'] == 'Book club']
check('add: a future date makes a monthly schedule', len(bc) == 1 and bc[0]['date_next'] == iso(10) and bc[0]['frequency'] == 'monthly')
js('app.openEntry("a1"); app.slipSet({ payee: "Gym", cents: 3000, fresh: false, freq: "monthly" })'); wait(200)
js('app.addEntry(app.sheetTop); app.closeSheet()'); settle()
sv = server()
check('add: today + repeats = the transaction now and the schedule from next month',
      any(t['payee_name'] == 'Gym' for t in sv['tx']) and any(x['payee_name'] == 'Gym' and x['date_next'] > iso(0) for x in sv['sched']))

# ---- scheduled: the list, one schedule, skip / amount / enter now / delete
js('app.stack = []; app.tab = "plan"'); wait(300)
tap_text('Next bill'); wait(400)
check('Next bill opens Coming up', js('app.sheetTop && app.sheetTop.kind') == 'schedlist')
shot('12-08-coming-up.png')
tap_text('City Water'); wait(400)
shot('12-09-schedule.png')
w0 = next(x for x in server()['sched'] if x['id'] == 'st1')['date_next']
js('app.schedSkip(app.findSched("st1"))'); settle()
w1 = next(x for x in server()['sched'] if x['id'] == 'st1')
check('skip: City Water moves a month on, the rest kept', w1['date_next'] > w0 and w1['amount'] == -60000 and w1['category_name'] == 'Water', (w0, w1['date_next']))
js('app.schedSet(app.findSched("st1"), { amount: -64500 }, "t")'); settle()
check('change amount: PUT with the full body', next(x for x in server()['sched'] if x['id'] == 'st1')['amount'] == -64500)
n0 = len(server()['tx'])
js('app.schedEnter(app.findSched("st2"))'); settle()
sv = server(); st2 = next(x for x in sv['sched'] if x['id'] == 'st2')
check('enter now: the transaction today, the schedule moves on', len(sv['tx']) == n0 + 1 and sv['tx'][-1]['payee_name'] == 'Mint Mobile' and sv['tx'][-1]['date'] == iso(0) and st2['date_next'] > iso(9))
js('app.schedDelete(app.findSched("st4"))'); settle()
check('delete: gone from YNAB and from the tablet', not any(x['id'] == 'st4' for x in server()['sched']) and not js('!!app.findSched("st4")'))
js('app.stack = []')

# ---- targets
js('app.openSheet({ kind: "category", id: "%s", page: 0 })' % health); wait(300)
shot('12-10-category-no-target.png')
tap_text('Set a target →'); wait(300)
js('app.slipSet({ cents: 9000, fresh: false })'); wait(200)
shot('12-11-target.png')
tap_text('Set target to $90.00'); settle()
g = server()['goals'][health]
check('target: Health gets a monthly NEED of 90.00', g == ['NEED', 90000, 1], g)
js('app.setGoal(app.findCat("%s"), 2000, "weekly")' % pets); settle()
check('target: Pets becomes 20.00 a week', server()['goals'][pets] == ['NEED', 20000, 2], server()['goals'][pets])
js('app.removeGoal(app.findCat("%s"))' % health); settle()
check('target: removed', server()['goals'][health][0] is None)
js('app.stack = []')

# ---- transaction edits: memo, flag, date
js('app.openSheet({ kind: "txn", id: "%s", t: app.findTxn("%s") })' % (shell, shell)); wait(400)
shot('12-12-transaction.png')
ctl(fail_next=2, fail_status=503)
js('app.editTxn(app.findTxn("%s"), { memo: "Road trip" }, "t")' % shell)
js('app.editTxn(app.findTxn("%s"), { flag_color: "blue" }, "t")' % shell)
js('app.editTxn(app.findTxn("%s"), { date: L.addDays(app.isoToday(), -6) }, "t")' % shell); wait(600)
ctl(fail_next=0); js('app.sync(true)'); settle()
t = next(t for t in server()['tx'] if t['id'] == shell)
check('edits: memo, flag and date reach YNAB', t['memo'] == 'Road trip' and t['flag_color'] == 'blue' and t['date'] == iso(-6), (t['memo'], t['flag_color'], t['date']))
pl = [json.loads(l.split(' ', 2)[2]) for l in server()['log'] if l.startswith('PATCH /v1/plans/p1/transactions {')]
check('edits: bulk PATCH only, never the same transaction twice in one request',
      not any('PATCH /v1/plans/p1/transactions/' in l for l in server()['log'])
      and all(len({t['id'] for t in b['transactions']}) == len(b['transactions']) for b in pl))
js('app.stack = []; app.tab = "plan"'); wait(300)
shot('12-13-plan.png')
check('nothing refused along the way', js('app.rejected.length') == 0, js('JSON.stringify(app.rejected)'))
print('RESULT %d/%d' % (sum(ok), len(ok)))
