"""Capture real browser interactions with the running Docker sandbox; no mock transactions.
Run from repository root after docker compose up -d. Output is an automated,
captioned walkthrough (not a recording of the applicant's own voice).
"""
import html
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
OUT = Path("browser-evidence/walkthrough").resolve()
OUT.mkdir(parents=True, exist_ok=True)
VIDEO = OUT / "GoldFlow_Walkthrough.mp4"
def command(*args):
    proc = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, check=True, timeout=90)
    print(proc.stdout, flush=True)
    return proc.stdout
def health():
    for _ in range(30):
        try:
            with urlopen(BASE+"/health", timeout=2) as response:
                data=json.load(response)
            if data["status"]=="ok":
                return json.dumps(data)
        except OSError:
            time.sleep(1)
    raise RuntimeError("Server did not become healthy")

with sync_playwright() as p:
    options={"headless":True}
    if os.getenv("CHROMIUM_EXECUTABLE"):
        options.update(executable_path=os.environ["CHROMIUM_EXECUTABLE"],
                       args=["--no-sandbox","--disable-dev-shm-usage","--disable-gpu"])
    browser=p.chromium.launch(**options)
    context=browser.new_context(viewport={"width":1440,"height":960},
                                record_video_dir=str(OUT),record_video_size={"width":1440,"height":960})
    started=time.monotonic()
    page=context.new_page()
    page.on("pageerror",lambda error: print("Browser error:",error))
    def terminal(title, text):
        page.goto("about:blank")
        page.set_content("<!doctype html><meta charset=utf-8><style>"
                         "body{background:#0b1e2b;color:#e6eef4;margin:48px;font:20px system-ui}"
                         "h1{color:#f1cb74;font-size:36px}pre{white-space:pre-wrap;"
                         "background:#07141e;border:1px solid #34566a;border-radius:16px;"
                         "padding:26px;font:20px/1.5 monospace;max-height:710px;overflow:auto}"
                         "</style><h1>"+html.escape(title)+"</h1>"
                         "<p>Actual command output · GoldFlow synthetic sandbox</p><pre>"
                         +html.escape(text)+"</pre>")
    def caption(text, seconds=5):
        page.evaluate("""text=>{let e=document.getElementById('recording-caption');if(!e){
          e=document.createElement('div');e.id='recording-caption';document.body.append(e);}
          e.textContent=text;Object.assign(e.style,{position:'fixed',bottom:'12px',left:'50%',
          transform:'translateX(-50%)',zIndex:10000,padding:'11px 20px',maxWidth:'85%',
          textAlign:'center',background:'#071923ef',color:'#f5dda3',border:'1px solid #8e7645',
          borderRadius:'10px',font:'600 15px system-ui',pointerEvents:'none'});}""",text)
        page.wait_for_timeout(seconds*1000)
    def ask(message, expected):
        page.locator("#chat-input").fill(message)
        page.locator("#chat-form button.send").click()
        expect(page.locator("#messages .message").last).to_contain_text(expected)
        expect(page.locator("#retry-chat")).to_be_enabled()
    # Record the restart/boot and readiness of the actual container.
    terminal("01 / Boot and health","$ docker compose restart api\nStarting the service…")
    boot=command("docker","compose","restart","api")
    current=health()
    status=command("docker","compose","ps")
    terminal("01 / Boot and health","$ docker compose restart api\n"+boot+
             "\n$ docker compose ps\n"+status+"\nGET /health\n"+current)
    page.wait_for_timeout(7000)
    page.goto(BASE,wait_until="networkidle")
    expect(page.locator("#connection")).to_contain_text("API connected")
    expect(page.locator("#page-overview")).to_contain_text("Kuber.AI assistant")
    expect(page.locator("#total-inr")).to_have_text("₹0.00")
    user=page.locator("#user-id-label").inner_text()
    caption("Fresh synthetic user. No transaction or market price is real.",5)
    page.locator(".nav[data-page=chat]").click()
    ask("Is gold a good investment right now?","Gold prices fluctuate")
    caption("02 / Kuber.AI simulation: educational question; no order is placed.",8)
    ask("What are the trade-offs of holding bullion?",re.compile("Groq classification|Local fallback"))
    provider_text=page.locator("#messages .message").last.inner_text()
    if "Groq classification" in provider_text:
        caption("Authenticated Groq advisory classification; no financial mutation.",7)
    else:
        caption("Actual local fallback. Authenticated Groq evidence is in the repository.",7)
    ask("Buy gold worth 333.33 rupees","0.0513 g")
    expect(page.locator("[data-confirm]:enabled").last).to_be_visible()
    before=page.request.get(BASE+"/users/"+user+"/overview").json()
    assert before["ledger_count"]==0
    caption("03 / Review ₹333.33 → 0.0513 g. The ledger is still empty until explicit approval.",8)
    page.locator("[data-confirm]:enabled").last.click()
    expect(page.locator("#messages .message").last).to_contain_text("Simulated action confirmed")
    expect(page.locator("#retry-chat")).to_be_enabled()
    caption("One simulated purchase committed atomically.",5)
    page.locator("#retry-chat").click()
    expect(page.locator("#messages .message").last).to_contain_text("Simulated action confirmed")
    expect(page.locator("#retry-chat")).to_be_enabled()
    assert page.request.get(BASE+"/users/"+user+"/overview").json()["ledger_count"]==1
    caption("Retry returns the original transaction; no second charge.",6)
    page.locator(".nav[data-page=sips]").click()
    page.locator("#page-sips [data-action=new-sip]").click()
    caption("04 / Create ₹100 daily SIP from tomorrow.",5)
    page.locator("#dialog-submit").click()
    expect(page.locator("[data-confirm]:enabled").last).to_be_visible()
    caption("Review the recurrence and start date before confirming.",5)
    page.locator("[data-confirm]:enabled").last.click()
    expect(page.locator("#messages .message").last).to_contain_text("Simulated action confirmed")
    expect(page.locator("#retry-chat")).to_be_enabled()
    page.locator(".nav[data-page=sips]").click()
    expect(page.locator("#all-sips")).to_contain_text("Daily recurring plan")
    page.locator("#three-days").click()
    page.locator("#scheduler-form button[type=submit]").click()
    expect(page.locator("#scheduler-result")).to_contain_text("3 installment record(s)")
    expect(page.locator("#scheduler-form button[type=submit]")).to_be_enabled()
    caption("05 / Simulate three due dates, each producing one ledger entry.",8)
    page.locator("#scheduler-form button[type=submit]").click()
    expect(page.locator("#scheduler-form button[type=submit]")).to_be_enabled()
    snap=page.request.get(BASE+"/users/"+user+"/overview").json()
    assert (snap["ledger_count"],snap["total_inr"],snap["total_gold_grams"])==(4,"633.33","0.0975")
    caption("Same scheduler horizon retried; exactly four total rows remain.",5)
    page.locator(".nav[data-page=overview]").click()
    expect(page.locator("#total-inr")).to_have_text("₹633.33")
    expect(page.locator("#ledger-count")).to_have_text("4")
    caption("06 / Exact ledger-backed balance: ₹633.33 and 0.0975 g.",7)
    page.locator(".nav[data-page=ledger]").click()
    expect(page.locator("#all-ledger tbody tr")).to_have_count(4)
    caption("One purchase and three installments, with precise quantities and transaction IDs.",8)
    page.locator(".nav[data-page=audit]").click()
    page.locator("#audit-filter").select_option("ledger_committed")
    expect(page.locator(".audit-item")).to_have_count(4)
    page.locator(".audit-item summary").first.click()
    expect(page.locator(".audit-item pre").first).to_be_visible()
    assert {e["data"]["ledger_id"] for e in snap["audit"] if e["event"]=="ledger_committed"}=={e["ledger_id"] for e in snap["ledger"]}
    caption("07 / Same user's ordered audit records correlate exactly with ledger IDs.",8)
    page.locator("#audit-filter").select_option("retry_replayed")
    expect(page.locator(".audit-item").first).to_be_visible()
    caption("Audit also records idempotent replays.",5)
    page.locator(".nav[data-page=demo]").click()
    page.locator("[data-action=reconcile-example]").click()
    expect(page.locator("#reconcile-result")).to_contain_text("3 anomalies detected")
    caption("Bonus reconciliation: duplicate records, double charge, missing confirmation.",7)
    terminal("08 / Regression tests","$ docker compose exec -T api python -m pytest -q\nRunning…")
    tests=command("docker","compose","exec","-T","api","python","-m","pytest","-q")
    terminal("08 / Regression tests","$ docker compose exec -T api python -m pytest -q\n"+tests)
    page.wait_for_timeout(8000)
    terminal("09 / Independent HTTP verifier","$ docker compose exec -T api python verify.py --compact\nRunning…")
    verify=command("docker","compose","exec","-T","api","python","verify.py","--compact")
    terminal("09 / Independent HTTP verifier","$ docker compose exec -T api python verify.py --compact\n"+"\n".join(verify.splitlines()[-15:]))
    page.wait_for_timeout(10000)
    terminal("GoldFlow / Verification complete",
             "Core flow: passed\nLedger: 4 rows, INR 633.33, 0.0975 g\n"
             "Duplicate charges: zero\nAudit IDs: correlated\n"
             "Executed regression suite: "+tests.strip().splitlines()[-1]+"\n\n"
             "All transactions are simulated. This is an automated screen capture, with captions; "
             "the applicant should narrate the final recruiter walkthrough.")
    page.wait_for_timeout(7000)
    video=page.video
    context.close()
    path=Path(video.path())
    elapsed=time.monotonic()-started
    assert elapsed<300, "Screen capture exceeded five minutes"
    browser.close()

if shutil.which("ffmpeg"):
    command("ffmpeg","-y","-hide_banner","-loglevel","error","-i",str(path),
            "-c:v","libx264","-preset","fast","-crf","23","-movflags","+faststart",
            "-pix_fmt","yuv420p",str(VIDEO))
    path.unlink()
else:
    VIDEO=OUT/"GoldFlow_Walkthrough.webm"
    path.replace(VIDEO)
assert VIDEO.is_file() and VIDEO.stat().st_size>10000, "Missing or empty screen capture"
if shutil.which("ffprobe"):
    duration=float(command("ffprobe","-v","error","-show_entries","format=duration",
               "-of","default=noprint_wrappers=1:nokey=1",str(VIDEO)).strip())
    assert duration<300, "Walkthrough exceeds the assignment time limit"
    print(f"Recording verified: {VIDEO.name}, {duration:.1f}s, {VIDEO.stat().st_size} bytes")

else:
    print(f"Recording saved: {VIDEO.name}, capture elapsed {elapsed:.1f}s (upper bound), {VIDEO.stat().st_size} bytes")
