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
# Scheduled bills and paydays for the Due column and the register's Coming rows.
def ahead(k): return (today + datetime.timedelta(days=k)).isoformat()
def cid(name): return next(x['id'] for x in CATS if x['name'] == name)
SCHED = [
  dict(id='st1', date_first=ahead(4), date_next=ahead(4), frequency='monthly', amount=D(-60), payee_name='City Water', account_id='a1', account_name='Checking', category_id=cid('Water'), category_name='Water', deleted=False, memo=None, flag_color=None),
  dict(id='st2', date_first=ahead(9), date_next=ahead(9), frequency='monthly', amount=D(-45), payee_name='Mint Mobile', account_id='a3', account_name='Sample Visa', category_id=cid('Phone'), category_name='Phone', deleted=False, memo=None, flag_color=None),
  dict(id='st3', date_first=ahead(6), date_next=ahead(6), frequency='everyOtherWeek', amount=D(2450), payee_name='Employer', account_id='a1', account_name='Checking', category_id=cid('Inflow: Ready to Assign'), category_name='Inflow: Ready to Assign', deleted=False, memo='Paycheck', flag_color=None),
  dict(id='st4', date_first=ahead(30), date_next=ahead(30), frequency='monthly', amount=D(-1800), payee_name='Landlord', account_id='a1', account_name='Checking', category_id=cid('Rent'), category_name='Rent', deleted=False, memo=None, flag_color=None),
]
RTA = [D(212.65)]
# Failure switches, set by the scenarios with POST /_control (JSON). drop_replies: apply the next n
# budget writes but cut the connection before answering (a reply lost on the way back);
# reject_cats: category ids whose writes YNAB refuses (404); fail_next: answer the next n requests with this status.
CTL = dict(drop_replies=0, reject_cats=[], fail_next=0, fail_status=503)
LOG = []
KNOW = [100]
def year_for(c):
    # twelve months of made-up spending for one category, for the year strip
    out = []; base = max(20, -c['activity'] / 1000 or c['budgeted'] / 1000 or 40)
    for k in range(1, 12):
        d = (m0 - datetime.timedelta(days=1)).replace(day=1)
        for _ in range(k - 1): d = (d - datetime.timedelta(days=1)).replace(day=1)
        amt = -round(base * (0.6 + ((k * 37) % 9) / 10.0), 2)
        out.append(dict(id='y%s_%d' % (c['id'], k), date=d.replace(day=10).isoformat(), amount=D(amt), memo=None, cleared='reconciled', approved=True, flag_color=None, account_id='a1', account_name='Checking', payee_name='Earlier purchase', category_id=c['id'], category_name=c['name'], deleted=False, subtransactions=[]))
    return out

