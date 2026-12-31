"""Data AI with the hosted AI away: it answers when it is sure, and otherwise offers the measures it might be instead of a wrong number.
Asks the 105 hand-written questions in the real page.  Run with:  bash tests/browser/run.sh match"""
import collections, pathlib, sys
from playwright.sync_api import sync_playwright
from lib import *
ROOT = pathlib.Path(__file__).resolve().parents[2]
T = [l.rstrip("\n").split("\t") for l in open(ROOT/"model/natural_questions.tsv", encoding="utf-8") if l.strip() and l[0] != "#"]
with sync_playwright() as pw:
    b = pw.chromium.launch(); c, p, errs = make(b, ai=False); p.goto(BASE+"ask.html"); p.wait_for_selector("#examples button"); p.wait_for_timeout(800)
    seen = collections.Counter()
    for q, gold in T:
        p.evaluate("q => respond(q)", q); g = gold.split("|")
        r = p.evaluate("""g => { const t = [...document.querySelectorAll('.turn')].pop(), m = t.querySelector('.meant p'), names = g.map(i => V.get(i) && V.get(i).c.title);
          return { asked: !!m && m.textContent.startsWith('Which of these'), offered: [...t.querySelectorAll('.meant button')].some(b => names.includes(b.firstChild.textContent)), answered: !!t.querySelector('.answer'), right: g.includes(last.v) }; }""", g)
        seen["offered right" if r["asked"] and r["offered"] else "offered other" if r["asked"] else "right" if r["answered"] and r["right"] else "other measure" if r["answered"] else "no answer"] += 1
    check("most questions are answered or offered correctly", seen["right"]+seen["offered right"] >= 78, dict(seen))
    check("it seldom answers with another measure", seen["other measure"] <= 10, dict(seen))
    t = ask(p, "oil pumped by Saudi Arabia"); check("a question it is unsure of is asked back", "Which of these do you mean for Saudi Arabia" in t.inner_text() and t.locator(".answer").count() == 0, t.inner_text()[:120])
    n = p.locator(".turn").count(); t.locator(".meant button", has_text="Oil production").first.click(); p.wait_for_function("n => document.querySelectorAll('.turn').length > n && !document.querySelector('.thinking') && !document.querySelector('#ask-go').disabled", arg=n)
    t = p.locator(".turn").last; check("the measure picked is the one answered", "Oil production" in t.locator(".readas").inner_text() and "Saudi Arabia" in t.inner_text() and t.locator(".answer").count() == 1, t.locator(".readas").inner_text())
    for q, want in (("how many electric cars were sold in Norway", "Electric cars sold"), ("price of gold", "Price of gold"), ("hurricanes in 2005", "Atlantic hurricanes"), ("average temperature in India", "Average temperature in the year"),
                    ("how many immigrants live in Germany", "Immigrants living in the country"), ("top 5 wheat producers", "Wheat production"), ("wildfires in Canada", "Area burnt"), ("arctic sea ice", "Arctic sea ice")):
        t = ask(p, q); check(f"new data: {q}", want in t.inner_text(), t.inner_text()[:140])
    t = ask(p, "best pizza in town"); check("an off-topic question is not forced onto a dataset", "outside the datasets" in t.inner_text() and t.locator(".answer").count() == 0, t.inner_text()[:120])
    check("no errors", not errs, errs[:3]); c.close()
    c, p, errs = make(b, ai=False); p.route("**/matcher/model.bin*", lambda r: r.abort()); p.goto(BASE+"ask.html"); p.wait_for_selector("#examples button"); p.wait_for_timeout(500)
    t = ask(p, "oil pumped by Saudi Arabia"); check("without the matcher it still offers choices, not a guess", t.locator(".answer").count() == 0 and t.locator("button").count() >= 1, t.inner_text()[:140]); c.close()
    c, p, errs = make(b, vp=(1360, 900))
    for page in ("catalog", "scorecard", "explore", "updates"):
        p.goto(BASE+page+".html"); p.wait_for_timeout(1500)
        off = p.evaluate("(() => { const t = [...document.querySelectorAll('table')].find(t => t.tHead && t.tBodies[0].rows.length && t.offsetWidth), x = r => [...r.cells].map(c => Math.round(c.getBoundingClientRect().x)); const a = x(t.tHead.rows[0]), b = x(t.tBodies[0].rows[0]); return Math.max(...a.map((v, i) => Math.abs(v - b[i]))); })()")
        check(f"{page}: headings stand over their columns", off <= 1, off)
    c.close(); b.close()
print(f"{sum(res)} of {len(res)} checks passed"); sys.exit(0 if all(res) else 1)
