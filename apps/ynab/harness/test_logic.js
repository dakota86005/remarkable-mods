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
