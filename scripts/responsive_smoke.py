"""Optional viewport checks against a live local dashboard. No real payment data."""
from playwright.sync_api import sync_playwright, expect
import os
import json

BASE = os.getenv("BASE_URL", "http://127.0.0.1:8000")
with sync_playwright() as p:
    opts = {"headless": True}
    if os.getenv("CHROMIUM_EXECUTABLE"):
        opts.update(executable_path=os.environ["CHROMIUM_EXECUTABLE"],
                    args=["--no-sandbox", "--disable-dev-shm-usage", "--no-zygote", "--single-process"])
    browser = p.chromium.launch(**opts)
    page = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    page.goto(BASE, wait_until="networkidle")
    expect(page.locator("#connection")).to_contain_text("API connected")
    results = []
    for width in (320, 390, 768, 1024, 1440):
        page.set_viewport_size({"width": width, "height": 900 if width > 760 else 844})
        for name in ("overview", "chat", "sips", "ledger", "audit", "demo"):
            page.evaluate("(p)=>location.hash=p", name)
            expect(page.locator("#page-" + name)).to_be_visible()
            fits = page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            results.append({"width": width, "page": name, "fits": fits})
            assert fits, f"{name} overflows at {width}px"
    page.set_viewport_size({"width": 390, "height": 844})
    page.evaluate("location.hash='chat'")
    expect(page.locator("#page-chat")).to_be_visible()
    assert page.evaluate("document.querySelector('#chat-form').getBoundingClientRect().bottom <= document.querySelector('.nav-group:not(.bottom-nav)').getBoundingClientRect().top"), "Chat composer is below fixed mobile navigation"
    browser.close()
    print(json.dumps({"result":"PASS","viewport_checks":results,"mobile_composer_above_navigation":True},indent=2))
