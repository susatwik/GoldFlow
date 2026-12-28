"""Optional live Chromium smoke test. Run only against a local synthetic sandbox.
Install Playwright and its Chromium runtime separately; start the server first.
"""
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import json
import os
BASE=os.getenv('BASE_URL','http://127.0.0.1:8000')
OUT=Path(os.getenv('GOLDFLOW_BROWSER_OUTPUT','browser-evidence'))
OUT.mkdir(parents=True,exist_ok=True)
with sync_playwright() as p:
    options={'headless':True}
    if os.getenv('CHROMIUM_EXECUTABLE'):
        options.update(executable_path=os.environ['CHROMIUM_EXECUTABLE'],args=['--no-sandbox','--disable-dev-shm-usage','--no-zygote','--single-process'])
    browser=p.chromium.launch(**options)
    page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
    # Hardware-independent Web Speech contract: real transcript UI, mocked browser service.
    page.add_init_script("""window.__voiceDenied=false;
    class DemoRecognition {
      start(){this.onstart?.();setTimeout(()=>{
        if(window.__voiceDenied){this.onerror?.({error:'not-allowed'});return;}
        const result=[{transcript:'gold'}];result.isFinal=true;
        this.onresult?.({resultIndex:0,results:[result]});this.onend?.();
      },100);}
      stop(){}
    }
    window.SpeechRecognition=DemoRecognition;""")
    errors=[]
    page.on('pageerror',lambda err:errors.append(str(err)))
    page.goto(BASE,wait_until='networkidle')
    expect(page.locator('#connection')).to_contain_text('API connected')
    expect(page.locator('#total-inr')).to_have_text('₹0.00')
    expect(page.locator('#accumulation-chart')).to_contain_text('No contributions yet')
    page.screenshot(path=str(OUT/'empty-dashboard.png'),full_page=True)
    page.locator('.nav[data-page=chat]').click()
    page.locator('#mic-btn').click()
    expect(page.locator('#voice-preview')).to_be_visible()
    expect(page.locator('#voice-transcript')).to_have_value('gold')
    page.locator('#voice-transcript').fill('How much gold can I buy for 500 rupees?')
    page.locator('#voice-send').click()
    expect(page.locator('#messages .message').last).to_contain_text('Illustrative quote')
    expect(page.locator('#retry-chat')).to_be_enabled()
    page.evaluate("window.__voiceDenied=true")
    page.locator('#mic-btn').click()
    expect(page.locator('#voice-status')).to_contain_text('Microphone permission denied')
    expect(page.locator('#voice-preview')).not_to_be_visible()
    # Intercept one response to verify busy state and safe error/retry feedback.
    def fail_once(route):
        assert page.locator('#chat-form button.send').is_disabled()
        route.fulfill(status=503, content_type='application/json', body=json.dumps({'detail':'Temporary service failure'}))
    page.route('**/users/*/chat',fail_once)
    page.locator('#chat-input').fill('gold')
    page.locator('#chat-form button.send').click()
    expect(page.locator('#messages .message').last).to_contain_text('Temporary service failure')
    expect(page.locator('#retry-chat')).to_be_enabled()
    page.unroute('**/users/*/chat',fail_once)
    page.locator('#retry-chat').click()
    expect(page.locator('#messages .message').last).to_contain_text('gold',ignore_case=True)
    expect(page.locator('#retry-chat')).to_be_enabled()
    # Real backend without provider credentials must fail safely; live Groq is tested separately.
    page.locator('#chat-input').fill('What are the trade-offs of holding bullion?')
    page.locator('#chat-form button').last.click()
    expect(page.locator('#messages .message').last).to_contain_text('Local fallback')
    expect(page.locator('#retry-chat')).to_be_enabled()
    page.locator('.nav[data-page=overview]').click()
    page.locator('[data-action="new-buy"]').click()
    expect(page.locator('#action-dialog')).to_be_visible()
    page.locator('#form-amount').fill('333.33')
    page.locator('#dialog-submit').click()
    expect(page.locator('#messages .message').last.locator('.confirmation')).to_contain_text('0.0513 g')
    page.locator('[data-confirm]').click()
    expect(page.locator('#messages')).to_contain_text('Simulated action confirmed')
    expect(page.locator('#retry-chat')).to_be_enabled()
    page.locator('#retry-chat').click()
    expect(page.locator('#messages .message').last).to_contain_text('Simulated action confirmed')
    expect(page.locator('#retry-chat')).to_be_enabled()
    user=page.locator('#user-id-label').inner_text()
    snap=lambda:page.request.get(BASE+'/users/'+user+'/overview').json()
    assert snap()['ledger_count']==1
    page.screenshot(path=str(OUT/'chat-confirmation.png'),full_page=True)
    page.locator('.nav[data-page="sips"]').click()
    page.locator('#page-sips [data-action="new-sip"]').click()
    page.locator('#dialog-submit').click()
    expect(page.locator('[data-confirm]:enabled').last).to_be_visible()
    page.locator('[data-confirm]:enabled').last.click()
    expect(page.locator('#messages .message').last).to_contain_text('Simulated action confirmed')
    expect(page.locator('#retry-chat')).to_be_enabled()
    page.locator('.nav[data-page="sips"]').click()
    expect(page.locator('#all-sips')).to_contain_text('Daily recurring plan')
    page.locator('#three-days').click()
    page.locator('#scheduler-form button[type=submit]').click()
    expect(page.locator('#scheduler-result')).to_contain_text('3 installment record(s)')
    expect(page.locator('#scheduler-form button[type=submit]')).to_be_enabled()
    page.locator('#scheduler-form button[type=submit]').click()
    expect(page.locator('#scheduler-form button[type=submit]')).to_be_enabled()
    assert snap()['ledger_count']==4 and snap()['total_inr']=='633.33'
    page.locator('[data-sip-action="pause"]').click()
    page.locator('#dialog-submit').click()
    expect(page.locator('[data-confirm]:enabled').last).to_be_visible()
    page.locator('[data-confirm]:enabled').last.click()
    expect(page.locator('#messages .message').last).to_contain_text('paused')
    expect(page.locator('#retry-chat')).to_be_enabled()
    page.locator('.nav[data-page="sips"]').click()
    expect(page.locator('#all-sips')).to_contain_text('paused')
    page.locator('[data-sip-action="resume"]').click();page.locator('#dialog-submit').click()
    expect(page.locator('[data-confirm]:enabled').last).to_be_visible();page.locator('[data-confirm]:enabled').last.click()
    expect(page.locator('#messages .message').last).to_contain_text('active');expect(page.locator('#retry-chat')).to_be_enabled()
    page.locator('.nav[data-page="sips"]').click();expect(page.locator('#all-sips')).to_contain_text('active')
    page.locator('.nav[data-page="overview"]').click();expect(page.locator('#total-inr')).to_have_text('₹633.33');expect(page.locator('#ledger-count')).to_have_text('4');expect(page.locator('.chart-column')).to_have_count(4);expect(page.locator('#chart-total')).to_have_text('₹633.33');page.locator('.chart-column').last.click();expect(page.locator('#chart-detail')).to_contain_text('₹633.33 cumulative');page.locator('[data-chart-mode=gold]').click();expect(page.locator('#chart-total')).to_have_text('0.0975 g');page.locator('.chart-column').last.focus();expect(page.locator('#chart-detail')).to_contain_text('0.0975 g cumulative');page.locator('[data-chart-mode=inr]').click();page.evaluate('window.scrollTo(0,0)');page.locator('body').click(position={'x':250,'y':95});page.wait_for_timeout(350);page.screenshot(path=str(OUT/'dashboard.png'),full_page=True)
    page.locator('.nav[data-page="ledger"]').click();expect(page.locator('#all-ledger tbody tr')).to_have_count(4);page.locator('#ledger-filter').select_option('installment');expect(page.locator('#all-ledger tbody tr')).to_have_count(3)
    page.locator('.nav[data-page="audit"]').click();page.locator('#audit-filter').select_option('ledger_committed');expect(page.locator('.audit-item')).to_have_count(4);page.locator('.audit-item summary').first.click();expect(page.locator('.audit-item pre').first).to_be_visible();page.screenshot(path=str(OUT/'audit.png'),full_page=True)
    page.locator('.nav[data-page="sips"]').click();page.locator('[data-sip-action="cancel"]').click();page.locator('#dialog-submit').click();expect(page.locator('[data-confirm]:enabled').last).to_be_visible();page.locator('[data-confirm]:enabled').last.click();expect(page.locator('#messages .message').last).to_contain_text('cancelled');expect(page.locator('#retry-chat')).to_be_enabled();assert snap()['sips'][0]['status']=='cancelled'
    page.locator('.nav[data-page="demo"]').click();page.locator('#demo-run').click();expect(page.locator('#demo-status')).to_have_text('Passed',timeout=15000);expect(page.locator('.demo-step-header .pill.pass')).to_have_count(7);expect(page.locator('#demo-run')).to_be_enabled();page.locator('[data-action="reconcile-example"]').click();expect(page.locator('#reconcile-result')).to_contain_text('3 anomalies detected');page.screenshot(path=str(OUT/'verification.png'),full_page=True)
    fresh_user=page.locator('#user-id-label').inner_text();assert user!=fresh_user
    final=page.request.get(BASE+'/users/'+fresh_user+'/overview').json();assert final['ledger_count']==4 and final['total_inr']=='633.33'
    page.locator('.nav[data-page="overview"]').click();page.evaluate('window.scrollTo(0,0)');page.locator('body').click(position={'x':250,'y':95});page.wait_for_timeout(350);page.screenshot(path=str(OUT/'dashboard.png'),full_page=True)
    page.set_viewport_size({'width':390,'height':844});page.reload(wait_until='networkidle');expect(page.locator('#ledger-count')).to_have_text('4');assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.screenshot(path=str(OUT/'mobile.png'))
    page.locator('.nav[data-page=chat]').click(); expect(page.locator('#page-chat')).to_be_visible(); assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.screenshot(path=str(OUT/'mobile-chat.png'))
    page.locator('.nav[data-page=sips]').click();expect(page.locator('#all-sips')).to_contain_text('Daily recurring plan');assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth')
    page.emulate_media(reduced_motion='reduce');assert page.evaluate('getComputedStyle(document.querySelector(".page:not(.hidden)")).animationName === "none"')
    assert not errors,errors
    browser.close()
    print(json.dumps({'result':'PASS','browser':'Chromium','manual_flow':['quote','confirm','same-key replay','create SIP','execute three installments','run retry','pause','resume','cancel','ledger filter','audit trace'],'reconciliation_sample_anomalies':3,'full_demo_stages':7,'ledger_rows':final['ledger_count'],'total_inr':final['total_inr'],'total_gold_grams':final['total_gold_grams'],'chart_checks':['empty state','four ledger-backed cumulative points','INR exact tooltip','gold exact tooltip'],'reduced_motion':True,'mobile_navigation':True,'mobile_horizontal_overflow':False,'voice_ui':'mocked recognition transcript-edit/send and permission denial','provider_ui':'local fallback against credential-free backend','failure_ui':'mocked HTTP 503, disabled send during request, retry recovered','page_errors':errors},indent=2))