GONE = []
# A year of made-up history before the recent transactions, for the reports (deterministic).
def history():
    out = []; k = 0
    start = today - datetime.timedelta(days=372); stop = today - datetime.timedelta(days=13)
    d = start
    def add(day, acct, payee, amt, catname=None, transfer=None):
        nonlocal k; k += 1
        a = next(x for x in ACCTS if x['id'] == acct); c = next((x for x in CATS if x['name'] == catname), None) if catname else None
        out.append(dict(id='h%d' % k, date=day.isoformat(), amount=D(amt), memo=None, cleared='reconciled', approved=True, flag_color=None,
                        account_id=acct, account_name=a['name'], payee_name=payee, category_id=c['id'] if c else None,
                        category_name=c['name'] if c else None, deleted=False, subtransactions=[], transfer_account_id=transfer))
    i = 0
    while d <= stop:
        i += 1; mo = d.month; wave = 1 + 0.35 * ((mo * 7) % 5 - 2) / 2          # some months heavier than others
        if d.day == 1: add(d, 'a1', 'Landlord', -1800, 'Rent')
        if d.day == 9: add(d, 'a1', 'SRP', -(95 + (mo * 13) % 60), 'Electric')
        if d.day == 15: add(d, 'a1', 'Transfer : Sample Visa', -(420 + (mo * 37) % 180), None, 'a3'); add(d, 'a3', 'Transfer : Checking', 420 + (mo * 37) % 180, None, 'a1')
        if d.day == 20: add(d, 'a1', 'Transfer : Car Loan', -400, 'Car Maintenance', 'a4'); add(d, 'a4', 'Transfer : Checking', 400, None, 'a1')
        if d.day == 25: add(d, 'a1', 'Transfer : Savings', -300, None, 'a2'); add(d, 'a2', 'Transfer : Checking', 300, None, 'a1')
        if i % 14 == 3: add(d, 'a1', 'Employer', 1900, 'Inflow: Ready to Assign')
        if i % 4 == 1: add(d, 'a1', 'Sprouts', -round((48 + (i * 29) % 70) * wave, 2), 'Groceries')
        if i % 3 == 0: add(d, 'a3', 'Cartel Coffee', -round(4.5 + (i % 5) * 1.3, 2), 'Dining Out & Coffee')
        if i % 7 == 2: add(d, 'a1', 'Shell', -round(34 + (i * 11) % 18, 2), 'Gas & Transit')
        if i % 11 == 5: add(d, 'a3', 'Bookshop on Mill', -round((14 + (i * 7) % 30) * wave, 2), 'Books & Paper')
        if i % 17 == 8: add(d, 'a3', 'Target', -round((40 + (i * 13) % 90) * wave, 2), 'Household')
        if mo == 12 and d.day in (5, 12, 19): add(d, 'a3', 'Gift shop', -round(60 + d.day * 3, 2), 'Gifts & Holidays')
        d += datetime.timedelta(days=1)
    return out
HIST = history()
def month_list():
    out = []
    for k in range(13):
        mm = m0
        for _ in range(k): mm = (mm - datetime.timedelta(days=1)).replace(day=1)
        act = sum(t['amount'] for t in HIST + TX if t['date'][:7] == mm.isoformat()[:7] and t['amount'] < 0 and not (t.get('transfer_account_id') in ('a1', 'a2', 'a3')))
        inc = sum(t['amount'] for t in HIST + TX if t['date'][:7] == mm.isoformat()[:7] and t['payee_name'] == 'Employer')
        out.append(dict(month=mm.isoformat(), note=None, income=inc, budgeted=D(4430), activity=act, to_be_budgeted=0, age_of_money=30 + k % 5, deleted=False))
    return out
def move(a, amt, cleared):
    a['balance'] += amt
    if cleared == 'uncleared': a['uncleared_balance'] += amt
    else: a['cleared_balance'] += amt
    KNOW[0] += 1; a['_k'] = KNOW[0]
FREQ = {'never', 'daily', 'weekly', 'everyOtherWeek', 'twiceAMonth', 'every4Weeks', 'monthly', 'everyOtherMonth', 'every3Months',
        'every4Months', 'twiceAYear', 'yearly', 'everyOtherYear'}
def sched_bad(f):
    if not f.get('account_id') or not f.get('date'): return 'account_id and date are required'
    if f['date'] <= today.isoformat(): return 'date must be in the future'
    if f['date'] > (today + datetime.timedelta(days=5 * 366)).isoformat(): return 'date no more than 5 years ahead'
    if f.get('frequency', 'never') not in FREQ: return 'frequency'
    if not any(a['id'] == f['account_id'] for a in ACCTS): return 'account'
