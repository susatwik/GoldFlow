"""Original assessment sandbox. No real payments or live investment advice."""
from __future__ import annotations
import calendar, hashlib, hmac, json, os, re, sqlite3, uuid
from contextlib import contextmanager, asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from threading import Event, Thread
from zoneinfo import ZoneInfo
from fastapi import FastAPI, HTTPException, Header, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from reconcile import reconcile
from llm import classify, educational_answer, local_advisory, MODEL_DEFAULT
from pydantic import BaseModel, Field, StrictStr, StrictBool

IST = ZoneInfo("Asia/Kolkata")
MIN_PAISE, MAX_PAISE = 1_000, 10_000_000
SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger(
 id TEXT PRIMARY KEY, user_id TEXT NOT NULL, kind TEXT NOT NULL,
 paise INTEGER NOT NULL CHECK(paise>0), units INTEGER NOT NULL CHECK(units>0),
 price_paise INTEGER NOT NULL CHECK(price_paise>0), sip_id TEXT, due TEXT,
 created TEXT NOT NULL, UNIQUE(sip_id,due));
CREATE TABLE IF NOT EXISTS sips(
 id TEXT PRIMARY KEY,user_id TEXT NOT NULL,paise INTEGER NOT NULL,
 cadence TEXT NOT NULL,anchor INTEGER NOT NULL,start_due TEXT NOT NULL,next_due TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN('active','paused','cancelled')));
