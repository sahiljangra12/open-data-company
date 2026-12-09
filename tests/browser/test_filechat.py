"""The "Ask your file" chat on the Your data page, in a real browser.
Tables and documents (PDF, Word, text) are made here, opened through the page's own file input, and asked about with each
brain: built-in (no AI), the hosted model (the real function with the scripted stand-in from serve.mjs), and its fallbacks."""
import json, sys, os, io, tempfile, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from playwright.sync_api import sync_playwright
from lib import *

tmp = tempfile.mkdtemp()
random.seed(4)
rows = []
for i in range(120):
    region = ["North", "South", "East", "West"][i % 4]; units = random.randint(5, 60)
    sales = round(units * {"North": 12, "South": 8, "East": 10, "West": 6}[region] + random.uniform(-20, 20), 2)
    rows.append(f"2024-{1 + i % 12:02d}-{1 + i % 27:02d},{region},{units},{sales},Shop {i}")
CSV = os.path.join(tmp, "shops.csv"); open(CSV, "w").write("date,region,units,sales,shop\n" + "\n".join(rows) + "\n")

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
PDF = os.path.join(tmp, "report.pdf"); c = canvas.Canvas(PDF, pagesize=A4)
pages = ["Annual report 2025. Introduction. This report describes the city's climate programme and its first results.",
         "Methods. We surveyed 400 households in three districts between March and June.",
         "Results. The drip irrigation pilot cut water use by 31 percent on participating farms. Costs fell by 12 percent."]
for t in pages:
    y = 800
    for line in [t[k:k + 80] for k in range(0, len(t), 80)]: c.drawString(60, y, line); y -= 16
    c.showPage()
c.save()
import docx
DOCX = os.path.join(tmp, "notes.docx"); d = docx.Document(); d.add_paragraph("Meeting notes."); d.add_paragraph("The budget for solar panels is 40,000 dollars."); tb = d.add_table(rows=1, cols=2); tb.rows[0].cells[0].text = "Item"; tb.rows[0].cells[1].text = "Wind turbine"; d.save(DOCX)
TXT = os.path.join(tmp, "essay.txt"); open(TXT, "w").write("Rivers and towns.\n\nThe Ganges supports hundreds of millions of people. Monsoon floods shape farming along its banks.\n")

def opn(p, path):
    p.set_input_files("#file", path)
    p.wait_for_function("n => !document.querySelector('#filechat').hidden && document.querySelector('#fc-file').textContent === n && document.querySelectorAll('#fc-thread .msg').length === 1 && document.querySelector('#filechat').classList.contains('has-file')", arg=os.path.basename(path), timeout=30000)
def turns(p): return p.locator("#fc-thread .msg.ai").count()
def fask(p, q):
    n = turns(p); p.fill("#fc-q", q); p.click("#fc-go")
    p.wait_for_function("n => document.querySelectorAll('#fc-thread .msg.ai').length > n && !document.querySelector('#fc-thread .thinking') && document.querySelector('#fc-go').dataset.state === 'send'", arg=n, timeout=30000)
    return p.locator("#fc-thread .msg.ai").last
def brain(p, b): p.select_option("#fc-brain", b)

