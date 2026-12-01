# A tiny stand-in for api.ynab.com/v1 with made-up sample data (never real budgets).
#   python3 fake_ynab.py <port> [token]
import json, sys, datetime, re
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(sys.argv[1]); TOKEN = sys.argv[2] if len(sys.argv) > 2 else 'sample-token-0123456789abcdef0123456789'
today = datetime.date.today(); m0 = today.replace(day=1)
USD = dict(iso_code='USD', example_format='123,456.78', decimal_digits=2, decimal_separator='.', symbol_first=True,
           group_separator=',', currency_symbol='$', display_symbol=True)
PLANS = [dict(id='p1', name='Household', last_modified_on=today.isoformat() + 'T08:00:00Z', currency_format=USD),
         dict(id='p2', name='Side studio', last_modified_on='2026-06-02T08:00:00Z', currency_format=USD)]
D = lambda x: int(round(x * 1000))
n = 0
def cat(group, gid, name, assigned, activity, avail=None, **goal):
    global n; n += 1
    c = dict(id='c%d' % n, category_group_id=gid, category_group_name=group, name=name, hidden=False, internal=False,
             note=goal.pop('note', None), budgeted=D(assigned), activity=D(activity),
             balance=D(avail if avail is not None else assigned + activity), deleted=False, goal_type=None)
    c.update(goal); return c
def need(t, day=None, refill=True, under=0):
    return dict(goal_type='NEED', goal_target=D(t), goal_needs_whole_amount=not refill, goal_cadence=1, goal_cadence_frequency=1,
                goal_day=day, goal_under_funded=D(under))
CATS = [
  cat('Internal Master Category', 'g0', 'Inflow: Ready to Assign', 0, 0, internal=True),
  cat('Bills', 'g1', 'Rent', 1800, -1800, **need(1800, 1)),
  cat('Bills', 'g1', 'Electric', 140, 0, **need(140, 9)),
  cat('Bills', 'g1', 'Water', 60, 0, note='City water, around the 17th.', **need(60, 17)),
  cat('Bills', 'g1', 'Internet', 70, -70, **need(70, 23)),
  cat('Bills', 'g1', 'Phone', 45, -48.5, **need(45, 12)),
  cat('Everyday', 'g2', 'Groceries', 600, -212.44, **need(650, None, True, 50)),
  cat('Everyday', 'g2', 'Dining Out & Coffee', 250, -96.10, note='Coffee adds up fast.', **need(250)),
  cat('Everyday', 'g2', 'Gas & Transit', 160, -41.02, **need(160)),
  cat('Everyday', 'g2', 'Household', 120, -14.99, **need(120)),
  cat('Everyday', 'g2', 'Pets', 50, 0, **need(50)),
  cat('Everyday', 'g2', 'Health', 80, 0),
  cat('Lifestyle', 'g3', 'Books & Paper', 40, -22.00),
  cat('Lifestyle', 'g3', 'Fun', 100, -31.75, **need(100)),
  cat('Lifestyle', 'g3', 'Subscriptions', 64, -64),
  cat('True Expenses', 'g4', 'Car Maintenance', 75, 0, 410, goal_type='MF', goal_target=D(75)),
  cat('True Expenses', 'g4', 'Gifts & Holidays', 300, -122.30, 515.70, goal_type='MF', goal_target=D(100)),
  cat('True Expenses', 'g4', 'Annual Fees', 25, 0, 180, goal_type='MF', goal_target=D(25)),
  cat('Goals', 'g5', 'Emergency Fund', 300, 0, 6240, goal_type='TBD', goal_target=D(12000), goal_target_date='2027-09-30', goal_overall_left=D(5760)),
  cat('Goals', 'g5', 'Desert Trip', 0, 0, 0, goal_type='TBD', goal_target=D(1500), goal_target_date='2027-04-01', goal_under_funded=D(125), goal_overall_left=D(1500)),
  cat('Credit Card Payments', 'g6', 'Sample Visa', 0, 186.40, 186.40),
]
ACCTS = [
  dict(id='a1', name='Checking', type='checking', on_budget=True, closed=False, balance=D(3402.18), cleared_balance=D(3480.30), uncleared_balance=D(-78.12), last_reconciled_at=(today - datetime.timedelta(days=20)).isoformat() + 'T12:00:00Z', direct_import_linked=True, deleted=False, transfer_payee_id='tp1'),
  dict(id='a2', name='Savings', type='savings', on_budget=True, closed=False, balance=D(6240), cleared_balance=D(6240), uncleared_balance=0, deleted=False, transfer_payee_id='tp2'),
  dict(id='a3', name='Sample Visa', type='creditCard', on_budget=True, closed=False, balance=D(-186.40), cleared_balance=D(-150.00), uncleared_balance=D(-36.40), direct_import_in_error=True, deleted=False, transfer_payee_id='tp3'),
  dict(id='a4', name='Car Loan', type='autoLoan', on_budget=False, closed=False, balance=D(-8120), cleared_balance=D(-8120), uncleared_balance=0, deleted=False, transfer_payee_id='tp4'),
]
def day(k): return (today - datetime.timedelta(days=k)).isoformat()
tn = 0
def tx(k, acct, payee, amount, cat=None, cleared='cleared', approved=True, memo=None, flag=None, subs=None):
    global tn; tn += 1
    a = next(x for x in ACCTS if x['id'] == acct)
    c = next((x for x in CATS if x['name'] == cat), None) if cat else None
    return dict(id='t%d' % tn, date=day(k), amount=D(amount), memo=memo, cleared=cleared, approved=approved, flag_color=flag,
                account_id=acct, account_name=a['name'], payee_name=payee, category_id=c['id'] if c else None,
                category_name=c['name'] if c else ('Split' if subs else None), deleted=False, subtransactions=subs or [])
