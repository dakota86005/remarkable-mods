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
eq(L.needsYou(mon, 2, null, 3).map(n => n.kind), ['cover','approve','more']);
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
