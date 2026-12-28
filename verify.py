"""Run against the local server. Makes synthetic entries for a new demo user."""
import json, uuid, os
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import httpx

base=os.getenv("BASE_URL","http://127.0.0.1:8000")
user="demo_"+uuid.uuid4().hex[:12]
client=httpx.Client(base_url=base,timeout=10)
def get(path):
    r=client.get(path);r.raise_for_status();return r.json()
def post(path,data,key):
    r=client.post(f"/users/{user}"+path,json=data,headers={"Idempotency-Key":key})
    r.raise_for_status();return r.json()
def show(label,data):
    print("\n"+label+"\n"+json.dumps(data,indent=2,ensure_ascii=False))
show("Boot: health",get("/health"))
show("Gold information",post("/chat",{"message":"Is gold a good investment right now?"},"info"))
quote=post("/chat",{"message":"Buy gold worth 333.33 rupees"},"purchase_intent")
show("Explicit simulated quote",quote)
purchase=post("/chat",{"message":"confirm "+quote["intent_id"]},"confirm")
show("One purchase",purchase)
assert purchase==post("/chat",{"message":"confirm "+quote["intent_id"]},"confirm")
start=datetime.now(ZoneInfo("Asia/Kolkata")).date()+timedelta(days=1)
sip=post("/sips",{"amount_inr":"100","cadence":"daily","start":str(start),"confirmed":True},"sip")
show("SIP created",sip)
due={"as_of":str(start+timedelta(days=2))}
show("Three scheduled installments",post("/demo/run-due",due,"execute"))
assert post("/demo/run-due",due,"execute_again")["installments"]==[]
rows=get(f"/users/{user}/ledger")
show("Ledger",rows)
assert len(rows)==4
show("Audit trail",get(f"/users/{user}/audit"))
show("Pause",post(f"/sips/{sip['sip_id']}/status",{"action":"pause"},"pause"))
print("\nVerifier completed: 1 purchase + 3 installments; retry added no ledger row.")
