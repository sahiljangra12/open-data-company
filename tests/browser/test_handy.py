"""The site-wide parts of the handy redesign: search everywhere, the Datasets page's search, topics and sorting, and the
Updates page's short log and table filter. Desktop and phone."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright
from lib import *

with sync_playwright() as pw:
    b = pw.chromium.launch()
    c, p, errs = make(b)
    # ---- search everywhere ----
    p.goto(BASE + "explore.html"); p.wait_for_timeout(600)
    check("every page has the search button", p.locator("#find").is_visible())
    p.keyboard.press("/"); p.wait_for_selector(".palette:not([hidden])")
    check("/ opens search, focused", p.evaluate("document.activeElement.closest('.palette') !== null"))
    p.keyboard.type("life expectancy"); p.wait_for_function("document.querySelectorAll('.pal-list a[data-k=variable]').length > 0", timeout=10000)
    first = p.locator(".pal-list a").first.inner_text(); kinds = p.locator(".pal-list a").evaluate_all("as => as.map(a => a.dataset.k)")
    check("search offers to ask, then datasets and variables", "Ask Data AI" in first and "variable" in kinds, kinds)
    p.keyboard.press("Escape"); check("Esc closes it", p.locator(".palette").is_hidden())
    p.keyboard.press("Control+k"); p.keyboard.type("oil"); p.wait_for_timeout(400); p.keyboard.press("Enter"); p.wait_for_url("**/explore.html#d=*"); p.wait_for_timeout(500)
    check("Enter opens the highlighted dataset", "explore.html#d=" in p.url and "oil" in p.url.lower(), p.url)
    p.goto(BASE + "index.html"); p.click("#find"); p.keyboard.type("zzqqxx"); p.wait_for_timeout(500)
    check("no match still offers Data AI", "Ask Data AI" in p.locator(".pal-list").inner_text() and p.locator(".pal-none").count() == 1)
    p.keyboard.press("Enter"); p.wait_for_url("**/ask.html*"); p.wait_for_function("document.querySelector('#thread').textContent.includes('zzqqxx')", timeout=15000); check("and Enter asks it in Data AI", "ask.html" in p.url, p.url)
    # ---- Data AI first: the home page, the menu, and the button on every page ----
    p.goto(BASE + "index.html"); p.wait_for_timeout(800)
    check("home opens on Data AI", "Ask the world" in p.inner_text("h1") and p.locator(".can a").count() == 6)
    check("Data AI stands out in the menu", p.locator("header.top nav a.ai").count() == 1)
    check("home: the corner button waits until the big box scrolls away", p.locator(".aidock-btn").is_hidden())
    p.mouse.wheel(0, 2500); p.wait_for_timeout(600); check("home: then it shows", p.locator(".aidock-btn").is_visible())
    p.goto(BASE + "explore.html#d=energy"); p.wait_for_timeout(800); p.click(".aidock-btn"); p.wait_for_function("document.querySelector('#aidock .ctx').textContent.includes('Energy')", timeout=10000)
    check("dock: knows the dataset on screen", p.locator("#aidock .sugg a").count() >= 2 and "Energy" in p.inner_text("#aidock .sugg"))
    p.fill("#aidock textarea", "solar share in Germany"); p.keyboard.press("Enter"); p.wait_for_url("**/ask.html*"); p.wait_for_function("document.querySelector('#thread').textContent.includes('solar share in Germany')", timeout=15000)
    check("dock: the question opens in Data AI", True)
    check("no dock on Data AI itself", p.locator(".aidock-btn").count() == 0)
    # ---- datasets page ----
    p.goto(BASE + "datasets.html"); n = p.locator(".dsx").count()
    p.fill("#vq", "mortality"); p.wait_for_timeout(200); shown = p.locator(".dsx:not([hidden])").count(); hits = p.locator(".dsx:not([hidden]) .hits a").count()
    check("datasets: search narrows and names matching variables", 0 < shown < n and hits >= 2, (shown, hits))
    p.fill("#vq", ""); p.locator("#dtopics button", has_text="Energy").click(); e = p.locator(".dsx:not([hidden])").count()
    check("datasets: a topic filters", 3 <= e <= 12 and all(t == "Energy" for t in p.locator(".dsx:not([hidden])").evaluate_all("x => x.map(a => a.dataset.t)")), e)
    check("datasets: the address keeps the choice", "topic=Energy" in p.url, p.url)
    p.locator("#dtopics button", has_text="Energy").click(); p.locator("#dregion button", has_text="United States").click()
    check("datasets: United States only", all(r == "US" for r in p.locator(".dsx:not([hidden])").evaluate_all("x => x.map(a => a.dataset.r)")))
    p.select_option("#dsort", "vars"); ns = p.locator(".dsx:not([hidden])").evaluate_all("x => x.map(a => +a.dataset.n)")
    check("datasets: sort by most variables", ns == sorted(ns, reverse=True), ns[:5])
    p.goto(BASE + "datasets.html#energy"); p.wait_for_timeout(500)
    check("datasets: a link to one dataset opens its details", p.locator("#energy details.more").evaluate("d => d.open"))
    p.fill("#vq", "qqqzzz"); check("datasets: nothing found offers Data AI", p.locator("#dnone").is_visible() and "qqqzzz" in p.locator("#dask").get_attribute("href"))
    # ---- updates page ----
    p.goto(BASE + "updates.html"); p.wait_for_selector("#u-log .runcard", timeout=10000)
    runs = p.locator("#u-log .runcard").count(); check("updates: the log starts short", 1 <= runs <= 6, runs)
    if p.locator("#u-more").is_visible(): p.click("#u-more"); check("updates: older checks on request", p.locator("#u-log .runcard").count() > runs)
    p.fill("#u-q", "earthquake"); v = p.locator("#u-sets tbody tr:not([hidden])").count(); check("updates: the table filters", v == 1, v)
    check("no errors", not errs, errs[:3]); c.close()
    # ---- phone ----
    c, p, errs = make(b, vp=(390, 844))
    for pg in ["index.html", "datasets.html", "updates.html", "explore.html"]:
        p.goto(BASE + pg); p.wait_for_timeout(700)
        check(f"phone {pg}: nothing overflows sideways", p.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
    p.click("#find"); p.keyboard.type("rent"); p.wait_for_timeout(400); shot(p, "palette-phone.png")
    check("phone: search works from the top bar", p.locator(".pal-list a").count() >= 2)
    check("phone: no errors", not errs, errs[:3]); c.close()
    b.close()
print(f"{sum(res)}/{len(res)} checks passed"); sys.exit(0 if all(res) else 1)
