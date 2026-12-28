import json
from pathlib import Path
from reconcile import reconcile

def test_bonus_fixture_detects_all_three_required_anomalies():
    log=json.loads((Path(__file__).parents[1]/'docs/reconciliation_demo.json').read_text())
    result=reconcile(log)
    assert result['anomaly_count']==3
    assert {a['type'] for a in result['anomalies']}=={'duplicate_event','double_charge','missing_confirmation'}

def test_duplicate_delivery_is_not_double_charge():
    conf={'user_id':'u','operation_id':'op','event_id':'e1','kind':'confirmation','amount_inr':'12.34'}
    tx={'user_id':'u','operation_id':'op','event_id':'e2','kind':'charge','amount_inr':'12.34','transaction_id':'tx1'}
    result=reconcile([conf,tx,dict(tx,event_id='e3')])
    assert [a['type'] for a in result['anomalies']]==['duplicate_transaction_log']

def test_amount_mismatch_and_user_isolation():
    conf={'user_id':'u','operation_id':'op','event_id':'e1','kind':'confirmation','amount_inr':'12.34'}
    tx={'user_id':'u','operation_id':'op','event_id':'e2','kind':'charge','amount_inr':'12.35','transaction_id':'tx1'}
    result=reconcile([conf,tx,dict(tx,user_id='v')])
    assert {a['type'] for a in result['anomalies']}=={'amount_mismatch','missing_confirmation'}


def test_clean_log_has_no_anomalies():
    conf={'user_id':'u','operation_id':'op','event_id':'e1','kind':'confirmation','amount_inr':'12.34'}
    tx={'user_id':'u','operation_id':'op','event_id':'e2','kind':'charge','amount_inr':'12.34','transaction_id':'tx1'}
    assert reconcile([conf,tx])['anomaly_count']==0


def test_conflicting_event_and_reused_transaction_and_invalid_record():
    records=[
        {'user_id':'u','operation_id':'op1','event_id':'e1','kind':'confirmation','amount_inr':'100.00'},
        {'user_id':'u','operation_id':'op1','event_id':'e2','kind':'confirmation','amount_inr':'200.00'},
        {'user_id':'u','operation_id':'op1','event_id':'e1','kind':'confirmation','amount_inr':'999.00'},
        {'user_id':'u','operation_id':'op1','event_id':'e3','kind':'charge','amount_inr':'100.00','transaction_id':'tx-shared'},
        {'user_id':'u','operation_id':'op2','event_id':'e4','kind':'charge','amount_inr':'100.00','transaction_id':'tx-shared'},
        {'user_id':'u','operation_id':'op1','event_id':'e5','kind':'charge','amount_inr':'150.00','transaction_id':'tx-shared'},
        {'user_id':'u','operation_id':'op1','event_id':'e6','kind':'charge','amount_inr':'10.0'},
    ]
    types={a['type'] for a in reconcile(records)['anomalies']}
    assert {'conflicting_confirmation_amounts','conflicting_event_id','transaction_reused_across_operations','conflicting_transaction_log','invalid_record','missing_confirmation'}<=types
