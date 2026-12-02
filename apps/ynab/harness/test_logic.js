// node harness/test_logic.js : checks the pure helpers in ui/logic.js
const fs = require('fs'), vm = require('vm'), path = require('path'), assert = require('assert');
const src = fs.readFileSync(path.join(__dirname, '../ui/logic.js'), 'utf8').replace(/^\.pragma library/m, '');
const m = { exports: {} }; vm.runInNewContext(src, { module: m });
const L = m.exports;
const eq = (a, b) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b));
eq(L.money(123930), '$123.93'); eq(L.money(-5), '$0.01'.replace('$','−$')); eq(L.money(0), '$0.00');
eq(L.money(1234567890), '$1,234,567.89'); eq(L.money(-79320), '−$79.32'); eq(L.money(550000, null, {whole:true}), '$550');
eq(L.money(12000, null, {plus:true}), '+$12.00');
eq(L.money(1500, {decimal_digits:2,decimal_separator:',',symbol_first:false,group_separator:'.',currency_symbol:'€',display_symbol:true}), '1,50€');
eq(L.tone({balance:-1}), 'over'); eq(L.tone({balance:5, goal_under_funded:3}), 'under'); eq(L.tone({balance:5}), 'funded'); eq(L.tone({balance:0}), 'zero');
const today = new Date(2026, 11, 1);
eq(L.dayLabel('2026-12-01', today), 'Today'); eq(L.dayLabel('2026-11-30', today), 'Yesterday'); eq(L.dayLabel('2026-11-28', today), 'Saturday');
eq(L.dayLabel('2026-11-03', today), 'Tue, Nov 3'); eq(L.addMonths('2026-12-01', 1), '2027-01-01'); eq(L.addMonths('2026-01-01', -1), '2025-12-01');
eq(L.monthLabel('2027-01-01', today), 'January 2027'); eq(L.monthLabel('2026-11-01', today), 'November');
eq(L.targetText({goal_type:'NEED', goal_target:550000, goal_needs_whole_amount:false, goal_cadence:1, goal_cadence_frequency:1}), 'Refill up to $550 by month end each month');
eq(L.targetText({goal_type:'NEED', goal_target:155000, goal_needs_whole_amount:false, goal_cadence:1, goal_cadence_frequency:1, goal_day:17}), 'Refill up to $155 by the 17th each month');
eq(L.targetText({goal_type:'TBD', goal_target:14000000, goal_target_date:'2027-07-31'}, null, today), 'Save $14,000 by Jul 31, 2027');
eq(L.targetStatus({goal_type:'NEED', goal_under_funded:20000}), '$20.00 more needed this month');
eq(L.merge([{id:'a',v:1},{id:'b',v:1}], [{id:'b',v:2},{id:'c',v:1},{id:'a',deleted:true}]), [{id:'b',v:2},{id:'c',v:1}]);
const month = {categories:[
  {id:'1',category_group_id:'g1',category_group_name:'Bills',name:'Electric',balance:250000,budgeted:250000,activity:0},
  {id:'2',category_group_id:'g0',category_group_name:'Internal Master Category',name:'Inflow: Ready to Assign',internal:true,balance:0,budgeted:0,activity:0},
  {id:'3',category_group_id:'g2',category_group_name:'Credit Card Payments',name:'Apple Card',internal:false,balance:0,budgeted:0,activity:0},
  {id:'4',category_group_id:'g1',category_group_name:'Bills',name:'Hidden',hidden:true,balance:0,budgeted:0,activity:0},
  {id:'5',category_group_id:'g1',category_group_name:'Bills',name:'Loan',balance:-50,budgeted:0,activity:-50}]};