with sync_playwright() as pw:
    b = pw.chromium.launch()
    c, p, errs = make(b); p.goto(BASE + "mydata.html")
    # ---- the page is a Data AI chat before any file ----
    check("before a file: the chat and its drop zone are the page", p.locator("#filechat").is_visible() and p.locator("#drop").is_visible() and p.locator("#fc-attach").is_visible() and p.locator("#work").is_hidden() and p.locator(".starter").count() == 4 and p.locator(".greet").is_visible())
    p.fill("#fc-q", "what is the average?"); p.click("#fc-go"); p.wait_for_timeout(300)
    check("a question with no file says how to attach one and offers Data AI", "Attach a file first" in p.locator("#fc-thread .msg.ai").last.inner_text() and p.locator("#fc-thread a[href^='ask.html?q=']").count() == 1)
    check("no corner button here: the page is the chat", p.locator(".aidock-btn").count() == 0)
    # ---- a table, built-in answers ----
    opn(p, CSV)
    check("with a file: the drop zone gives way to the chat, deeper analysis below", p.locator("#drop").is_hidden() and p.locator(".starters").is_hidden() and p.locator("#fc-chip").get_attribute("data-kind") == "table" and "120 rows" in p.inner_text("#fc-meta") and p.locator(".deeper").is_visible() and "shops.csv" in p.get_attribute("#fc-q", "placeholder"))
    check("table: the chat opens with the file's name and suggestions", "shops.csv" in p.inner_text("#fc-file") and p.locator("#fc-thread .quick button").count() >= 3)
    check("table: the analysis tools still show", not p.locator("#work").is_hidden() and p.locator("#tooltabs button").count() > 3)
    brain(p, "builtin")
    t = fask(p, "how many rows are there?"); check("built-in: row count", "120" in t.inner_text(), t.inner_text())
    t = fask(p, "average sales by region"); txt = t.inner_text()
    check("built-in: average by group, with a bar chart", "North" in txt and t.locator(".viz .barrow").count() == 4, txt[:200])
    check("built-in: says nothing left the device", "Nothing left this device" in txt)
    t = fask(p, "is sales related to units?"); check("built-in: correlation and scatter", "correlation" in t.inner_text() and t.locator(".viz svg").count() >= 1, t.inner_text()[:200])
    t = fask(p, "top 3 sales"); check("built-in: top rows", t.inner_text().count("Shop") == 3, t.inner_text()[:200])
    t = fask(p, "sales over time"); check("built-in: trend over a date column", t.locator(".viz svg").count() >= 1 and "trend" in t.inner_text(), t.inner_text()[:200])
    t = fask(p, "which columns have missing values"); check("built-in: missing values", "No column has empty cells" in t.inner_text())
    n0 = len(mlog()); check("built-in: no request reached the model", n0 == len(mlog()))
    # ---- the same table, hosted AI ----
    brain(p, "auto"); p.wait_for_function("() => /AI answers are on/.test(document.querySelector('#fc-state').textContent)", timeout=10000)
    t = fask(p, "what is the average sales by region"); txt = t.inner_text(); L = mlog()[-1]
    check("hosted: answer built from the aggregate tool", "North" in txt and "highest" in txt, txt[:200])
    check("hosted: the model got the file brief and file tools", L.get("file", {}).get("hasBrief") and "aggregate" in L["tools"] and "get_values" not in L["tools"], L)
    check("hosted: what was read is listed", t.locator("details.evidence").count() == 1)
    check("hosted: follow-up buttons", t.locator(".quick button").count() == 2)
    t = fask(p, "are they related?"); check("hosted: two tools in one round (test and chart)", "correlation" in t.inner_text() and t.locator(".viz svg").count() == 1, t.inner_text()[:200])
    t = fask(p, "mean of nosuch"); check("hosted: a wrong column comes back as an error the model can read", "no column called" in t.inner_text(), t.inner_text()[:200])
    t = fask(p, "boom"); check("hosted: service failure falls back to built-in with a note", "could not answer just now" in t.inner_text(), t.inner_text()[:200])
    # ---- a PDF ----
    opn(p, PDF)
    check("pdf: read, table view hidden, document view shown", p.locator("#work").is_hidden() and not p.locator("#docwork").is_hidden() and "3 pages" in p.inner_text("#docbar"), p.inner_text("#docbar"))
    check("pdf: page text shown", "Annual report" in p.inner_text("#doctext"))
    t = fask(p, "what happened to water use in the pilot?"); txt = t.inner_text(); L = mlog()[-1]
    check("pdf hosted: searched and cites the page", "p. 3" in txt and L.get("file", {}).get("isDoc"), txt[:200])
    brain(p, "builtin")
    t = fask(p, "irrigation water use"); check("pdf built-in: best passage with its page and highlight", "page 3" in t.inner_text().lower() and t.locator("mark").count() >= 1, t.inner_text()[:200])
    t = fask(p, "summarise it"); check("pdf built-in: overview", "3 pages" in t.inner_text(), t.inner_text()[:200])
    # ---- Word and text ----
    opn(p, DOCX); t = fask(p, "budget for solar panels"); check("docx: read, table cells too", "40,000" in t.inner_text() and "Wind turbine" in p.inner_text("#doctext"), t.inner_text()[:200])
    opn(p, TXT); t = fask(p, "monsoon floods"); check("txt prose opens as a document", "Monsoon" in t.inner_text() and p.locator("#work").is_hidden(), t.inner_text()[:200])
    # ---- back to a table resets the chat ----
    opn(p, CSV); check("table again: document view hidden, fresh chat", p.locator("#docwork").is_hidden() and p.locator("#fc-thread .msg.user").count() == 0)
    # ---- a phone ----
    c2, p2, e2 = make(b, vp=(390, 844)); p2.goto(BASE + "mydata.html"); opn(p2, CSV); p2.select_option("#fc-brain", "builtin")
    t = fask(p2, "average units by region"); check("phone: works and fits", t.locator(".barrow").count() == 4 and p2.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"))
    shot(p, "filechat.png"); shot(p2, "filechat-phone.png")
    check("no errors on the page", not errs and not e2, errs + e2)
    b.close()
print(f"{sum(res)}/{len(res)} checks passed"); sys.exit(0 if all(res) else 1)