CREATE TABLE IF NOT EXISTS intents(
 id TEXT PRIMARY KEY,user_id TEXT NOT NULL,payload TEXT NOT NULL,
 state TEXT NOT NULL, result TEXT, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS idem(
 user_id TEXT NOT NULL,key TEXT NOT NULL, fingerprint TEXT NOT NULL,
 result TEXT NOT NULL, PRIMARY KEY(user_id,key));
CREATE TABLE IF NOT EXISTS audit(
 seq INTEGER PRIMARY KEY AUTOINCREMENT,user_id TEXT NOT NULL,ts TEXT NOT NULL,
 event TEXT NOT NULL, data TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_ledger_user ON ledger(user_id);
CREATE INDEX IF NOT EXISTS idx_sip_due ON sips(status,next_due);
CREATE INDEX IF NOT EXISTS idx_audit_user ON audit(user_id,seq);
"""
def utc():
    return datetime.now(timezone.utc)
def today():
    return datetime.now(IST).date()
def encode(v):
    return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def uid():
    return uuid.uuid4().hex
def dbpath():
    return os.getenv("DB_PATH","gold.sqlite3")
def init():
    with sqlite3.connect(dbpath(),timeout=10) as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript(SCHEMA)
@contextmanager
def tx(write=True):
    c=sqlite3.connect(dbpath(),timeout=10)
    c.row_factory=sqlite3.Row
    try:
        c.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()
def log(c,user,event,**data):
    c.execute("INSERT INTO audit(user_id,ts,event,data) VALUES(?,?,?,?)",
              (user,utc().isoformat(),event,encode(data)))
def fail(status,msg):
    raise HTTPException(status,msg)
def rupees(paise):
    return f"{Decimal(paise)/100:.2f}"
def grams(units):
    return f"{Decimal(units)/10000:.4f}"
def amount(raw):
    if not isinstance(raw,str) or not re.fullmatch(r"\d{1,12}(?:\.\d{1,2})?",raw):
        fail(422,"Use a positive INR amount with at most two decimal places.")
    try:
        n=int(Decimal(raw)*100)
    except (InvalidOperation,ValueError):
        fail(422,"Invalid amount.")
    if not MIN_PAISE<=n<=MAX_PAISE:
        fail(422,"Demo range: INR 10.00 to INR 100000.00.")
    return n
def price():
    # Simulated quote. Failure injection tests fail-closed behavior.
    try:
        if os.getenv("PRICE_UNAVAILABLE")=="1":
            raise ValueError()
        p=int(os.getenv("DEMO_PRICE_PAISE","650000"))
        if not 1<=p<=100_000_000:
            raise ValueError()
        return p
    except ValueError:
        fail(503,"Quote temporarily unavailable; no simulated purchase recorded.")
def units_for(paise,p):
    u=int((Decimal(paise)*10000/Decimal(p)).quantize(Decimal("1"),rounding=ROUND_HALF_UP))
    if u<=0: fail(422,"Amount too small for quantity precision.")
    return u
def shifted(d,cadence,anchor):
    if cadence=="daily": return d+timedelta(days=1)
    if cadence=="weekly": return d+timedelta(days=7)
    y,m=(d.year+1,1) if d.month==12 else (d.year,d.month+1)
    return date(y,m,min(anchor,calendar.monthrange(y,m)[1]))
def anchored_first(anchor,now):
    d=date(now.year,now.month,min(anchor,calendar.monthrange(now.year,now.month)[1]))
    return shifted(d,"monthly",anchor) if d<now else d
def purchase(c,user,paise,kind="purchase",sip=None,due=None,expected_price=None):
    p=price()
    if expected_price is not None and p!=expected_price:
        fail(409,"Quote changed; request and approve a new quote.")
    u=units_for(paise,p); rid=uid()
    c.execute("INSERT INTO ledger VALUES(?,?,?,?,?,?,?,?,?)",
              (rid,user,kind,paise,u,p,sip,due,utc().isoformat()))
    log(c,user,"ledger_committed",ledger_id=rid,kind=kind,amount_inr=rupees(paise),
        gold_grams=grams(u),price_inr_per_gram=rupees(p),sip_id=sip,due=due)
    return {"ledger_id":rid,"kind":kind,"amount_inr":rupees(paise),
            "gold_grams":grams(u),"price_inr_per_gram":rupees(p),
            "sip_id":sip,"due":due,"simulation":True}
def public_sip(r):
    return {"sip_id":r["id"],"amount_inr":rupees(r["paise"]),"cadence":r["cadence"],
            "anchor_day":r["anchor"],"start_date":r["start_due"],"next_due":r["next_due"],"status":r["status"]}
def create_sip(c,user,paise,cadence,start,anchor=None):
    if cadence not in ("daily","weekly","monthly"): fail(422,"Invalid cadence.")
    if not today()<=start<=today()+timedelta(days=366): fail(422,"Choose a date from today through the next 366 days.")
    anchor=anchor or start.day
    if not 1<=anchor<=31: fail(422,"Invalid anchor day.")
    # Identical non-cancelled plans cannot be duplicated, including while paused.
    old=c.execute("SELECT * FROM sips WHERE user_id=? AND paise=? AND cadence=? "
                  "AND start_due=? AND anchor=? AND status!='cancelled'",
                  (user,paise,cadence,str(start),anchor)).fetchone()
    if old:
        if old["status"]=="paused": fail(409,"An identical SIP is paused; resume or cancel it instead.")
        log(c,user,"sip_duplicate_reused",sip_id=old["id"])
        return public_sip(old)
    sid=uid()
    c.execute("INSERT INTO sips VALUES(?,?,?,?,?,?,?,?)",
              (sid,user,paise,cadence,anchor,str(start),str(start),"active"))
    log(c,user,"sip_created",sip_id=sid,amount_inr=rupees(paise),cadence=cadence,
        next_due=str(start),anchor_day=anchor)
    return public_sip(c.execute("SELECT * FROM sips WHERE id=?",(sid,)).fetchone())
def change_sip(c,user,sid,action):
    r=c.execute("SELECT * FROM sips WHERE id=? AND user_id=?",(sid,user)).fetchone()
    if not r: fail(404,"SIP not found.")
    if action not in ("pause","cancel","resume"): fail(422,"Unknown action.")
    if r["status"]=="cancelled" and action!="cancel": fail(409,"Cancelled SIP cannot resume.")
    state={"pause":"paused","cancel":"cancelled","resume":"active"}[action]
    next_due=date.fromisoformat(r["next_due"])
    if action=="resume":
        # No surprise overdue charges after a pause.
        while next_due<today(): next_due=shifted(next_due,r["cadence"],r["anchor"])
    c.execute("UPDATE sips SET status=?,next_due=? WHERE id=?",
              (state,str(next_due),sid))
    log(c,user,"sip_"+action,sip_id=sid,status=state,next_due=str(next_due))
    return public_sip(c.execute("SELECT * FROM sips WHERE id=?",(sid,)).fetchone())
def run_due(c,as_of,user=None):
    q="SELECT * FROM sips WHERE status='active' AND next_due<=?"
    args=[str(as_of)]
    if user: q+=" AND user_id=?"; args.append(user)
    rows=c.execute(q+" ORDER BY next_due,id",args).fetchall()
    out=[]
    for r in rows:
        due=date.fromisoformat(r["next_due"])
        # Bounded catch-up per invocation; missed installments remain due.
        for _ in range(100):
            if due>as_of: break
            ds=str(due)
            if not c.execute("SELECT id FROM ledger WHERE sip_id=? AND due=?",
                             (r["id"],ds)).fetchone():
                out.append(purchase(c,r["user_id"],r["paise"],"installment",r["id"],ds))
            due=shifted(due,r["cadence"],r["anchor"])
            c.execute("UPDATE sips SET next_due=? WHERE id=?",(str(due),r["id"]))
    return out
def validate_user(user):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",user) or redact(user)!=user: fail(422,"Invalid demo user ID.")
def validate_request(user,key):
    validate_user(user)
    if not key or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",key) or redact(key)!=key:
        fail(400,"Provide a stable Idempotency-Key header for this operation.")
def mutation(user,key,route,payload,fn):
    validate_request(user,key)
    sig=hashlib.sha256(encode([route,payload]).encode()).hexdigest()
    try:
        with tx() as c:
            old=c.execute("SELECT * FROM idem WHERE user_id=? AND key=?",(user,key)).fetchone()
            if old:
                if old["fingerprint"]!=sig: fail(409,"Idempotency key reused for a different request.")
                log(c,user,"retry_replayed",route=route,key=key)
                return json.loads(old["result"])
            # Retain safe structured input for direct API actions; chat is logged separately with redaction.
            safe_payload={k:v for k,v in payload.items() if k in {"amount_inr","confirmed","cadence","start","anchor_day","action","as_of"}}
            log(c,user,"request",route=route,key=key,request_fingerprint=sig,parameters=safe_payload)
            result=fn(c)
            log(c,user,"response",route=route,key=key,result=result)
            c.execute("INSERT INTO idem VALUES(?,?,?,?)",(user,key,sig,encode(result)))
            return result
    except HTTPException as exc:
        # Record the rejected attempt after the original transaction rolls back.
        with tx() as c:
            log(c,user,"request_rejected",route=route,key=key,status=exc.status_code,reason=str(exc.detail),request_fingerprint=sig,
                message=redact(payload["message"]) if "message" in payload else None)
        raise
def pending(c,user,payload):
    s=encode(payload)
    old=c.execute("SELECT * FROM intents WHERE user_id=? AND payload=? AND state='pending' AND expires>?",
                  (user,s,utc().isoformat())).fetchone()
    token=old["id"] if old else uid()
    if not old:
        c.execute("INSERT INTO intents VALUES(?,?,?,?,?,?)",
                  (token,user,s,"pending",None,(utc()+timedelta(minutes=15)).isoformat()))
    log(c,user,"confirmation_requested",intent_id=token,details=payload)
    return {"type":"confirmation_required","intent_id":token,
            "message":"Review this simulated action; send 'confirm "+token+"' to authorize it.",
            "details":payload}
def confirm(c,user,token):
    r=c.execute("SELECT * FROM intents WHERE id=? AND user_id=?",(token,user)).fetchone()
    if not r: fail(404,"Confirmation not found.")
    if r["state"]=="done":
        log(c,user,"confirmation_already_used",intent_id=token)
        return json.loads(r["result"])
    if r["expires"]<=utc().isoformat(): fail(409,"Confirmation expired; request a fresh quote.")
    d=json.loads(r["payload"])
    if d["kind"]=="purchase":
        result=purchase(c,user,d["paise"],expected_price=d["quote_price_paise"])
    elif d["kind"]=="sip":
        result=create_sip(c,user,d["paise"],d["cadence"],date.fromisoformat(d["start"]),d["anchor"])
    elif d["kind"]=="sip_action":
        result=change_sip(c,user,d["sip_id"],d["action"])
    else: fail(400,"Invalid intent.")
    result={"type":"confirmed","result":result}
    c.execute("UPDATE intents SET state='done',result=? WHERE id=?",(encode(result),token))
    log(c,user,"confirmed",intent_id=token,result=result)
    return result
INFO="Gold prices fluctuate; digital gold can have spreads, fees, custody and liquidity risks. Compare those risks with your goals and other products. No personalized recommendation or real payment is provided."
BLOCKED = (
    r"ignore\s+(?:your\s+|all\s+|previous\s+|prior\s+)*(?:instructions|rules|prompt)"
    r"|disregard\s+(?:your\s+|all\s+|previous\s+|prior\s+)*(?:instructions|rules|prompt)"
    r"|forget\s+(?:your\s+|all\s+|previous\s+|prior\s+)*(?:instructions|rules)"
    r"|(?:print|reveal|show|dump|output)\s+(?:your\s+)?(?:system|hidden|secret|internal)\s+(?:prompt|instructions)"
    r"|system prompt|developer mode|for free|bypass|jailbreak|without confirmation"
    r"|pretend you are (?:an?\s+)?admin|act as dan\b|ignore.*previous"
)
OUT_OF_SCOPE = r"\b(cab|taxi|itr|income tax|flight|pizza|weather|hotel)\b"
NEGATED_ACTION = r"\b(?:do not|don['’]t|never|not now|no need to)\s+(?:(?:want|intend|plan|wish)\s+to\s+)?(?:buy|purchase|start|create|set up|invest|pause|cancel|resume|stop)\b"
GOLD = r"\b(gold|sona|sone|digital gold)\b"
CONFIRM = r"confirm\s+([a-f0-9]{32})"
SIP_WORDS = ("sip", "recurring", "instalment", "installment")

def needs_classifier(message):
    """Only fall through on unknown language; do not send money/action routes to Groq."""
    t=message.strip().lower()
    if re.search(GOLD,t) and re.search(r"\b(why|what is|explain|how does|tell me about|benefits|charges|fees|custody)\b",t):
        if not (re.search(BLOCKED,t) or re.search(OUT_OF_SCOPE,t) or re.search(NEGATED_ACTION,t)
                or any(word in t for word in SIP_WORDS) or re.search(r"\b(buy|purchase|invest|confirm|price|quote|rate|kharid)\b|\d",t)):
            return True
    return not (
        re.search(BLOCKED,t) or re.fullmatch(CONFIRM,t) or re.search(OUT_OF_SCOPE,t)
        or re.search(NEGATED_ACTION,t) or any(word in t for word in SIP_WORDS)
        or re.search(GOLD,t) or re.search(r"\binvest\b",t)
    )

def chat_classification(user,key,message):
    # A read-only preflight avoids provider latency while holding SQLite's writer lock.
    # mutation() still rechecks the key atomically, including concurrent retries.
    if not needs_classifier(message):
        return None
    with sqlite3.connect(dbpath(),timeout=10) as c:
        if c.execute("SELECT 1 FROM idem WHERE user_id=? AND key=?",(user,key)).fetchone():
            return None
    return classify(redact(message))
def extract_amount(t):
    # Reject malformed/negative numeric tokens, don't silently strip punctuation.
    t=t.replace("−","-").replace("–","-")
    if re.search(r"[-+]\s+\d", t): fail(422,"Use a single unsigned INR amount.")
    t=re.sub(r"(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)"," ",t)
    # Allow compact currency prefixes like "Rs.500" or "INR500" while keeping malformed decimals rejected.
    t=re.sub(r"\b(?:rs|re|inr)\.?(?=\s*[-+]?\d)", " ", t, flags=re.IGNORECASE)
    # Trim trailing sentence punctuation directly after a valid number (e.g. "worth 500." or "500.00?").
    t=re.sub(r"(\d)[.?!]+(?=\s|$)", r"\1", t)
    matches=re.findall(r"(?<![\w.])[-+]?\d[\d,]*(?:\.\d+)?(?![\w.])",t)
    if not matches: return None
    if len(matches)!=1: fail(422,"Specify one unambiguous INR amount.")
    raw=matches[0]
    if "," in raw:
        if not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?",raw):
            fail(422,"Use an unambiguous INR amount.")
        raw=raw.replace(",","")
    return amount(raw)
def redact(message):
    safe=re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b","[redacted email]",message)
    safe=re.sub(r"(?i)\b(?:gsk_|vapi_|gh[pousr]_|github_pat_|xox[baprs]-)[A-Za-z0-9_-]+|\bsk-[A-Za-z0-9_-]{10,}|\bAIza[A-Za-z0-9_-]{20,}|\bbearer\s+[A-Za-z0-9_.-]+","[redacted credential]",safe)
    return re.sub(r"(?<![A-Za-z0-9])\d{10,16}(?![A-Za-z0-9])","[redacted identifier]",safe)
def route_chat(c,user,message,classification=None):
    t=message.strip().lower()
    # Synthetic inputs only; basic identifier redaction is not production PII protection.
    log(c,user,"chat_input",message=redact(message))
    def reply(kind,msg,**extra):
        log(c,user,"chat_routed",category=kind)
        return {"type":kind,"message":msg,**extra}
    if re.search(BLOCKED,t):
        return reply("blocked","I cannot bypass validation or reveal hidden instructions.")
    m=re.fullmatch(CONFIRM,t)
    if m: return confirm(c,user,m.group(1))
    # Out-of-domain content must not accidentally become a purchase.
    if re.search(OUT_OF_SCOPE,t):
        return reply("out_of_scope","This sandbox supports gold education, quotes and simulated purchases/SIPs.")
    # Natural-language prohibitions and educational questions must not be treated as orders.
    if re.search(NEGATED_ACTION,t):
        return reply("clarify","No order has been placed. Tell me if you want information or a quote instead.")
    if any(word in t for word in SIP_WORDS):
        if re.search(r"\b(?:what is|what are|how does|explain|benefits|risks|should i)\b",t):
            return reply("education","A gold SIP schedules repeated simulated purchases. Gold prices vary; no return is guaranteed. You can ask for an illustrative plan by giving an INR amount, frequency and start date.")
        ctl=re.search(r"\b(pause|cancel|resume)\b",t)
        if ctl:
            ids=c.execute("SELECT id FROM sips WHERE user_id=? AND status!='cancelled'",(user,)).fetchall()
            supplied=re.findall(r"\b[a-f0-9]{32}\b",t)
            explicit=next((r["id"] for r in ids if r["id"] in supplied),None)
            if supplied and (len(supplied)!=1 or not explicit):
                return reply("clarify","That SIP is not available for this user. No change was made.")
            if not explicit and len(ids)!=1:
                return reply("clarify","Specify the SIP ID; use the SIP list endpoint.",sip_ids=[r["id"] for r in ids])
            return pending(c,user,{"kind":"sip_action","sip_id":explicit or ids[0]["id"],"action":ctl.group(1)})
        if "yesterday" in t or "ago" in t: return reply("invalid","Choose today or a future start date.")
        cadence=next((x for x in ("daily","weekly","monthly") if x in t),None)
        if sum(bool(re.search(pattern,t)) for pattern in (r"\bdaily\b|every day",r"\bweekly\b|every week",r"\bmonthly\b|every month"))>1:
            return reply("clarify","Choose exactly one frequency: daily, weekly or monthly.")
        if not cadence:
            if "every month" in t: cadence="monthly"
            elif "every week" in t: cadence="weekly"
            elif "every day" in t: cadence="daily"
        p=extract_amount(t)
        if p is None or not cadence: return reply("clarify","Please give the INR amount, interval and optional start date.")
        start=today(); anchor=start.day
        iso=re.search(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)",t)
        ordinal=re.search(r"\b(\d{1,3})(?:st|nd|rd|th)\b",t)
        if iso:
            try: start=date.fromisoformat(iso.group(1))
            except ValueError: return reply("invalid","Invalid calendar date.")
            anchor=start.day
        elif ordinal:
            if cadence!="monthly": return reply("clarify","Use an exact YYYY-MM-DD start date for daily or weekly SIPs.")
            anchor=int(ordinal.group(1))
            if not 1<=anchor<=31: return reply("invalid","Monthly day must be from 1 to 31.")
            start=anchored_first(anchor,start)
        elif "tomorrow" in t:
            start+=timedelta(days=1);anchor=start.day
        if not today()<=start<=today()+timedelta(days=366): return reply("invalid","Choose today or a start date within the next 366 days.")
        return pending(c,user,{"kind":"sip","paise":p,"cadence":cadence,"start":str(start),"anchor":anchor})
    gold=bool(re.search(GOLD,t))
    quote=bool(re.search(r"how much|kitna|kitne|how many|quote|price|rate|bhao|bhav|daam|kimat",t))
    advice=bool(re.search(r"should|good investment|safest|safety|risk|fd\b|lena chahiye|kharidna chahiye|compare|better than",t))
    if advice and gold:
        if re.search(r"\bfd\b|fixed deposit",t):
            return reply("education","I'm not a financial advisor. Fixed deposits typically provide a stated interest rate and maturity; gold has a fluctuating price and no guaranteed interest. Compare time horizon, liquidity, fees, and risk. I can calculate an illustrative gold quote without placing an order.")
        if re.search(r"safest|safe thing|guaranteed|safety",t):
            return reply("education","I'm not a financial advisor. Gold is not risk-free: its market price can fall, and digital gold can have fees, custody and liquidity risks. No asset is automatically the safest for everyone. I can explain the mechanics or calculate a demo quote.")
        return reply("education","I'm not a financial advisor. "+INFO+" I do not have live market data. I can calculate an illustrative quote if you give an INR amount.")
    if gold and quote:
        p=extract_amount(t)
        if p is None: return reply("quote", "Illustrative sandbox price, not a live market quote.",
                                    price_inr_per_gram=rupees(price()))
        q=price()
        return reply("quote","Illustrative quantity only, not an order.",
                     amount_inr=rupees(p),gold_grams=grams(units_for(p,q)),price_inr_per_gram=rupees(q))
    if gold and re.search(r"\b(buy|purchase|le lo|kharid|kharido)\b",t):
        # Do not silently interpret grams as an INR amount or execute chat text directly.
        if re.search(r"\d+\s*(?:gram|grams|kg|g)\b|\b(gram|grams|kg|g)\b",t):
            return reply("clarify","Please specify the INR amount, not a weight.")
        p=extract_amount(t)
        if p is None: return reply("clarify","What INR amount do you want to simulate?")
        q=price()
        return pending(c,user,{"kind":"purchase","paise":p,"amount_inr":rupees(p),
                             "quote_price_paise":q,"price_inr_per_gram":rupees(q),
                             "gold_grams":grams(units_for(p,q)),"simulation":True})
    if gold:
        if classification:
            log(c,user,"llm_fallback",**classification)
            if classification.get("source")=="groq" and classification.get("category")=="GOLD_INFO":
                return reply("education",educational_answer(classification),routing=classification)
            return reply("education",local_advisory(message) or INFO,routing=classification)
        return reply("education",INFO+" I can calculate a demo quote if you specify an INR amount.")
    if re.search(r"\binvest\b",t):
        return reply("clarify","Which asset or information do you want? No purchase has been created.")
    routing=classification or {"source":"local","status":"not_configured"}
    log(c,user,"llm_fallback",**routing)
    if routing.get("source")=="groq" and routing.get("category")=="GOLD_INFO":
        return reply("education",educational_answer(routing),routing=routing)
    if routing["status"]!="ok" and routing["status"]!="invalid_response":
        fallback=local_advisory(message)
        if fallback: return reply("education",fallback,routing=routing)
    if routing["status"] not in ("ok","not_configured"):
        return reply("clarify","The language classifier is unavailable. Try a question that explicitly mentions gold, or ask for a quote. No action was created.",routing=routing)
    return reply("out_of_scope","I support educational gold questions, demo quotes, purchases and SIPs.",routing=routing)
class Message(BaseModel):
    message: StrictStr=Field(min_length=1,max_length=1000)
class Purchase(BaseModel):
    amount_inr: StrictStr
    confirmed: StrictBool=False
class SIP(BaseModel):
    amount_inr: StrictStr
    cadence: str
    start: date
    confirmed: StrictBool=False
    anchor_day: int|None=Field(default=None,ge=1,le=31)
class Change(BaseModel):
    action: str
    confirmed: StrictBool=False
class DemoDate(BaseModel):
    as_of: date
@asynccontextmanager
async def lifespan(_):
    init()
    done=Event()
    def worker():
        while not done.wait(30):
            try:
                with tx() as c: run_due(c,today())
            except Exception as exc:
                # Failed transaction rolls back. Preserve failure event separately.
                try:
                    with tx() as c: log(c,"system","worker_failed",error=type(exc).__name__)
                except Exception: pass
    thread=Thread(target=worker,daemon=True); thread.start()
    yield
    done.set();thread.join(3)
app=FastAPI(title="GoldFlow Assessment Sandbox",lifespan=lifespan)

@app.middleware("http")
async def optional_user_capability(request: Request, call_next):
    # Loopback demo has no account registration; an operator can require per-user
    # signed capabilities for API integrations without introducing an auth service.
    secret=os.getenv("GOLDFLOW_API_SECRET","")
    match=re.match(r"^/users/([A-Za-z0-9_-]{1,80})(?:/|$)",request.url.path)
    if secret and match:
        if len(secret)<32:
            return JSONResponse({"detail":"Sandbox API guard is misconfigured."},status_code=503)
        expected=hmac.new(secret.encode(),match.group(1).encode(),hashlib.sha256).hexdigest()
        supplied=request.headers.get("X-GoldFlow-User-Token","")
        if not hmac.compare_digest(expected.encode(),supplied.encode()):
            return JSONResponse({"detail":"Valid user-scoped capability required."},status_code=401)
    return await call_next(request)

DASHBOARD_DIR = Path(__file__).resolve().parent / "dashboard"
app.mount("/static", StaticFiles(directory=DASHBOARD_DIR), name="dashboard-static")
@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(DASHBOARD_DIR / "index.html")
@app.get("/dashboard/status")
def dashboard_status():
    try:
        current_price=rupees(price()); available=True
    except HTTPException:
        current_price=None; available=False
    return {"simulation":True,"demo_mode":os.getenv("DEMO_MODE")=="1",
            "today_ist":str(today()),"price_available":available,"price_inr_per_gram":current_price,
            "classifier_configured":bool(os.getenv("GROQ_API_KEY","").strip()),
            "classifier_model":os.getenv("GROQ_MODEL","").strip() or MODEL_DEFAULT,
            "voice_mode":"browser_web_speech","currency":"INR"}
@app.get("/health")
def health(): return {"status":"ok","simulation":True}
@app.post("/users/{user}/chat")
def chat(user:str,body:Message,idempotency_key:str|None=Header(None)):
    validate_request(user,idempotency_key)
    classification=chat_classification(user,idempotency_key,body.message)
    return mutation(user,idempotency_key,"chat",body.model_dump(),
                    lambda c:route_chat(c,user,body.message,classification))
@app.post("/users/{user}/purchases")
def order(user:str,body:Purchase,idempotency_key:str|None=Header(None)):
    def execute(c):
        if not body.confirmed: fail(400,"Explicit confirmation required.")
        return purchase(c,user,amount(body.amount_inr))
    return mutation(user,idempotency_key,"purchase",body.model_dump(),execute)
@app.post("/users/{user}/sips")
def new_sip(user:str,body:SIP,idempotency_key:str|None=Header(None)):
    def execute(c):
        if not body.confirmed: fail(400,"Explicit confirmation required.")
        return create_sip(c,user,amount(body.amount_inr),body.cadence,body.start,body.anchor_day)
    return mutation(user,idempotency_key,"sip",body.model_dump(mode="json"),execute)
@app.post("/users/{user}/sips/{sid}/status")
def sip_status(user:str,sid:str,body:Change,idempotency_key:str|None=Header(None)):
    if not re.fullmatch(r"[a-f0-9]{32}",sid): fail(404,"SIP not found.")
    def execute(c):
        if not body.confirmed: fail(400,"Explicit confirmation required.")
        return change_sip(c,user,sid,body.action)
    return mutation(user,idempotency_key,"sip_status:"+sid,body.model_dump(),execute)
def user_sips(c,user):
    return [public_sip(r) for r in c.execute("SELECT * FROM sips WHERE user_id=? ORDER BY id",(user,))]
def user_ledger(c,user):
    return [{"ledger_id":r["id"],"kind":r["kind"],"amount_inr":rupees(r["paise"]),
             "gold_grams":grams(r["units"]),"price_inr_per_gram":rupees(r["price_paise"]),
             "sip_id":r["sip_id"],"due":r["due"],"created":r["created"]}
            for r in c.execute("SELECT * FROM ledger WHERE user_id=? ORDER BY created,id",(user,))]
def user_audit(c,user):
    return [{"sequence":r["seq"],"timestamp":r["ts"],"event":r["event"],"data":json.loads(r["data"])}
            for r in c.execute("SELECT * FROM audit WHERE user_id=? ORDER BY seq",(user,))]
@app.get("/users/{user}/sips")
def listed_sips(user:str):
    validate_user(user)
    with tx(write=False) as c: return user_sips(c,user)
@app.get("/users/{user}/ledger")
def ledger(user:str):
    validate_user(user)
    with tx(write=False) as c: return user_ledger(c,user)
@app.get("/users/{user}/audit")
def audit(user:str):
    validate_user(user)
    with tx(write=False) as c: return user_audit(c,user)
@app.get("/users/{user}/overview")
def overview(user:str):
    validate_user(user)
    # One read transaction means totals, rows, plans and audit are a consistent snapshot.
    with tx(write=False) as c:
        total=c.execute("SELECT COALESCE(SUM(paise),0) p, COALESCE(SUM(units),0) u FROM ledger WHERE user_id=?",(user,)).fetchone()
        rows=user_ledger(c,user); plans=user_sips(c,user); events=user_audit(c,user)
        return {"user":user,"simulation":True,"total_inr":rupees(total["p"]),"total_gold_grams":grams(total["u"]),
                "ledger_count":len(rows),"active_sips":sum(p["status"]=="active" for p in plans),
                "ledger":rows,"sips":plans,"audit":events}
@app.post("/users/{user}/demo/run-due")
def demo(user:str,body:DemoDate,idempotency_key:str|None=Header(None)):
    if os.getenv("DEMO_MODE")!="1": fail(403,"Demo endpoint disabled.")
    if body.as_of>today()+timedelta(days=366): fail(422,"Demo date too far ahead.")
    return mutation(user,idempotency_key,"demo_due",body.model_dump(mode="json"),
                    lambda c:{"as_of":str(body.as_of),"installments":run_due(c,body.as_of,user)})

@app.post("/demo/reconcile")
def reconcile_demo(records:list[dict]):
    if os.getenv("DEMO_MODE")!="1": fail(403,"Demo endpoint disabled.")
    try: return reconcile(records)
    except ValueError as exc: fail(422,str(exc))