const gs = L.groups(month);
eq(gs.map(g => g.name), ['Bills','Credit Card Payments']); eq(gs[0].available, 249950); eq(gs[0].over, 1);
const f = L.defaultFolded(gs); eq(L.planRows(gs, f).length, 4);
eq(L.paginate([{head:'a'},{},{},{head:'b'},{}], 300, 100, 100).map(p => p.length), [3, 2]);
const tx = [{id:'t1',date:'2026-12-02',category_id:'1',subtransactions:[]},{id:'t2',date:'2026-12-03',category_id:null,payee_name:'P',account_name:'A',subtransactions:[{id:'s1',category_id:'1',amount:-5,category_name:'Electric'},{id:'s2',category_id:'9',amount:-6}]},{id:'t3',date:'2026-11-30',category_id:'1',subtransactions:[]}];
eq(L.forCategory(tx, '1', '2026-12-01').map(t => t.id), ['t1','t2/s1']);
eq(L.dayRows(tx, today).filter(r => r.head).length, 3);
eq(L.cleanToken(' Bearer abc def\n'), 'abcdef'); assert(L.tokenLooksRight('a'.repeat(43))); assert(!L.tokenLooksRight('short'));
eq(L.accountGroups([{type:'checking',on_budget:true,balance:5},{type:'creditCard',on_budget:true,balance:-3},{type:'mortgage',on_budget:false,balance:-9},{type:'otherAsset',on_budget:false,balance:1},{type:'savings',closed:true,on_budget:true,balance:1}]).map(g => g.key+':'+g.total), ['cash:5','credit:-3','loan:-9','tracking:1']);
console.log('logic.js: all checks passed');
// ---- 1.1
const d9 = new Date(2026, 11, 9);
eq(L.daysLeft(d9, '2026-12-01'), 23); eq(L.daysLeft(d9, '2026-11-01'), 0); eq(L.daysLeft(d9, '2027-01-01'), 31);
eq(L.num(1800000), '1,800.00'); eq(L.num(-3500), '3.50'); eq(L.num(0), '–');
eq(L.till(0, '3'), 3); eq(L.till(3, '5'), 35); eq(L.till(35, '0'), 350); eq(L.tillText(350), '3.50'); eq(L.till(350, 'del'), 35); eq(L.till(350, '4', true), 4); eq(L.tillText(425000), '4,250.00');
const mon = {month:'2026-12-01', to_be_budgeted: 212650, categories:[
  {id:'r',category_group_id:'b',category_group_name:'Bills',name:'Rent',budgeted:1800000,activity:-1800000,balance:0,goal_day:1},
  {id:'e',category_group_id:'b',category_group_name:'Bills',name:'Electric',budgeted:140000,activity:0,balance:140000,goal_day:15},
  {id:'p',category_group_id:'b',category_group_name:'Bills',name:'Phone',budgeted:45000,activity:-48500,balance:-3500,goal_day:3},
  {id:'g',category_group_id:'v',category_group_name:'Everyday',name:'Groceries',budgeted:600000,activity:-212440,balance:387560,goal_under_funded:50000,goal_type:'NEED'},
  {id:'d',category_group_id:'v',category_group_name:'Everyday',name:'Dining',budgeted:250000,activity:-96100,balance:153900}]};
const tx2 = [{id:'x1',date:'2026-12-01',category_id:'r',amount:-1800000,subtransactions:[]},{id:'x2',date:'2026-12-03',category_id:'p',amount:-48500,subtransactions:[]}];
eq(L.dueCell(mon.categories[0], tx2, [], '2026-12-01'), {text:'✓ 1st', paid:true});
eq(L.dueCell(mon.categories[1], tx2, [{category_id:'e',date_next:'2026-12-14'}], '2026-12-01'), {text:'14th', paid:false});
eq(L.dueCell(mon.categories[1], tx2, [], '2026-12-01').text, '15th');
eq(L.perDay(mon.categories[3], 23), 16850);
const ny = L.needsYou(mon, 2, null);
eq(ny.map(n => n.kind), ['cover','approve','fund','assign']);
eq(ny[0].text, 'Phone is $3.50 over.'); eq(ny[2].text, 'Groceries wants $50.00 more by the 31st.'); eq(ny[1].text, 'Two purchases are waiting to be approved.');
eq(L.needsYou(mon, 2, null, 3).map(n => n.kind), ['cover','assign','more']);   // ready to assign stays in view
eq(L.isBillGroup(L.groups(mon)[0]), true); eq(L.isBillGroup(L.groups(mon)[1]), false);
eq(L.slipChoices('cover', mon.categories[2], mon).map(c => c.id), ['d','rta']);
eq(L.slipChoices('fund', mon.categories[3], mon).map(c => c.id), ['rta','d']);
eq(L.slipChoices('moveout', mon.categories[4], mon).map(c => c.id), ['rta','p','g']);
const nb = L.nextBill([], L.groups(mon), d9); eq(nb.name, 'Electric'); eq(nb.date, '2026-12-15');
const acct = {id:'a', balance: 3402180};
const rr = L.registerRows(acct, [{id:'1',date:'2026-12-08',amount:-64200,account_id:'a'},{id:'2',date:'2026-12-04',amount:2450000,account_id:'a'},{id:'3',date:'2026-11-28',amount:-10000,account_id:'a'}],
  [{account_id:'a',date_next:'2026-12-15',amount:-138000,payee_name:'SRP'},{account_id:'a',date_next:'2027-03-01',amount:-1}], d9);
