"""Optional Chrome/Edge DevTools (CDP) bridge for fast DOM control without moving the mouse."""
import os
import requests

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

def _cdp_url():
    return (os.getenv("CDP_URL") or "http://127.0.0.1:9222").rstrip("/")

def list_tabs(limit=20):
    """List open browser tabs via pure HTTP CDP endpoint (no Playwright needed)."""
    url = _cdp_url()
    try:
        r = requests.get(f"{url}/json/list", timeout=2)
        r.raise_for_status()
    except Exception as e:
        return f"failed: CDP unreachable at {url} ({e}). Start Chrome/Edge with --remote-debugging-port=9222"
    tabs = [t for t in r.json() if t.get("type") == "page"][:limit]
    if not tabs:
        return "no open tabs"
    return "\n".join(f"- {t.get('title', '')[:60]} | {t.get('url', '')[:120]}" for t in tabs)

def _with_page(fn):
    if sync_playwright is None:
        return "failed: install playwright to use browser DOM actions (pip install playwright)"
    url = _cdp_url()
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(url, timeout=3000)
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        page = ctx.pages[-1] if ctx.pages else ctx.new_page()
        return fn(page)

def click(selector):
    return _with_page(lambda page: (page.locator(selector).first.click(timeout=5000), f"ok: clicked {selector}")[1])

def fill(selector, text):
    return _with_page(lambda page: (page.locator(selector).first.fill(text, timeout=5000), f"ok: filled {selector}")[1])

def open_url(url):
    return _with_page(lambda page: (page.goto(url, wait_until="domcontentloaded", timeout=15000), f"ok: opened {url}")[1])
