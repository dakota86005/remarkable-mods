# A new transaction split across categories, through the Add sheet's Split page, against the strict fake YNAB
# (made-up sample data only). Screenshots land in the out dir.
import json, urllib.request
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
groc, home = cat_id('Groceries'), cat_id('Fun')
homeName = js('app.findCat("%s").name' % home)
g0, h0 = js('app.findCat("%s").activity' % groc), js('app.findCat("%s").activity' % home)

js('app.openEntry("a1"); app.slipSet({ payee: "Cactus nursery", cents: 8000, fresh: false, cat: "%s", catName: "Groceries" })' % groc); wait(300)
check('Split is offered once there is an amount and a category', find_text('Split') is not None)
shot('s-01-entry.png')
tap_text('Split'); wait(400)
check('the Split page opens, seeded with the category already chosen', js('app.sheetTop.kind') == 'split' and js('app.sheetTop.catName') == 'Groceries')
for k in ['5', '2', '5', '0']: tap_text(k)
wait(200)
shot('s-02-first-line.png')
tap_text('Add this line'); wait(300)
check('a line is kept and the rest is shown', js('app.sheetTop.lines.length') == 1 and js('L.splitLeft(app.sheetTop.total, app.sheetTop.lines)') == 2750)
js('app.openSheet({ kind: "pick", purpose: "split", title: "File this line" })'); wait(300)
tap_text(homeName); wait(300)
check('the next line takes a category from the picker', js('app.sheetTop.kind') == 'split' and js('app.sheetTop.catName') == homeName, js('app.sheetTop.catName'))
tap_text('The rest, $27.50'); wait(300)
shot('s-03-second-line.png')
check('“The rest” fills what is left', js('app.sheetTop.cents') == 2750)
tap_text('Done, 2 lines'); wait(300)
check('back on the entry, the category reads as a split', js('app.sheetTop.kind') == 'entry' and js('app.sheetTop.splits.length') == 2)
shot('s-04-entry-split.png')

# typing a new amount after splitting means the lines no longer add up: it can't be added until re-split
js('app.slipSet({ cents: 9000 })'); wait(200)
check('a split that no longer adds up blocks Add', find_text('The split doesn’t add up') is not None)
js('app.slipSet({ cents: 8000 })'); wait(200)

ctl(drop_replies=1)                    # the reply is lost: the retry gets 409, so YNAB has it once
tap_text('Add $80.00 · split 2 ways'); wait(400)
check('the stand-in shows at once as a split', js('app.cur.txns.filter(function(t){return t.payee_name==="Cactus nursery" && t._local}).length') == 1
      and js('app.cur.txns.filter(function(t){return t.payee_name==="Cactus nursery"})[0].subtransactions.length') == 2)
check('both categories move on the tablet before YNAB answers',
      js('app.findCat("%s").activity' % groc) == g0 - 52500 and js('app.findCat("%s").activity' % home) == h0 - 27500,
      (js('app.findCat("%s").activity' % groc) - g0, js('app.findCat("%s").activity' % home) - h0))
wait(2500); js('app.sync(true)'); settle()
sv = server()
mine = [t for t in sv['tx'] if t['payee_name'] == 'Cactus nursery']
check('YNAB has it once, with no category of its own and two lines', len(mine) == 1 and mine[0]['category_id'] is None
      and sorted(s['amount'] for s in mine[0]['subtransactions']) == [-52500, -27500], mine)
check('after the read, the tablet agrees with YNAB on both categories',
      js('app.findCat("%s").activity' % groc) == g0 - 52500 and js('app.findCat("%s").activity' % home) == h0 - 27500)
check('the stand-in is gone', js('app.cur.txns.filter(function(t){return t.payee_name==="Cactus nursery"}).length') == 1)
js('app.stack = []; app.tab = "accounts"'); wait(300)
tap_text('Checking'); wait(400)
shot('s-05-register.png')
t = js('app.cur.txns.filter(function(t){return t.payee_name==="Cactus nursery"})[0].id')
js('app.openSheet({ kind: "txn", id: "%s" })' % t); wait(300)
shot('s-06-txn.png')

# not offered for a transfer or a scheduled one
js('app.stack = []; app.openEntry("a1"); app.slipSet({ payee: "Book club", cents: 1500, fresh: false, date: L.addDays(app.isoToday(), 10), cat: "%s", catName: "Groceries" })' % groc); wait(300)
check('no Split for a scheduled transaction', find_text('Split') is None)
print('RESULT %d/%d' % (sum(ok), len(ok)))
