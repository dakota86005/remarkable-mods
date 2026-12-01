# 1.1 tour: the Folio ledger pages, the entry slip and the writes (sample data only).
until('app.loaded && !app.syncing && !!app.cur && !!app.cur.month')
print('note', repr(js('app.note')))
shot('01-plan.png')
js('app.page = 1'); shot('02-plan-page2.png'); js('app.page = 0'); wait(800)
# cover the overspent phone bill from the needs box, using the keypad
tap_text('Cover it →'); print('slip', js('JSON.stringify(app.sheetTop)'))
shot('03-slip-cover.png')
tap_text('⌫'); tap_text('⌫'); tap_text('⌫'); tap_text('4'); tap_text('00')
print('cents after keys', js('app.sheetTop.cents'))
tap_text('Gas & Transit'); shot('04-slip-edited.png')
# the confirm button text is computed; find any visible text starting with Cover
def tap_prefix(pre):
    stack=[root]
    while stack:
        it=stack.pop(0); t=it.property('text')
        if isinstance(t,str) and t.startswith(pre) and it.isVisible() and it.property('font') is not None:
            p=it.mapToScene(it.boundingRect().center()); tap(p.x(),p.y()); return t
        stack.extend(it.childItems())
tap_prefix('Cover $')
until('app.outbox.length === 0', 8000)
print('outbox', js('app.outbox.length'), 'phone', js('JSON.stringify(app.monthData.categories.filter(function(c){return c.name==="Phone"||c.name==="Gas & Transit"}).map(function(c){return [c.name,c.budgeted,c.balance]}))'))
js('app.sync()'); until('!app.syncing'); shot('05-plan-after-cover.png')
print('after sync', js('JSON.stringify(app.monthData.categories.filter(function(c){return c.name==="Phone"||c.name==="Gas & Transit"}).map(function(c){return [c.name,c.budgeted,c.balance]}))'))
# category page with ledger and year strip
print('page', js('app.page'), js('app.stack.length'), find_text('Groceries')); tap_text('Groceries'); until('!!app.sheetTop && app.sheetTop.kind==="category"'); wait(1500); shot('06-category.png')
tap_text('Change assigned →'); shot('07-slip-set.png'); js('app.closeSheet()'); js('app.closeSheet()')
tap_text('Water'); wait(1200); shot('08-category-bill.png'); js('app.closeSheet()')
# ready to assign → assign slip
tap_text('$212.65') or tap_text(js('app.money(app.monthData.to_be_budgeted)')); shot('09-slip-assign.png'); js('app.stack = []')
# approve tab, txn, pick
tap_text('To approve 2'); shot('10-approve.png')
tap_text('Corner Bakery'); shot('11-txn.png')
tap_text('Approve →'); shot('12-pick.png')
tap_text('Dining Out & Coffee'); until('app.outbox.length === 0', 8000); wait(500); shot('13-after-approve.png')
js('app.stack = []')
tap_text('Accounts'); shot('14-accounts.png')
tap_text('Checking'); wait(1500); shot('15-register.png')
tap_text('Shell'); shot('16-txn-cleared.png'); js('app.stack = []')
tap_text('Settings'); shot('17-settings.png')