eq(rr.rows.map(r => r.head || r.brought || (r.coming ? 'c' : r.txn.id)), ['Coming','c','December','1','2','Brought forward from November','November','3','Brought forward from October']);
eq(rr.rows[1].balance, 3264180); eq(rr.rows[3].balance, 3402180); eq(rr.rows[4].balance, 3466380); eq(rr.rows[5].balance, 1016380); eq(rr.afterBills.balance, 3264180);
const led = L.categoryLedger({id:'g',budgeted:600000,activity:-212440,balance:387560}, [{id:'a',date:'2026-12-02',category_id:'g',amount:-88140,subtransactions:[]},{id:'b',date:'2026-12-05',category_id:'g',amount:-124300,subtransactions:[]}], '2026-12-01');
eq(led.map(r => r.left), [600000, 511860, 387560]);
const ys = L.yearStrip([{date:'2026-07-04',category_id:'g',amount:-702000},{date:'2026-01-10',category_id:'g',amount:-612000},{date:'2026-12-02',category_id:'g',amount:-88000},{date:'2025-11-02',category_id:'g',amount:-5}], 'g', '2026-12-01');
eq(ys.bars.length, 12); eq(ys.bars[0].month, '2026-01-01'); eq(ys.bars[11].now, true); eq(ys.top.month, '2026-07-01'); eq(ys.avg, 657000);
console.log('logic.js 1.1: all checks passed');

