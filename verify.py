"""Exercise a running local server using synthetic user data; no real payments."""
import argparse
import json
import os
import uuid
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import httpx2 as httpx

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--compact', action='store_true', help='Show a concise, narration-friendly real demonstration')
parser.add_argument('--step', action='store_true', help='Pause between stages for a screen-recorded walkthrough')
args = parser.parse_args()
base = os.getenv('BASE_URL', 'http://127.0.0.1:8000')
user = 'demo_' + uuid.uuid4().hex[:12]
client = httpx.Client(base_url=base, timeout=10, trust_env=False)


def get(path):
    r = client.get(path)
    r.raise_for_status()
    return r.json()


def post(path, data, key):
    r = client.post(f'/users/{user}' + path, json=data, headers={'Idempotency-Key': key})
    r.raise_for_status()
    return r.json()


def show(label, data, summary=None):
    print('\n' + label, flush=True)
    if args.compact and summary is not None:
        print(summary, flush=True)
    else:
        print(json.dumps(data, indent=2, ensure_ascii=False), flush=True)
    if args.step:
        input('Press Enter for next stage...')


print(f'GoldFlow live HTTP demo | {base} | user={user}', flush=True)
health = get('/health')
assert health['status'] == 'ok' and health['simulation'] is True
show('1. Boot / health', health)
info = post('/chat', {'message': 'Is gold a good investment right now?'}, 'info')
assert info['type'] == 'education'
show('2. Gold information', info, info['message'])
quote = post('/chat', {'message': 'Buy gold worth 333.33 rupees'}, 'purchase_intent')
assert quote['type'] == 'confirmation_required'
assert get(f'/users/{user}/ledger') == []
q = quote['details']
show('3. Explicit simulated quote', quote,
     f'INR {q["amount_inr"]} -> {q["gold_grams"]} g @ INR {q["price_inr_per_gram"]}/g\nIntent: {quote["intent_id"]}\nLedger before confirmation: 0')
purchase = post('/chat', {'message': 'confirm ' + quote['intent_id']}, 'confirm')
assert purchase == post('/chat', {'message': 'confirm ' + quote['intent_id']}, 'confirm')
r = purchase['result']
show('4. One purchase + identical retry', purchase,
     f'Ledger ID: {r["ledger_id"]}\nINR {r["amount_inr"]} | {r["gold_grams"]} g | simulated={r["simulation"]}\nIdentical retry returned the same result; ledger contains one purchase.')
start = datetime.now(ZoneInfo('Asia/Kolkata')).date() + timedelta(days=1)
sip = post('/sips', {'amount_inr':'100','cadence':'daily','start':str(start),'confirmed':True}, 'sip')
show('5. Daily SIP created', sip,
     f'SIP ID: {sip["sip_id"]}\nINR {sip["amount_inr"]} daily | first due {sip["start_date"]} | {sip["status"]}')
due = {'as_of':str(start+timedelta(days=2))}
execution = post('/demo/run-due', due, 'execute')
assert len(execution['installments']) == 3
assert post('/demo/run-due',due,'execute_again')['installments'] == []
show('6. Three scheduled installments + retry', execution,
     '\n'.join(f'{i["due"]} | INR {i["amount_inr"]} | {i["gold_grams"]} g | {i["ledger_id"]}' for i in execution['installments']) + '\nScheduler retry: zero additional installments.')
rows = get(f'/users/{user}/ledger')
snapshot = get(f'/users/{user}/overview')
assert snapshot['total_inr']=='633.33' and snapshot['total_gold_grams']=='0.0975'
assert len(rows) == 4 and [r['kind'] for r in rows].count('purchase') == 1
show('7. User ledger', rows, '\n'.join(f'{r["kind"]:<13} INR {r["amount_inr"]:>7} | {r["gold_grams"]} g | {r["ledger_id"]}' for r in rows))
audit = get(f'/users/{user}/audit')
committed = [e['data']['ledger_id'] for e in audit if e['event']=='ledger_committed']
assert set(committed)=={r['ledger_id'] for r in rows} and len(committed)==4
lines=[]
for e in audit:
    kind,d=e['event'],e['data']
    if kind=='chat_input': detail=d['message']
    elif kind=='confirmation_requested': detail=d['intent_id']
    elif kind=='confirmed': detail=d['intent_id']
    elif kind=='ledger_committed': detail=d['ledger_id']+' | '+str(d['due'] or 'one-time')
    elif kind=='sip_created': detail=d['sip_id']
    elif kind=='retry_replayed': detail=d['route']+' / '+d['key']
    else: continue
    lines.append(f'{e["sequence"]:>3} {kind:<23} {detail}')
show('8. Trace this user through audit events', audit, '\n'.join(lines))
paused = post(f'/sips/{sip["sip_id"]}/status', {'action':'pause','confirmed':True}, 'pause')
assert paused['status']=='paused'
show('9. Pause the SIP', paused, f'{paused["sip_id"]} | {paused["status"]}')
print('\nPASS: 1 purchase + 3 installments; INR 633.33 / 0.0975 g; retries created zero extra ledger rows. Audit IDs match ledger.', flush=True)
client.close()