TX = [
  tx(0, 'a3', 'Corner Bakery', -8.75, None, 'uncleared', False),
  tx(0, 'a1', 'Sprouts', -64.20, 'Groceries', 'uncleared', False),
  tx(1, 'a3', 'Bookshop on Mill', -22.00, 'Books & Paper', 'uncleared', True, 'Field guide', 'purple'),
  tx(1, 'a1', 'SRP', -138.00, 'Electric', 'cleared'),
  tx(2, 'a1', 'Employer', 2450.00, 'Inflow: Ready to Assign', 'cleared', True, 'Paycheck'),
  tx(3, 'a1', 'Target', -58.40, None, 'cleared', True, None, 'orange',
     [dict(id='s1', transaction_id='t', amount=D(-43.41), category_id=CATS[9]['id'], category_name='Household', deleted=False, memo='Towels'),
      dict(id='s2', transaction_id='t', amount=D(-14.99), category_id=CATS[6]['id'], category_name='Groceries', deleted=False)]),
  tx(4, 'a1', 'Shell', -41.02, 'Gas & Transit', 'cleared'),
  tx(5, 'a3', 'Cartel Coffee', -6.10, 'Dining Out & Coffee', 'reconciled'),
  tx(6, 'a1', 'Landlord', -1800, 'Rent', 'reconciled', True, 'December'),
  tx(9, 'a2', 'Transfer : Checking', 300, None, 'cleared'),
  tx(12, 'a1', 'Trader Joe’s', -148.04, 'Groceries', 'reconciled'),
]
TX[-2]['transfer_account_id'] = 'a1'

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.send(401, dict(error=dict(id='401', name='unauthorized', detail='Unauthorized')))
        u = urlparse(self.path); q = parse_qs(u.query); p = u.path
        know = int(q.get('last_knowledge_of_server', ['0'])[0])
        if p == '/v1/plans': return self.send(200, dict(data=dict(plans=PLANS, default_plan=PLANS[0])))
        m = re.match(r'/v1/plans/(\w+)/months/([\w-]+)$', p)
        if m:
            mon = m0.isoformat() if m.group(2) == 'current' else m.group(2)
            scale = 1 if mon == m0.isoformat() else 0.8
            cats = [dict(c, activity=int(c['activity'] * scale)) for c in CATS]
            return self.send(200, dict(data=dict(month=dict(month=mon, note=None, income=D(4900), budgeted=D(4430), activity=D(-2618.6),
                                                           to_be_budgeted=D(212.65), age_of_money=34, deleted=False, categories=cats))))
        if re.match(r'/v1/plans/\w+/accounts$', p):
            return self.send(200, dict(data=dict(accounts=[] if know else ACCTS, server_knowledge=100)))
        m = re.match(r'/v1/plans/\w+/accounts/(\w+)/transactions$', p)
        if m:
            old = [tx(40, m.group(1), 'Older Payee %d' % i, -10 * i, 'Fun', 'reconciled') for i in range(1, 4)]
            return self.send(200, dict(data=dict(transactions=[t for t in TX if t['account_id'] == m.group(1)] + old, server_knowledge=100)))
        if re.match(r'/v1/plans/\w+/transactions$', p):
            return self.send(200, dict(data=dict(transactions=[] if know else TX, server_knowledge=100)))
        self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))

HTTPServer(('127.0.0.1', PORT), H).serve_forever()