// ---- review fixes
// M6: a weekly target keeps a weekday in goal_day (0 = Sunday), never a day of the month
const wk = {id:'w', goal_cadence:2, goal_cadence_frequency:1, goal_day:3, goal_under_funded:50000, balance:0, budgeted:0, activity:0};
eq(L.hasDueDay(wk), false); eq(L.byWhen(wk, '2026-12-01'), ' by Wednesday');
eq(L.byWhen({goal_cadence:2, goal_day:0}, '2026-12-01'), ' by Sunday');
eq(L.isBillGroup({cats:[wk, {...wk, id:'w2'}]}), false);
eq(L.dueDay({goal_cadence:1, goal_day:31}, '2026-11-01'), 30);                 // L15: clamp to the month
eq(L.byWhen({goal_cadence:1, goal_day:null}, '2026-11-01'), ' by the 30th');
// M8: cadence 3..12 = every 2..11 months, 14 = every 2 years
eq(L.cadenceText({goal_cadence:3, goal_day:null}), 'by month end, every 2 months');
eq(L.cadenceText({goal_cadence:7, goal_day:5}), 'by the 5th, every 6 months');
eq(L.cadenceText({goal_cadence:1, goal_cadence_frequency:2, goal_day:null}), 'by month end, every 2 months');
eq(L.cadenceText({goal_cadence:1, goal_cadence_frequency:1, goal_day:9}), 'by the 9th each month');
eq(L.cadenceText({goal_cadence:14}), 'every 2 years');
// M7: Electric $140, paid $138 → paid; but not while another payment is still scheduled this month
const elec = {id:'e', goal_cadence:1, goal_day:9, goal_target:140000, budgeted:140000, activity:-138000, balance:2000};
eq(L.isPaid(elec, [], '2026-12-01'), true);
eq(L.dueCell(elec, [], [], '2026-12-01').paid, true);
eq(L.isPaid(elec, [{id:'s', category_id:'e', amount:-5000, date_first:'2026-12-20', date_next:'2026-12-20', frequency:'never'}], '2026-12-01'), false);
eq(L.isPaid({...elec, activity:-20000, balance:120000}, [], '2026-12-01'), false);
eq(L.nextBill([], [{cats:[elec, {id:'x', name:'Water', goal_cadence:1, goal_day:17, goal_target:60000, budgeted:60000, activity:0, balance:60000}]}], today).name, 'Water');
// M9: recurring schedules show every time they fall in the window; transfers in appear on the other account
eq(L.occurrences({date_first:'2026-12-04', date_next:'2026-12-04', frequency:'weekly'}, '2026-12-01', '2026-12-31'), ['2026-12-04','2026-12-11','2026-12-18','2026-12-25']);
eq(L.occurrences({date_first:'2026-01-31', date_next:'2026-01-31', frequency:'monthly'}, '2026-01-01', '2026-04-30'), ['2026-01-31','2026-02-28','2026-03-31','2026-04-30']);
eq(L.occurrences({date_first:'2026-12-05', date_next:'2026-12-05', frequency:'twiceAMonth'}, '2026-12-01', '2027-01-10'), ['2026-12-05','2026-12-20','2027-01-05']);
const reg = L.registerRows({id:'chk', balance:100000}, [], [
  {id:'p', account_id:'chk', amount:200000, date_first:'2026-12-04', date_next:'2026-12-04', frequency:'everyOtherWeek', payee_name:'Employer'},
  {id:'cc', account_id:'sav', account_name:'Savings', transfer_account_id:'chk', amount:-50000, date_first:'2026-12-10', date_next:'2026-12-10', frequency:'never'}], today);
eq(reg.rows.filter(r => r.coming).map(r => [r.day, r.amount]), [[4,200000],[10,50000],[18,200000],[1,200000]]);   // 31 days on reaches Jan 1
eq(reg.afterBills.date, '2027-01-01');
// M11: the ledger adds up when transactions are missing or card spending moved in
const cc = L.categoryLedger({id:'v', budgeted:0, activity:186400, balance:186400}, [], '2026-12-01', true);
eq(cc[cc.length - 1].label, 'Card spending moved here'); eq(cc[cc.length - 1].left, 186400);
const old = L.categoryLedger({id:'g', budgeted:100000, activity:-40000, balance:60000}, [], '2026-06-01');
eq(old.map(r => r.label), ['Assigned', 'Activity this month']); eq(old[1].left, 60000);
// L1: the till in the plan's own units
const JPY = {decimal_digits:0, group_separator:',', decimal_separator:'.'};
const KWD = {decimal_digits:3, group_separator:',', decimal_separator:'.'};
eq(L.tillText(50, JPY), '50'); eq(L.toMilli(50, JPY), 50000); eq(L.toMinor(50000, JPY), 50);
eq(L.tillText(12345, KWD), '12.345'); eq(L.toMilli(12345, KWD), 12345);
eq(L.tillText(425), '4.25'); eq(L.toMilli(425, L.USD), 4250);
eq(L.tillText(123456789, {decimal_digits:2, group_separator:'.', decimal_separator:','}), '1.234.567,89');
// L2: taking money back starts with spending money, savings last
const tb = L.slipChoices('takeback', null, {month:'2026-12-01', to_be_budgeted:-10000, categories:[
  {id:'ef', category_group_id:'g5', category_group_name:'Goals', name:'Emergency Fund', balance:6240000, goal_type:'TBD', goal_target_date:'2027-09-30', hidden:false, deleted:false},
  {id:'din', category_group_id:'g2', category_group_name:'Everyday', name:'Dining', balance:150000, hidden:false, deleted:false}]}, 3);
