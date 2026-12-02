# The five reports, against the fake YNAB's made-up year (sample data only). Screenshots in the out dir.
import json, urllib.request
def server():
    sv = json.loads(urllib.request.urlopen('http://127.0.0.1:%s/_control' % port).read())
    sv['log'] = [l for l in sv['log'] if '/_control' not in l]
    return sv
ok = []
def check(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name, extra); ok.append(bool(cond))

until('app.loaded && !app.syncing && !!app.cur && !!app.cur.month')
shot('r-00-plan.png')
n0 = len(server()['log'])
tap_text('Reports'); wait(300)
check('Reports opens the index', js('app.sheetTop && app.sheetTop.kind') == 'reports')
until('!app.loadingReports && app.haveYear')
log = server()['log'][n0:]
check('the year is two requests', len(log) == 2 and any('/months' in l for l in log) and any('since_date=' in l for l in log), log)
shot('r-01-index.png')
names = [('Rain and river', 'rain'), ('Strata', 'strata'), ('Canal map', 'canal'), ('Twelve petals', 'petals'), ('A year of days', 'days')]
for i, (title, key) in enumerate(names):
    js('app.stack = [{ kind: "reports" }]'); wait(200)
    tap_text(title); wait(900)
    check('%s opens with numbers' % title, js('app.sheetTop.which') == key and js('!!app.stack[app.stack.length-1]') and len(js('app.sheetTop.which')) > 0)
    shot('r-%02d-%s.png' % (i + 2, key))
check('the year is cached: no more reads', len(server()['log']) - n0 == 2, len(server()['log']) - n0)
# Canal: the month before
js('app.stack = [{ kind: "report", which: "canal" }]'); wait(300)
js('app.showMonth(L.addMonths(app.thisMonth, -1))'); until('!app.loadingMonth'); wait(800)
shot('r-07-canal-last-month.png')
check('canal follows the month', find_text('Canal map, ' + js('L.monthName(app.month)')) is not None)
js('app.showMonth(app.thisMonth)')
# next-report link cycles
js('app.stack = [{ kind: "report", which: "days" }]'); wait(300)
tap_text('Rain and river →'); wait(400)
check('next link wraps round to the first', js('app.sheetTop.which') == 'rain')
# summaries make sense
rr = js('JSON.stringify(L.rainRiver(app.reportTxns, app.cur.accounts, app.today, 30, app.rtaId()).days.length)')
check('rain covers 30 days', rr == '30')
st = js('JSON.stringify(L.strata(app.reportTxns, app.cur.accounts, app.today).cols.map(function(c){return Math.round(c.net/1000)}))')
print('strata net by month', st)
print('RESULT %d/%d' % (sum(ok), len(ok)))
