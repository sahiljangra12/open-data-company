"""The country pages and the Explorer's code and citation tab. The Python that the tab writes is run here and must rebuild the table on screen."""
import contextlib, io, json, os, re, subprocess, sys, urllib.parse, zipfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright
from lib import *
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
Q = lambda **k: urllib.parse.urlencode(k)

def commits(r):                                                         # stands in for GitHub: the last commit of that file in this copy of the repository
    path = re.search(r"path=([^&]+)", r.request.url)[1]
    out = subprocess.run(["git", "-C", ROOT, "log", "-1", "--format=%H %cI", "--", path], capture_output=True, text=True).stdout.split() or ["0" * 40, "2026-01-01T00:00:00Z"]
    r.fulfill(json=[{"sha": out[0], "commit": {"committer": {"date": out[1]}}}])

with sync_playwright() as pw:
    b = pw.chromium.launch()
    c, p, errs = make(b)
    import glob
    bare = [os.path.relpath(f, ROOT) for f in glob.glob(os.path.join(ROOT, "docs", "*.html")) + glob.glob(os.path.join(ROOT, "docs", "country", "*.html")) if "sahillab.com/assets/lab/lab-bar.js" not in open(f, encoding="utf-8").read() and os.path.basename(f) not in ("chat.html", "mydata.html")]
    check("every page has the Sahil Lab strip, which also counts visits", not bare, bare[:4])
    pages = json.load(open(os.path.join(ROOT, "docs", "data", "country-pages.json")))
    check("a page for every country", len(pages) >= 215 and all(os.path.exists(os.path.join(ROOT, "docs", "country", s + ".html")) for _, s, _ in pages.values()), len(pages))
    text = open(os.path.join(ROOT, "docs", "country", "india.html"), encoding="utf-8").read()
    check("a country page reads without JavaScript", all(x in text for x in ("What stands out", "Life expectancy", "GDP per person", 'rel="canonical" href="https://sahillab.com/open-data-company/country/india.html"')))
    for s in ("india", "united-states", "tuvalu", "taiwan", "kosovo", "cote-d-ivoire" if os.path.exists(os.path.join(ROOT, "docs", "country", "cote-d-ivoire.html")) else "france"):
        t = open(os.path.join(ROOT, "docs", "country", s + ".html"), encoding="utf-8").read()
        check(f"{s}: no broken figures", not re.search(r">(nan|None|inf|undefined)|\b1st highest|(?<!1)[123]th ", t))
    p.goto(BASE + "countries.html"); n = p.locator(".cl-g a").count(); check("countries: the list shows them all", n == len(pages), n)
    p.fill("#cq", "cote"); check("countries: search ignores accents", p.locator(".cl-g a:not([hidden])").count() == 1); p.fill("#cq", "korea"); check("countries: both Koreas", p.locator(".cl-g a:not([hidden])").count() == 2)
    p.fill("#cq", "zzz"); check("countries: says when nothing matches", p.locator("#c0").is_visible())
    p.fill("#cq", "india"); p.keyboard.press("Enter"); p.wait_for_url("**/country/india.html"); check("countries: Enter opens the page", p.inner_text("h1") == "India")
    check("country: menu, styles and links work one folder down", p.locator("header.top nav a.on").inner_text() == "Countries" and p.locator(".cp-k").first.get_attribute("href").startswith("explore.html#d=") and p.evaluate("document.querySelector('.cp-k').href").count("/country/") == 0)
    with p.expect_download() as d: p.click("#cp-get")
    rows = open(d.value.path(), encoding="utf-8-sig").read().split("\n"); check("country: every figure downloads", len(rows) > 500 and rows[0].startswith("country,code,topic"), len(rows))
    p.click("#cp-more"); p.wait_for_selector("#cp-list table"); p.fill("#cp-list input", "life expectancy"); k = p.locator("#cp-list tbody tr:not([hidden])").count(); check("country: the full list can be searched", 1 < k < 60, k)
    p.keyboard.press("Escape"); p.locator("h1").click(); p.keyboard.press("/"); p.wait_for_selector(".palette:not([hidden])"); p.keyboard.type("brazil"); p.wait_for_selector(".pal-list a[data-k=country]", timeout=10000)
    p.keyboard.press("Enter"); p.wait_for_url("**/country/brazil.html"); check("search everywhere finds a country, also from a country page", p.inner_text("h1") == "Brazil")
    check("no errors on the country pages", not errs, errs[:3])

    c.route("https://api.github.com/**", commits)
    try: import pandas as pd
    except ImportError: pd = None
    cases = {"places and years": Q(d="world-bank-development", v="population,gdp_per_capita", e="IND,USA", f=2000, t=2020), "a condition": Q(d="co2-and-greenhouse-gases", v="co2", f=1990, q=json.dumps([dict(ref="b:co2", op=">", val="500")])),
             "a joined dataset": Q(d="un-population", v="population", e="IND,CHN", f=1990, m="world-bank-development", mv="population,gini_index", how="left", q=json.dumps([dict(ref="m:population", op=">", val="1000")])),
             "dates": Q(d="us-economy-monthly", v="unemployment_rate", f="2001-02-01", t="2010-05-01")}
    for name, h in cases.items():
        p.goto("about:blank"); p.goto(BASE + "explore.html#" + h); p.wait_for_selector("#work:not([hidden])", timeout=20000); p.wait_for_timeout(500); p.click("[data-t=cite]"); p.wait_for_function("document.querySelector('#cite-text').textContent.length > 80")
        with p.expect_download() as d: p.click("#cite-pack")
        z = zipfile.ZipFile(d.value.path()); f = {i: z.read(i).decode() for i in z.namelist()}
        check(f"research pack, {name}: a sound ZIP with everything", z.testzip() is None and set(f) == {"README.txt", "data.csv", "codebook.csv", "citation.txt", "references.bib", "load.py", "load.R", "load.do"} and "raw.githubusercontent.com" in f["load.R"])
        if pd is None: continue
        ns = {}
        with contextlib.redirect_stdout(io.StringIO()): exec(re.sub(r"https://raw\.githubusercontent\.com/[^/]+/[^/]+/[0-9a-f]+/", ROOT + "/", f["load.py"]), ns)
        want, got = pd.read_csv(io.StringIO(f["data.csv"]), keep_default_na=False, na_values=[""]), ns["df"]; k = list(want.columns)[:3]; same = list(want.columns) == list(got.columns) and len(want) == len(got) > 0
        if same: same = want.sort_values(k).round(6).reset_index(drop=True).astype(str).equals(got.sort_values(k).round(6).reset_index(drop=True).astype(want.dtypes.to_dict()).astype(str))
        check(f"research pack, {name}: the Python code rebuilds the table", same, (want.shape, got.shape))
    for l, x in (("r", "read.csv("), ("do", "import delimited"), ("cite", "[Data set]"), ("bib", "@misc{")):
        p.click(f"#cite-lang [data-l={l}]"); p.wait_for_timeout(150); check(f"the tab shows {l}", x in p.inner_text("#cite-text"))
    c.unroute("https://api.github.com/**"); c.route("https://api.github.com/**", lambda r: r.fulfill(status=403)); p.goto("about:blank"); p.goto(BASE + "explore.html#" + cases["dates"]); p.wait_for_selector("#work:not([hidden])"); p.wait_for_timeout(400); p.click("[data-t=cite]"); p.wait_for_function("document.querySelector('#cite-text').textContent.length > 80")
    check("without GitHub it says the address is the live one", "live address" in p.inner_text("#cite-note") and "Live address" in p.inner_text("#cite-text"))
    b.close()
print(f"{sum(res)}/{len(res)} checks passed"); sys.exit(0 if all(res) else 1)