eq(tb[0].id, 'din');
console.log('logic.js review fixes: all checks passed');
eq(L.isPaid({id:'r', activity:-1800000, balance:0, budgeted:1800000}, [{id:'s', category_id:'r', amount:-1800000, date_first:'2026-12-31', date_next:'2026-12-31', frequency:'monthly'}], '2026-12-01'), true);
console.log('logic.js paid rule: ok');

// ---- 1.2
eq(L.owed({type:'creditCard'}), true); eq(L.owed({type:'checking'}), false);
eq(L.bankBalance({type:'creditCard'}, 150000), -150000);
eq(L.reconcileDiff({cleared_balance:3480300}, 3480300), 0); eq(L.reconcileDiff({cleared_balance:-150000}, -152500), -2500);
const tx12 = [
  {id:'1', date:'2026-11-30', payee_name:'Sprouts', category_id:'g', category_name:'Groceries', amount:-1},
  {id:'2', date:'2026-11-29', payee_name:'Shell', category_id:'gas', amount:-1},
  {id:'3', date:'2026-11-20', payee_name:'Sprouts', category_id:'g', amount:-1},
  {id:'4', date:'2026-11-19', payee_name:'Transfer : Savings', transfer_account_id:'sav', amount:-1}];
eq(L.payeeChoices(tx12, [{id:'sav', name:'Savings', transfer_payee_id:'tp'}], '', 'chk').map(p => p.name), ['Sprouts', 'Shell', 'Transfer : Savings']);
eq(L.payeeChoices(tx12, [{id:'sav', name:'Savings', transfer_payee_id:'tp'}], 'sav', 'chk').map(p => p.payee_id), ['tp']);
eq(L.payeeChoices(tx12, [], 'spr', 'chk')[0].category_id, 'g');
eq(L.importId('o1796166831134_2').length <= 36, true); eq(L.importId('o1_2'), 'RM:o1_2');
eq(L.nextAfter({date_first:'2026-12-04', date_next:'2026-12-04', frequency:'everyOtherWeek'}), '2026-12-18');
eq(L.nextAfter({date_first:'2026-01-31', date_next:'2026-02-28', frequency:'monthly'}), '2026-03-31');
eq(L.nextAfter({date_next:'2026-12-04', frequency:'never'}), '');
eq(L.freqName('everyOtherWeek'), 'Every other week');
console.log('logic.js 1.2: all checks passed');