def sched_from(f, base):
    a = next(x for x in ACCTS if x['id'] == f['account_id'])
    c = next((x for x in CATS if x['id'] == f.get('category_id')), None)
    tr = next((x for x in ACCTS if x['transfer_payee_id'] == f.get('payee_id')), None) if f.get('payee_id') else None
    KNOW[0] += 1
    return dict(base, date_next=f['date'], frequency=f.get('frequency', 'never'), amount=int(f.get('amount', 0)), memo=f.get('memo'),
                flag_color=f.get('flag_color'), payee_name='Transfer : ' + tr['name'] if tr else f.get('payee_name'), account_id=a['id'],
                account_name=a['name'], category_id=c['id'] if c else None, category_name=c['name'] if c else None,
                transfer_account_id=tr['id'] if tr else None, deleted=False, _k=KNOW[0])

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code)
        self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def failing(self):
        if CTL['fail_next'] > 0:
            CTL['fail_next'] -= 1
            self.send(CTL['fail_status'], dict(error=dict(id=str(CTL['fail_status']), name='unavailable', detail='Try again later')))
            return True
        return False
    def do_POST(self):
        if self.path == '/_control':
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            for cid, v in body.pop('set_budget', {}).items():        # someone changes it on the phone
                c = next(x for x in CATS if x['id'] == cid); d = v - c['budgeted']; c['budgeted'] = v; c['balance'] += d; RTA[0] -= d
            for aid, d in body.pop('bump_cleared', {}).items():     # something clears at the bank meanwhile
                move(next(x for x in ACCTS if x['id'] == aid), d, 'cleared')
            CTL.update(body)
            return self.send(200, dict(ok=True, log=LOG))
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.send(401, dict(error=dict(id='401', name='unauthorized', detail='Unauthorized')))
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
        p = urlparse(self.path).path
        LOG.append('POST ' + p + ' ' + json.dumps(body))
        if self.failing(): return
        if re.match(r'/v1/plans/\w+/transactions$', p):
            f = body.get('transaction')
            if not f: return self.send(400, dict(error=dict(id='400', name='bad_request', detail='transaction required')))
            if f['date'] > today.isoformat():
                return self.send(400, dict(error=dict(id='400', name='bad_request', detail='date must not be in the future')))
            if f.get('import_id'):
                if len(f['import_id']) > 36: return self.send(400, dict(error=dict(id='400', name='bad_request', detail='import_id too long')))
                if any(t.get('import_id') == f['import_id'] and t['account_id'] == f['account_id'] for t in TX):
                    return self.send(409, dict(error=dict(id='409', name='conflict', detail='same import_id on the account')))
            if f.get('cleared', 'uncleared') not in ('cleared', 'uncleared', 'reconciled'): return self.send(400, dict(error=dict(id='400', name='bad_request', detail='cleared')))
            a = next((x for x in ACCTS if x['id'] == f['account_id']), None)
            if not a: return self.send(404, dict(error=dict(id='404', name='not_found', detail='account')))
            global tn; tn += 1
            c = next((x for x in CATS if x['id'] == f.get('category_id')), None)
            pay = f.get('payee_name')
            tr = None
            if f.get('payee_id'):
                tr = next((x for x in ACCTS if x['transfer_payee_id'] == f['payee_id']), None)
                pay = 'Transfer : ' + tr['name'] if tr else 'Payee'
            subs = f.get('subtransactions') or []
            if subs:
                # YNAB: the lines must add up to the amount, and the parent then has no category of its own
                if sum(int(x['amount']) for x in subs) != int(f['amount']):
                    return self.send(400, dict(error=dict(id='400', name='bad_request', detail='subtransaction amounts must add up to the transaction amount')))
                if any(not next((y for y in CATS if y['id'] == x.get('category_id')), None) for x in subs):
                    return self.send(404, dict(error=dict(id='404', name='not_found', detail='subtransaction category')))
                c = None
            t = dict(id='t%d' % tn, date=f['date'], amount=int(f['amount']), memo=f.get('memo'), cleared=f.get('cleared', 'uncleared'),
                     approved=bool(f.get('approved')), flag_color=f.get('flag_color'), account_id=a['id'], account_name=a['name'],
                     payee_name=pay, category_id=c['id'] if c else None, category_name=c['name'] if c else ('Split' if subs else None), deleted=False,
                     subtransactions=[], import_id=f.get('import_id'), transfer_account_id=tr['id'] if tr else None)
            for i, x in enumerate(subs):
                sc = next(y for y in CATS if y['id'] == x['category_id'])
                t['subtransactions'].append(dict(id='s%d_%d' % (tn, i), transaction_id=t['id'], amount=int(x['amount']), memo=x.get('memo'),
                                                 category_id=sc['id'], category_name=sc['name'], deleted=False))
                if sc['name'] != 'Inflow: Ready to Assign': sc['activity'] += int(x['amount']); sc['balance'] += int(x['amount'])
                else: RTA[0] += int(x['amount'])
            TX.append(t); move(a, t['amount'], t['cleared'])
            if c and c['name'] != 'Inflow: Ready to Assign': c['activity'] += t['amount']; c['balance'] += t['amount']
            elif c: RTA[0] += t['amount']
            KNOW[0] += 1; t['_k'] = KNOW[0]
            if CTL['drop_replies'] > 0:
                CTL['drop_replies'] -= 1; self.close_connection = True
                try: self.connection.shutdown(2)
                except OSError: pass
                return
            return self.send(201, dict(data=dict(transaction_ids=[t['id']], transaction=t, server_knowledge=KNOW[0])))
        if re.match(r'/v1/plans/\w+/scheduled_transactions$', p):
            f = body.get('scheduled_transaction') or {}
            err = sched_bad(f)
            if err: return self.send(400, dict(error=dict(id='400', name='bad_request', detail=err)))
            x = sched_from(f, dict(id='st%d' % (len(SCHED) + len(GONE) + 10), date_first=f['date']))
            SCHED.append(x)
            return self.send(201, dict(data=dict(scheduled_transaction=x)))
        self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))
    def do_PUT(self):
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.send(401, dict(error=dict(id='401', name='unauthorized', detail='Unauthorized')))
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
        p = urlparse(self.path).path
        LOG.append('PUT ' + p + ' ' + json.dumps(body))
        if self.failing(): return
        m = re.match(r'/v1/plans/\w+/scheduled_transactions/(\w+)$', p)
        if m:
            x = next((y for y in SCHED if y['id'] == m.group(1)), None)
            if not x: return self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))
            f = body.get('scheduled_transaction') or {}
            err = sched_bad(f)                         # a full body, like the real PUT
            if err: return self.send(400, dict(error=dict(id='400', name='bad_request', detail=err)))
            x.update(sched_from(f, dict(id=x['id'], date_first=x['date_first'])))
            return self.send(200, dict(data=dict(scheduled_transaction=x)))
        self.send(405, dict(error=dict(id='405', name='method_not_allowed', detail='Not used by the app')))
    def do_DELETE(self):
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.send(401, dict(error=dict(id='401', name='unauthorized', detail='Unauthorized')))
        p = urlparse(self.path).path
        LOG.append('DELETE ' + p)
        if self.failing(): return
        m = re.match(r'/v1/plans/\w+/scheduled_transactions/(\w+)$', p)
        if m:
            x = next((y for y in SCHED if y['id'] == m.group(1)), None)
            if not x: return self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))
            SCHED.remove(x); KNOW[0] += 1; x['deleted'] = True; x['_k'] = KNOW[0]; GONE.append(x)
            return self.send(200, dict(data=dict(scheduled_transaction=x)))
        self.send(405, dict(error=dict(id='405', name='method_not_allowed', detail='Not used by the app')))
    def do_GET(self):
        LOG.append('GET ' + self.path)
        if self.path == '/_control': return self.send(200, dict(ctl=CTL, log=LOG, cats={c['id']: c['budgeted'] for c in CATS}, rta=RTA[0], tx=TX, sched=SCHED, accts=ACCTS, goals={c['id']: [c.get('goal_type'), c.get('goal_target'), c.get('goal_cadence')] for c in CATS}))
        if self.failing(): return
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.send(401, dict(error=dict(id='401', name='unauthorized', detail='Unauthorized')))
        u = urlparse(self.path); q = parse_qs(u.query); p = u.path
        know = int(q.get('last_knowledge_of_server', ['0'])[0])
        if p == '/v1/plans': return self.send(200, dict(data=dict(plans=PLANS, default_plan=PLANS[0])))
        if re.match(r'/v1/plans/\w+/months$', p): return self.send(200, dict(data=dict(months=month_list(), server_knowledge=KNOW[0])))
        m = re.match(r'/v1/plans/(\w+)/months/([\w-]+)$', p)
        if m:
            # Like the real API "current" works, but it means the UTC month; the app must never rely on it.
            if m.group(2) == 'current': return self.send(400, dict(error=dict(id='400', name='bad_request', detail='harness: ask for an explicit month')))
            mon = m.group(2)
            scale = 1 if mon == m0.isoformat() else 0.8
            cats = [dict(c, activity=int(c['activity'] * scale)) for c in CATS]
            return self.send(200, dict(data=dict(month=dict(month=mon, note=None, income=D(4900), budgeted=D(4430), activity=D(-2618.6),
                                                           to_be_budgeted=RTA[0], age_of_money=34, deleted=False, categories=cats))))
        if re.match(r'/v1/plans/\w+/accounts$', p):
            return self.send(200, dict(data=dict(accounts=[a for a in ACCTS if a.get('_k', 0) > know] if know else ACCTS, server_knowledge=KNOW[0])))
        m = re.match(r'/v1/plans/\w+/accounts/(\w+)$', p)
        if m:
            a = next((x for x in ACCTS if x['id'] == m.group(1)), None)
            return self.send(200, dict(data=dict(account=a))) if a else self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))
        m = re.match(r'/v1/plans/\w+/accounts/(\w+)/transactions$', p)
        if m:
            if 'since_date' not in q:          # every transaction on the account (a reconcile reads this)
                return self.send(200, dict(data=dict(transactions=[t for t in TX if t['account_id'] == m.group(1)], server_knowledge=KNOW[0])))
            old = [tx(40, m.group(1), 'Older Payee %d' % i, -10 * i, 'Fun', 'reconciled') for i in range(1, 4)]
            return self.send(200, dict(data=dict(transactions=[t for t in TX if t['account_id'] == m.group(1)] + old, server_knowledge=KNOW[0])))
        if re.match(r'/v1/plans/\w+/transactions$', p):
            if know and 'since_date' in q: return self.send(400, dict(error=dict(id='400', name='bad_request', detail='harness: a delta read takes every change, no since_date')))
            if not know and q.get('since_date', [''])[0] < (m0 - datetime.timedelta(days=40)).isoformat():   # a year, for the reports
                since = q['since_date'][0]
                return self.send(200, dict(data=dict(transactions=[t for t in HIST if t['date'] >= since] + TX, server_knowledge=KNOW[0])))
            since = q.get('since_date', [''])[0]           # a full read: the made-up history from that date, then the recent lines
            return self.send(200, dict(data=dict(transactions=[t for t in TX if t.get('_k', 0) > know] if know else [t for t in HIST if t['date'] >= since] + TX, server_knowledge=KNOW[0])))
        if re.match(r'/v1/plans/\w+/scheduled_transactions$', p):
            return self.send(200, dict(data=dict(scheduled_transactions=[x for x in SCHED + GONE if x.get('_k', 0) > know] if know else SCHED, server_knowledge=KNOW[0])))
        m = re.match(r'/v1/plans/\w+/months/[\w-]+/categories/(\w+)$', p)
        if m:
            c = next((x for x in CATS if x['id'] == m.group(1)), None)
            return self.send(200, dict(data=dict(category=c))) if c else self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))
        m = re.match(r'/v1/plans/\w+/categories/(\w+)/transactions$', p)
        if m:
            c = next((x for x in CATS if x['id'] == m.group(1)), None)
            if not c: return self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))
            mine = [t for t in TX if t['category_id'] == c['id']] + [dict(s, date=t['date'], payee_name=t['payee_name'], account_id=t['account_id'], account_name=t['account_name'], cleared=t['cleared'], approved=t['approved'], flag_color=None, subtransactions=[]) for t in TX for s in t['subtransactions'] if s['category_id'] == c['id']]
            return self.send(200, dict(data=dict(transactions=mine + year_for(c), server_knowledge=100)))
        self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))

    def do_PATCH(self):
        if self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            return self.send(401, dict(error=dict(id='401', name='unauthorized', detail='Unauthorized')))
        body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
        p = urlparse(self.path).path
        LOG.append('PATCH ' + p + ' ' + json.dumps(body))
        if self.failing(): return
        m = re.match(r'/v1/plans/\w+/months/([\w-]+)/categories/(\w+)$', p)
        if m:
            c = next((x for x in CATS if x['id'] == m.group(2)), None)
            if not c or c['id'] in CTL['reject_cats']: return self.send(404, dict(error=dict(id='404', name='not_found', detail='Category not found')))
            nb = int(body['category']['budgeted']); d = nb - c['budgeted']
            if m.group(1) == m0.isoformat():
                c['budgeted'] = nb; c['balance'] += d; RTA[0] -= d
            if CTL['drop_replies'] > 0:
                CTL['drop_replies'] -= 1
                self.close_connection = True
                try: self.connection.shutdown(2)
                except OSError: pass
                return
            return self.send(200, dict(data=dict(category=c, server_knowledge=KNOW[0])))
        m = re.match(r'/v1/plans/\w+/categories/(\w+)$', p)
        if m:
            c = next((x for x in CATS if x['id'] == m.group(1)), None)
            if not c or c['id'] in CTL['reject_cats']: return self.send(404, dict(error=dict(id='404', name='not_found', detail='Category not found')))
            f = body.get('category') or {}
            if 'goal_target' in f:
                g = f['goal_target']
                if g is None: c.update(goal_type=None, goal_target=0, goal_under_funded=0, goal_target_date=None, goal_cadence=None)
                else:
                    if g < 0: return self.send(400, dict(error=dict(id='400', name='bad_request', detail='goal_target must not be negative')))
                    if not c.get('goal_type'): c.update(goal_type='NEED', goal_cadence=1, goal_cadence_frequency=1, goal_day=None, goal_needs_whole_amount=False)
                    c['goal_target'] = int(g)
                    fq = f.get('goal_frequency')
                    if fq == 'weekly': c.update(goal_cadence=2, goal_day=c.get('goal_day') or 0)
                    elif fq == 'monthly': c.update(goal_cadence=1)
                    elif fq: return self.send(400, dict(error=dict(id='400', name='bad_request', detail='goal_frequency')))
                    if c['goal_type'] == 'NEED': c['goal_under_funded'] = max(0, c['goal_target'] - c['budgeted'])
            KNOW[0] += 1
            return self.send(200, dict(data=dict(category=c, server_knowledge=KNOW[0])))
        # Real YNAB: a single transaction is only GET, PUT or DELETE; PATCH is the bulk path below.
        if re.match(r'/v1/plans/\w+/transactions/(\w+)$', p):
            return self.send(405, dict(error=dict(id='405', name='method_not_allowed', detail='PATCH is only on /transactions')))
        if re.match(r'/v1/plans/\w+/transactions$', p):
            out = []
            for f in body.get('transactions', []):
                t = next((x for x in TX if x['id'] == f.get('id')), None)
                if not t: return self.send(400, dict(error=dict(id='400', name='bad_request', detail='transaction not found: %s' % f.get('id'))))
                if f.get('date', '') > today.isoformat():
                    return self.send(400, dict(error=dict(id='400', name='bad_request', detail='date must not be in the future')))
                if 'cleared' in f and f['cleared'] not in ('cleared', 'uncleared', 'reconciled'):
                    return self.send(400, dict(error=dict(id='400', name='bad_request', detail='cleared')))
                a = next(x for x in ACCTS if x['id'] == t['account_id'])
                if 'amount' in f or 'cleared' in f:
                    move(a, -t['amount'], t['cleared']); move(a, int(f.get('amount', t['amount'])), f.get('cleared', t['cleared']))
                for k in ('approved', 'cleared', 'category_id', 'memo', 'flag_color', 'amount', 'date'):
                    if k in f: t[k] = f[k]
                if 'category_id' in f:
                    t['category_name'] = next((x['name'] for x in CATS if x['id'] == f['category_id']), None)
                KNOW[0] += 1; t['_k'] = KNOW[0]; out.append(t)
            return self.send(200, dict(data=dict(transaction_ids=[t['id'] for t in out], transactions=out, server_knowledge=KNOW[0])))
        self.send(404, dict(error=dict(id='404', name='not_found', detail='Not found')))

from http.server import ThreadingHTTPServer as HTTPServer
HTTPServer(('127.0.0.1', PORT), H).serve_forever()
