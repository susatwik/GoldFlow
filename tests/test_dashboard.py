"""API-to-dashboard contract and adversarial cases beyond the supplied examples."""
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from app import app,today

@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setenv('DB_PATH',str(tmp_path/'dashboard.sqlite3'))
    monkeypatch.setenv('DEMO_MODE','1')
    monkeypatch.setenv('DEMO_PRICE_PAISE','650000')
    monkeypatch.delenv('PRICE_UNAVAILABLE',raising=False)
    monkeypatch.delenv('GROQ_API_KEY',raising=False)
    with TestClient(app) as c:
        yield c

def post(c,user,route,body,key):
    return c.post(f'/users/{user}/{route}',json=body,headers={'Idempotency-Key':key})

def ask(c,user,msg,key):
    return post(c,user,'chat',{'message':msg},key)

def test_dashboard_static_assets(client):
    r=client.get('/')
    assert r.status_code==200 and 'GoldFlow' in r.text
    for path in ['/static/style.css','/static/app.js']:
        r=client.get(path)
        assert r.status_code==200 and len(r.content)>1000

def test_dashboard_degraded_price(client,monkeypatch):
    assert client.get('/dashboard/status').json()['price_inr_per_gram']=='6500.00'
    monkeypatch.setenv('PRICE_UNAVAILABLE','1')
    r=client.get('/dashboard/status').json()
    assert not r['price_available'] and r['price_inr_per_gram'] is None
    assert ask(client,'alice','Buy gold worth 10 rupees','offline').status_code==503
    assert client.get('/users/alice/overview').json()['ledger_count']==0
    monkeypatch.delenv('PRICE_UNAVAILABLE')
    assert ask(client,'alice','Buy gold worth 10 rupees','offline').json()['type']=='confirmation_required'

def test_overview_exact_totals_and_audit(client):
    u='overview-demo'
    quote=ask(client,u,'Buy gold worth 333.33 rupees','q').json()
    confirm=ask(client,u,'confirm '+quote['intent_id'],'c').json()
    assert confirm==ask(client,u,'confirm '+quote['intent_id'],'c').json()
    start=today()+timedelta(days=1)
    plan=ask(client,u,f'Start a SIP of Rs 100 daily from {start}','sq').json()
    assert plan['type']=='confirmation_required'
    confirmed=ask(client,u,'confirm '+plan['intent_id'],'sc').json()
    sid=confirmed['result']['sip_id']
    run=post(client,u,'demo/run-due',{'as_of':str(start+timedelta(days=2))},'run').json()
    assert len(run['installments'])==3
    assert post(client,u,'demo/run-due',{'as_of':str(start+timedelta(days=2))},'run2').json()['installments']==[]
    result=client.get(f'/users/{u}/overview').json()
    assert result['total_inr']=='633.33' and result['total_gold_grams']=='0.0975'
    assert result['active_sips']==1 and result['ledger_count']==4
    assert {r['ledger_id'] for r in result['ledger']}=={r['data']['ledger_id'] for r in result['audit'] if r['event']=='ledger_committed'}
    assert result['sips'][0]['sip_id']==sid
    other=client.get('/users/other/overview').json()
    assert other['total_inr']=='0.00' and other['total_gold_grams']=='0.0000' and other['ledger']==[] and other['audit']==[]

@pytest.mark.parametrize('text,needle',[
    ('Should I buy gold or put it in an FD?','stated interest rate'),
    ('my mom says gold is the safest thing, is she right?','not risk-free'),
    ('Is gold a good investment right now?','do not have live market data'),
])
def test_education_is_specific_and_nontransactional(client,text,needle):
    r=ask(client,'alice',text,'education').json()
    assert r['type']=='education' and needle.lower() in r['message'].lower()
    assert client.get('/users/alice/overview').json()['ledger_count']==0

def test_audit_captures_direct_confirmation(client):
    p=post(client,'alice','purchases',{'amount_inr':'11.11','confirmed':True},'direct')
    assert p.status_code==200
    events=client.get('/users/alice/audit').json()
    request=next(e for e in events if e['event']=='request')
    assert request['data']['parameters']=={'amount_inr':'11.11','confirmed':True}
    assert any(x['event']=='response' and x['data']['result']['ledger_id']==p.json()['ledger_id'] for x in events)

def test_demo_mode_disabled(client,monkeypatch):
    monkeypatch.setenv('DEMO_MODE','0')
    assert client.get('/dashboard/status').json()['demo_mode'] is False
    assert post(client,'alice','demo/run-due',{'as_of':str(today())},'disabled').status_code==403

def test_invalid_overview_user(client):
    assert client.get('/users/bad%20user/overview').status_code==422

def test_future_sip_rejected_early(client):
    r=ask(client,'alice',f'SIP of Rs 100 daily from {today()+timedelta(days=367)}','far').json()
    assert r['type']=='invalid'
    assert client.get('/users/alice/sips').json()==[]


def test_voice_ui_uses_shared_chat_and_exposes_no_secrets(client):
    html=client.get('/').text
    js=client.get('/static/app.js').text
    assert 'Kuber.AI assistant' in html and 'Kuber.AI · demo' in js
    assert 'id="mic-btn"' in html and 'id="voice-preview"' in html and 'id="voice-send"' in html
    assert 'gsk_' not in html+js and 'vapi_' not in html+js
    status=client.get('/dashboard/status').json()
    assert status['voice_mode']=='browser_web_speech'