// ---- reports
{
const acc = [{id:'chk', type:'checking', on_budget:true, balance:1000000}, {id:'sav', type:'savings', on_budget:true, balance:5000000},
             {id:'cc', type:'creditCard', on_budget:true, balance:-200000}, {id:'car', type:'autoLoan', on_budget:false, balance:-8000000}];
const T = new Date(2026, 11, 10);
const tx = [
  {id:'a', date:'2026-12-10', account_id:'chk', amount:-50000, category_id:'groc'},
  {id:'b', date:'2026-12-09', account_id:'cc', amount:-20000, category_id:'din'},
  {id:'c', date:'2026-12-09', account_id:'chk', amount:-300000, transfer_account_id:'sav'},      // on-budget transfer: not spending
  {id:'c2', date:'2026-12-09', account_id:'sav', amount:300000, transfer_account_id:'chk'},
  {id:'d', date:'2026-12-08', account_id:'chk', amount:-400000, transfer_account_id:'car', category_id:'carpay'},  // loan payment: spending
  {id:'d2', date:'2026-12-08', account_id:'car', amount:400000, transfer_account_id:'chk'},
  {id:'e', date:'2026-12-05', account_id:'chk', amount:2000000, category_id:'rta'},
  {id:'f', date:'2026-11-20', account_id:'chk', amount:-10000, category_id:'groc'}];
const rr = L.rainRiver(tx, acc, T, 10, 'rta');
eq(rr.days.length, 10); eq(rr.days[9].date, '2026-12-10'); eq(rr.days[9].spent, 50000); eq(rr.days[8].spent, 20000);
eq(rr.days[7].spent, 400000); eq(rr.days[4].income, 2000000); eq(rr.total, 470000); eq(rr.dry, 7);
eq(rr.days[9].balance, 1000000); eq(rr.days[8].balance, 1050000);           // end of the 9th: before the 10th's 50.00
eq(rr.days[7].balance, 1350000); eq(rr.days[3].balance, 1750000 - 2000000); // before payday
const yd = L.yearOfDays(tx, acc, T, 'rta');
eq(yd.rows.length, 12); eq(yd.rows[11].month, '2026-12-01'); eq(yd.rows[0].month, '2026-01-01');
eq(yd.rows[11].cells[9].spent, 50000); eq(yd.rows[11].cells[20].future, true); eq(yd.rows[11].cells[7].size, 1);
const pt = L.petals([{month:'2026-12-01', activity:-500000, income:2000000, budgeted:1}, {month:'2026-11-01', activity:-900000, income:0},
                     {month:'2026-10-01', activity:-300000, income:0}], T);
eq(pt.months.length, 12); eq(pt.months[11].now, true); eq(pt.top.month, '2026-11-01'); eq(pt.calm.month, '2026-10-01'); eq(pt.avg, 600000);
const st = L.strata(tx, acc, T);
eq(st.cols.length, 12); eq(st.cols[11].cash, 1000000); eq(st.cols[11].loans, -8000000);
eq(st.cols[10].date, '2026-11-30'); eq(st.cols[10].cash, 1000000 + 50000 + 300000 + 400000 - 2000000);
eq(st.cols[10].loans, -8400000); eq(st.cols[10].savings, 4700000); eq(st.cols[10].cards, -180000);
eq(st.layers, ['cash', 'savings', 'cards', 'loans']);
const cn = L.canal({income: 1000000, categories: [
  {id:'1', category_group_id:'g1', category_group_name:'Bills', name:'Rent', activity:-600000, balance:0, budgeted:600000},
  {id:'2', category_group_id:'g2', category_group_name:'Everyday', name:'Food', activity:-250000, balance:0, budgeted:0},
  {id:'3', category_group_id:'g2', category_group_name:'Everyday', name:'Fun', activity:-50000, balance:0, budgeted:0},
  {id:'4', category_group_id:'g6', category_group_name:'Credit Card Payments', name:'Visa', activity:-70000, balance:0, budgeted:0, internal:false}]});
eq(cn.flows.map(f => f.name), ['Bills', 'Everyday']); eq(cn.spent, 900000); eq(cn.kept, 100000); eq(cn.flows[1].cats[0].name, 'Food');
console.log('logic.js reports: all checks passed');
}

// ---- the cover
{
const mon = {month:'2026-12-01', to_be_budgeted:212650, income:4900000, activity:-2600000, categories:[
  {id:'p', category_group_id:'g1', category_group_name:'Bills', name:'Phone', balance:-3500, budgeted:45000, activity:-48500, goal_type:'NEED', goal_day:12, goal_cadence:1},
  {id:'g', category_group_id:'g2', category_group_name:'Everyday', name:'Groceries', balance:387560, budgeted:600000, activity:-212440, goal_under_funded:50000, goal_type:'NEED', goal_cadence:1},
  {id:'d', category_group_id:'g2', category_group_name:'Everyday', name:'Dining', balance:153900, budgeted:250000, activity:-96100}]};
const txt = l => l.parts.map(p => typeof p === 'string' ? p : p.t).join('');
const cl = L.coverLines(mon, {cf:L.USD, approve:2, daysLeft:30});
eq(cl.map(txt), ['$212.65 is waiting for a job.', 'Phone ran $3.50 over.', 'Two purchases to look over.', 'Groceries wants $50 more by the 31st.', 'Everyday has $541.46 for the 30 days ahead.']);
eq(cl[1].kind, 'cover'); eq(cl[3].parts[1].c, 'ochre');
const calm = L.coverLines({month:'2026-12-01', to_be_budgeted:0, categories:[mon.categories[2]]}, {cf:L.USD, approve:0, daysLeft:1});
eq(calm.map(txt), ['Nothing needs you this month.', 'Everyday has $153.90 for the last day.']);
const closed = L.coverLines(mon, {cf:L.USD, closed:true, still:11});
eq(closed.map(txt), ['$4,900 came in and $2,600 went out.', 'Phone ended $3.50 over.', '11 days with nothing spent.']);
eq(L.stillDays([{date:'2026-11-03', account_id:'c', amount:-1}], [{id:'c', on_budget:true}], '2026-11-01', new Date(2026, 11, 2), '', '2026-11-01'), 29);
eq(L.stillDays([], [], '2026-10-01', new Date(2026, 11, 2), '', '2026-11-01'), -1);
console.log('logic.js cover: all checks passed');
}

