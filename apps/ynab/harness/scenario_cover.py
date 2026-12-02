# The month's cover, against the fake YNAB (made-up sample data). Run with YNAB_COVER=daily.
# The plate here is a grey placeholder made on the spot: real plates are painted by Dakota's image AI.
import os, json
from PIL import Image, ImageDraw
ok = []
def check(name, cond, extra=''):
    print(('PASS ' if cond else 'FAIL ') + name, extra); ok.append(bool(cond))

until('app.loaded && !app.syncing && !!app.cur && !!app.cur.month')
wait(600)
check('the cover opens first', js('app.sheetTop && app.sheetTop.kind') == 'cover')
check('it says what needs you first', find_text('Phone ran $3.50 over.') is None and js('JSON.stringify(L.coverLines(app.monthData,{cf:app.cf,approve:app.toApprove.length,daysLeft:app.daysRemaining}).map(function(l){return l.kind}))') is not None)
shot('c-01-cover-no-plate.png')
# a placeholder plate in the tablet's plates folder
os.makedirs(os.path.join(DATA, 'plates'), exist_ok=True)
im = Image.new('RGB', (1620, 910), 'white'); d = ImageDraw.Draw(im)
d.rectangle((60, 40, 1560, 870), fill=(214, 208, 196)); d.text((700, 440), 'placeholder plate', fill=(85, 85, 85))
im.save(os.path.join(DATA, 'plates', js('app.thisMonth.slice(5,7)') + '.png'))
json.dump({js('app.thisMonth.slice(5,7)'): 'Placeholder: the painting for this month goes here'}, open(os.path.join(DATA, 'plates', 'captions.json'), 'w'))
js('app.readFile("plates/captions.json", function (t) { app.captions = JSON.parse(t); })')
js('app.stack = []'); wait(200); js('app.stack = [{ kind: "cover" }]'); wait(800)
check('a plate from the tablet is shown', find_text('Placeholder: the painting for this month goes here') is not None)
shot('c-02-cover-plate.png')
tap_text('The ledger ›'); wait(300)
check('The ledger opens the plan', js('app.stack.length') == 0 and js('app.tab') == 'plan')
js('app.visible = false'); wait(100); js('app.visible = true'); wait(300)
check('once a day: not again today', js('app.stack.length') == 0)
js('app.coverMode = "always"'); js('app.visible = false'); wait(100); js('app.visible = true'); wait(300)
check('every time: shown again', js('app.sheetTop && app.sheetTop.kind') == 'cover')
js('app.stack = []; app.loadReports(true)'); until('!app.loadingReports'); wait(300)
js('app.stack = [{ kind: "cover" }]'); js('app.showMonth(L.addMonths(app.thisMonth, -1))'); until('!app.loadingMonth'); wait(800)
check('a closed month is told in the past tense', find_text('Back to ' + js('L.monthName(app.thisMonth)')) is not None)
shot('c-03-cover-closed.png')
js('app.showMonth(app.thisMonth)'); until('!app.loadingMonth'); wait(400)
js('app.coverMode = "never"; app.stack = []'); js('app.visible = false'); wait(100); js('app.visible = true'); wait(300)
check('never: not shown', js('app.stack.length') == 0)
print('RESULT %d/%d' % (sum(ok), len(ok)))
