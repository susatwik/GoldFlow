"""Read-only reconciliation of *synthetic* external payment-log records.

Each record has an event_id, operation_id (one authorized purchase intent),
kind ('confirmation' or 'charge'), amount_inr and user_id. A charge also has a
transaction_id. Duplicate event delivery and duplicate distinct charges are
reported separately; unlike deduplication, this tool never mutates a ledger.
"""
import argparse
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re


def reconcile(records):
    if not isinstance(records,list): raise ValueError('Expected a JSON array of records.')
    if len(records)>10000: raise ValueError('Maximum 10000 records per reconciliation.')
    anomalies=[]; seen={}; confirmations=defaultdict(list); charges=defaultdict(dict)
    def report(kind,**data): anomalies.append({'type':kind,**data})
    for index,r in enumerate(records):
        if not isinstance(r,dict): report('invalid_record',index=index,reason='expected object');continue
        required=('event_id','operation_id','user_id','kind','amount_inr')
        if any(not isinstance(r.get(k),str) or not r[k] for k in required):
            report('invalid_record',index=index,reason='missing required string field');continue
        if r['kind'] not in ('confirmation','charge') or not re.fullmatch(r'\d{1,12}\.\d{2}',r['amount_inr']) or Decimal(r['amount_inr'])<=0:
            report('invalid_record',index=index,reason='kind or exact positive two-decimal amount invalid');continue
        if r['kind']=='charge' and (not isinstance(r.get('transaction_id'),str) or not r['transaction_id']):
            report('invalid_record',index=index,reason='charge needs transaction_id');continue
        event=(r['user_id'],r['event_id']); group=(r['user_id'],r['operation_id'])
        if event in seen:
            report('duplicate_event' if r==seen[event] else 'conflicting_event_id',user_id=event[0],event_id=event[1],index=index)
            continue
        seen[event]=r
        if r['kind']=='confirmation': confirmations[group].append(r)
        else:
            transaction=r['transaction_id']
            if transaction in charges[group]:
                old=charges[group][transaction]
                report('duplicate_transaction_log' if old['amount_inr']==r['amount_inr'] else 'conflicting_transaction_log',user_id=group[0],operation_id=group[1],transaction_id=transaction)
            else:charges[group][transaction]=r
    # Also find a transaction ID linked to multiple operations for the same user.
    tx_owners=defaultdict(set)
    for group,txs in charges.items():
        for tx in txs:tx_owners[(group[0],tx)].add(group[1])
    for (user,tx),ids in tx_owners.items():
        if len(ids)>1:report('transaction_reused_across_operations',user_id=user,transaction_id=tx,operation_ids=sorted(ids))
    for (user,operation),txs in charges.items():
        approved=confirmations.get((user,operation),[])
        if len(txs)>1:report('double_charge',user_id=user,operation_id=operation,transaction_ids=sorted(txs))
        if not approved:
            for tx in txs:report('missing_confirmation',user_id=user,operation_id=operation,transaction_id=tx)
        else:
            amounts={Decimal(c['amount_inr']) for c in approved}
            if len(amounts)>1:report('conflicting_confirmation_amounts',user_id=user,operation_id=operation)
            for tx,r in txs.items():
                if Decimal(r['amount_inr']) not in amounts:report('amount_mismatch',user_id=user,operation_id=operation,transaction_id=tx,charged=r['amount_inr'],confirmed=[f'{v:.2f}' for v in sorted(amounts)])
    return {'input_records':len(records),'unique_valid_events':len(seen),'anomaly_count':len(anomalies),'anomalies':anomalies,'simulation':True}

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('file',type=Path);args=parser.parse_args()
    print(json.dumps(reconcile(json.loads(args.file.read_text())),indent=2))