// splits
{
eq(L.splitLeft(5000, []), 5000);
eq(L.splitLeft(5000, [{cents: 3000}, {cents: 2000}]), 0);
eq(L.splitLeft(5000, [{cents: 3000}]), 2000);
eq(L.splitLeft(0, null), 0);
console.log('logic.js splits: all checks passed');
}

// ---- 1.4.1 bug sweep
{
// a payee named like an Object property still counts
eq(L.payeeChoices([{id:'1', date:'2026-11-30', payee_name:'Constructor', amount:-1}, {id:'2', date:'2026-11-29', payee_name:'constructor', amount:-1}], [], '', 'chk').map(p => [p.name, p.count]), [['Constructor', 2]]);
// a split counts its lines: a transfer to savings or a line to Ready to Assign is not spending
const onb = [{id:'chk', on_budget:true}, {id:'sav', on_budget:true}];
const sp = {id:'s', date:'2026-12-01', account_id:'chk', amount:-130000, category_id:null, subtransactions:[
  {id:'s1', amount:-30000, category_id:'groc'}, {id:'s2', amount:-100000, transfer_account_id:'sav'}, {id:'s3', amount:-5, category_id:'x', deleted:true}]};
eq(L.spentOf(sp, {chk:true, sav:true}, 'rta'), 30000);
const pay = {id:'p', account_id:'chk', amount:250000, subtransactions:[{id:'p1', amount:200000, category_id:'rta'}, {id:'p2', amount:50000, category_id:'groc'}]};
eq(L.incomeOf(pay, {chk:true}, 'rta'), 200000);
eq(L.categoryOf({subtransactions:[{id:'a'}, {id:'b', deleted:true}]}), 'Split (1)');
// strata: an overdrawn checking account doesn't let savings run off the top
const st = L.strata([], [{id:'c', type:'checking', on_budget:true, balance:-50000}, {id:'s', type:'savings', on_budget:true, balance:400000}], new Date(2026, 11, 2));
eq(st.up, 400000);
// a repeating entry dated in the past schedules its first future date, never a past one
eq(L.nextFuture({date_first:'2026-10-05', date_next:'2026-10-05', frequency:'monthly'}, '2026-12-02'), '2026-12-05');
eq(L.nextFuture({date_first:'2026-10-01', date_next:'2026-10-01', frequency:'monthly'}, '2026-12-02'), '2027-01-01');
eq(L.nextFuture({date_first:'2026-12-02', date_next:'2026-12-02', frequency:'weekly'}, '2026-12-02'), '2026-12-09');
eq(L.nextFuture({date_next:'2026-10-05', frequency:'never'}, '2026-12-02'), '');
// captions.json, however it was typed
eq(L.cleanCaptions({'12': 'Phainopepla', '1': 'Snow', '03': 'Ocotillo', '13': 'no', 'x': 'no', '5': 7}), {'12': 'Phainopepla', '01': 'Snow', '03': 'Ocotillo'});
eq(L.cleanCaptions(null), {}); eq(L.cleanCaptions(['a']), {}); eq(L.cleanCaptions('12'), {});
console.log('logic.js 1.4.1: all checks passed');
}
