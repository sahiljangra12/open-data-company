"""More datasets, one builder for each source in the catalog that can be read without an account or key.

Every builder returns one spec or a list of specs (see `spec()` in build_datasets.py) and is added to BUILDERS at the
foot of this file. Three shapes are used, because the rest of the site already understands them:

  country_year()  one row per country and year          -> lookups, comparisons, rankings, maps, charts, the AI
  series()        one row per date, a column per measure -> latest reading, history, charts, the AI
  table()         anything else (lists, agencies)        -> the explorer

A builder that fails keeps the files from the last good run, so one source being down never breaks the site.
Fetching is polite: one request at a time, a pause between requests to the same host, and for sources that are asked
year by year only the recent years are fetched again; older years are read back from the file already on disk.
"""
import csv, gzip, io, json, os, re, sys, time, urllib.parse, urllib.request
from datetime import date, datetime, timezone

bd = sys.modules["__main__"] if hasattr(sys.modules.get("__main__"), "spec") else __import__("build_datasets")
RAW, SETS = bd.RAW, bd.SETS
THIS_YEAR = date.today().year
PD = "Public domain (US federal data)"
COUNTRY = dict(col="code", label_col="country", label="Country or region")


# ---------- helpers ----------
def fetch(url, headers=None, data=None, tries=3, timeout=150):
    h = dict(bd.UA)
    h.update(headers or {})
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h, data=data), timeout=timeout) as r:
                raw = r.read()
                return gzip.decompress(raw) if r.headers.get("Content-Encoding") == "gzip" else raw
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(4 * (i + 1))


def J(url, **kw):
    return json.loads(fetch(url, **kw))


def text(url, **kw):
    return fetch(url, **kw).decode("utf-8-sig", "replace")


def slug(s, n=52):
    s = re.sub(r"[^a-z0-9]+", "_", s.lower().replace("%", " pct ").replace("$", " usd ")).strip("_")
    return s if len(s) <= n else s[:n].rsplit("_", 1)[0]


def num(v, n=7):
    """A float rounded to n significant figures, written without needless digits; '' for missing."""
    if v in ("", None):
        return ""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return ""
    if x != x or x in (float("inf"), float("-inf")):
        return ""
    x = float(f"{x:.{n}g}")
    return int(x) if x == int(x) and abs(x) < 1e15 else x


def split_unit(label):
    """'Hospital beds (per 1,000 people)' -> ('Hospital beds', 'per 1,000 people')."""
    m = re.match(r"^(.*\S)\s*\(([^()]+)\)\s*$", label.strip())
    t, u = (m.group(1), m.group(2)) if m else (label.strip(), "")
    k = u.rfind(", %")
    if k > 0:                                               # 'modeled estimate, % of children under 5' -> the unit starts at the percent sign
        t, u = f"{t} ({u[:k]})", u[k + 2:]
    if not u and re.search(r"share held by", t, re.I):
        u = "% of all income"
    return t, u


_iso = {}


def iso():
    """ISO 3166 two-letter and UN M49 numeric codes -> three-letter codes, and English names."""
    if not _iso:
        a2, m49, name = {}, {}, {}
        for r in csv.DictReader(io.StringIO(text(f"{RAW}datasets/country-codes/main/data/country-codes.csv"))):
            a3 = r.get("ISO3166-1-Alpha-3")
            if not a3:
                continue
            if r.get("ISO3166-1-Alpha-2"):
                a2[r["ISO3166-1-Alpha-2"]] = a3
            if r.get("M49"):
                m49[str(int(float(r["M49"])))] = a3
            name[a3] = r.get("CLDR display name") or r.get("official_name_en") or a3
        a2.setdefault("XK", "XKX")
        name.setdefault("XKX", "Kosovo")
        a2.setdefault("NA", "NAM")                          # read as "not available" by some CSV tools; make sure it is there
        _iso.update(a2=a2, m49=m49, name=name)
    return _iso


def prior(id, key=0):
    """Rows of the file from the last run, keyed by one column: lets a builder fetch only what is new."""
    path = SETS / f"{id}.csv"
    if not path.exists():
        return [], {}
    with open(path, newline="", encoding="utf-8") as f:
        r = csv.reader(f)
        h = next(r)
        return h, {row[key]: dict(zip(h, row)) for row in r}


def country_year(id, title, description, domain, source, source_url, licence, cell, names, meta, cols, region="World", min_rows=200):
    """cell: {(code, year): {column: value}}; names: {code: label}."""
    cols = [c for c in cols if any(c in v for v in cell.values())]
    rows = [[c, names.get(c, c), y] + [num(v.get(col)) for col in cols] for (c, y), v in sorted(cell.items())]
    rows = [r for r in rows if any(x != "" for x in r[3:])]
    assert len(rows) >= min_rows, f"{id}: only {len(rows)} rows"
    return bd.spec(id, title, description, region, domain, source, source_url, licence, ["code", "year"], "year", "year",
                   COUNTRY, ["code", "country", "year"] + cols, rows, meta)


def series(id, title, description, region, domain, source, source_url, licence, cell, meta, cols, step, min_rows=12):
    """cell: {'YYYY-MM-DD': {column: value}}; step says how far apart the dates are: day, week, month, quarter or year."""
    cols = [c for c in cols if any(c in v for v in cell.values())]
    rows = [[d] + [num(v.get(c)) for c in cols] for d, v in sorted(cell.items())]
    rows = [r for r in rows if any(x != "" for x in r[1:])]
    assert len(rows) >= min_rows, f"{id}: only {len(rows)} rows"
    assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[0]) for r in rows), f"{id}: a date is not YYYY-MM-DD"
    out = bd.spec(id, title, description, region, domain, source, source_url, licence, ["date"], "date", "date", None,
                  ["date"] + cols, rows, meta)
    out["step"] = step
    return out


def table(id, title, description, region, domain, source, source_url, licence, keys, time_col, time_type, entity, header, rows, meta, min_rows=5):
    assert len(rows) >= min_rows, f"{id}: only {len(rows)} rows"
    k = [header.index(c) for c in keys]
    assert len({tuple(r[i] for i in k) for r in rows}) == len(rows), f"{id}: key columns do not identify a row"
    return bd.spec(id, title, description, region, domain, source, source_url, licence, keys, time_col, time_type, entity, header, rows, meta)


# ---------- World Bank: themed sets of indicators ----------
def wb_codes(source):
    """Every indicator id the World Bank lists for one of its databases."""
    out, page, pages = {}, 1, 1
    while page <= pages:
        j = J(f"https://api.worldbank.org/v2/indicator?source={source}&format=json&per_page=1000&page={page}")
        pages = int(j[0]["pages"])
        for it in j[1] or []:
            out[it["id"]] = it.get("name", "")
        page += 1
    return out


def wb_data360(database, ind):
    """The same figures from the World Bank's newer Data360 service, for databases that have moved there."""
    got, names, skip = {}, {}, 0
    code = f"WB_{database}_" + ind.replace(".", "_")
    while True:
        j = J(f"https://data360api.worldbank.org/data360/data?DATABASE_ID=WB_{database}&INDICATOR={code}&skip={skip}")
        rows = j.get("value") or []
        for r in rows:
            c, y, v = r.get("REF_AREA"), str(r.get("TIME_PERIOD", ""))[:4], num(r.get("OBS_VALUE"))
            if c and y.isdigit() and v is not None:
                got[(c, int(y))] = v
        skip += len(rows)
        if not rows or skip >= int(j.get("count", 0)):
            break
        time.sleep(0.1)
    return got


def wb_set(id, title, description, domain, source, codes, source_param=None, relabel=None, source_url="https://data.worldbank.org", data360=None, labels=None):
    """One country-and-year table from a list of World Bank indicator codes. Titles and units come from the World Bank itself."""
    cell, names, meta, cols, missed = {}, {}, {}, [], []
    listed = {}
    if source_param:
        try:
            listed = wb_codes(source_param)
        except Exception as e:
            print(f"  {id}: could not list database {source_param}: {str(e)[:80]}")
    flat = lambda x: re.sub(r"[^A-Z0-9]", "", x.upper())
    for ind in codes:
        try:
            page, pages, got, label = 1, 1, {}, ""
            real = ind if (not listed or ind in listed) else next((k for k in listed if flat(k).endswith(flat(ind))), ind)
            base = f"https://api.worldbank.org/v2/country/all/indicator/{real}?format=json&per_page=20000"
            try:
                while page <= pages:
                    j = None
                    for q in ([f"&source={source_param}", "&date=1960:2035"] if source_param else ["&date=1960:2035"]):     # databases other than the main one reject a date range
                        j = J(f"{base}{q}&page={page}")
                        if isinstance(j, list) and len(j) >= 2:
                            break
                    if not isinstance(j, list) or len(j) < 2:
                        raise ValueError(str(j)[:120])
                    pages = int(j[0]["pages"])
                    for it in j[1] or []:
                        code = it.get("countryiso3code")
                        if code and it.get("value") is not None:
                            got[(code, int(it["date"]))] = it["value"]
                            names[code] = it["country"]["value"]
                            label = label or it["indicator"]["value"]
                    page += 1
            except Exception:
                if not data360:
                    raise
                got = wb_data360(data360, ind)
                label = (labels or {}).get(ind, ind)
            if len(got) < 50:
                raise ValueError(f"{len(got)} values")
            t, u = relabel(label, ind) if relabel else split_unit(label)
            col = slug(t)
            if col in meta:
                col = slug(t, 40) + "_" + slug(ind.split(".")[-1])
            meta[col] = dict(title=t, unit=u, description=f"World Bank indicator {ind}: {label}.")
            cols.append(col)
            for k, v in got.items():
                cell.setdefault(k, {})[col] = v
        except Exception as e:
            missed.append(f"{ind}: {str(e)[:70]}")
        time.sleep(0.15)
    if missed:
        print(f"  {id}: {len(missed)} of {len(codes)} indicators not loaded:", "; ".join(missed[:8]))
        if listed:
            print(f"  {id}: database {source_param} lists {len(listed)} codes, for example {list(listed)[:14]}")
    assert len(cols) >= max(3, len(codes) // 2), f"{id}: only {len(cols)} of {len(codes)} indicators loaded"
    if not names or len(names) < len({k[0] for k in cell}):
        known = iso()["name"]
        for c in {k[0] for k in cell}:
            names.setdefault(c, known.get(c, c))
    return country_year(id, title, description, domain, source, source_url, "CC BY 4.0", cell, names, meta, cols)


WGI = {"CC": "Control of corruption", "GE": "Government effectiveness", "PV": "Political stability and absence of violence", "RQ": "Regulatory quality", "RL": "Rule of law", "VA": "Voice and accountability"}


def wgi_label(label, ind):
    name = WGI[ind.split(".")[0]]
    if ind.endswith(".EST"):
        return name, "estimate, about -2.5 (weak) to 2.5 (strong)"
    kind = label.split(" - ", 1)[-1].strip() if " - " in label else "governance score, 0 to 100"
    return (f"{name}, score out of 100", "score, 0 (weakest) to 100 (strongest)") if "100" in kind else (f"{name}, {kind[:1].lower() + kind[1:]}", "")


WB_PLAIN = {  # everyday names for the indicators in the sets added in December 2026
    "SP.URB.TOTL": ("People living in towns and cities", "people"), "SP.URB.GROW": ("Urban population growth", "% a year"), "SP.RUR.TOTL.ZG": ("Rural population growth", "% a year"),
    "EN.URB.MCTY": ("People in cities of more than a million", "people"), "EN.URB.MCTY.TL.ZS": ("Share of people in cities of more than a million", "% of population"), "EN.URB.LCTY": ("People in the largest city", "people"),
    "EN.URB.LCTY.UR.ZS": ("Share of city dwellers in the largest city", "% of urban population"), "EG.ELC.ACCS.UR.ZS": ("Electricity access in towns and cities", "% of urban population"), "SH.H2O.BASW.UR.ZS": ("Basic drinking water, towns and cities", "% of urban population"),
    "SH.H2O.BASW.RU.ZS": ("Basic drinking water, countryside", "% of rural population"), "SH.STA.BASS.UR.ZS": ("Basic sanitation, towns and cities", "% of urban population"), "SH.STA.BASS.RU.ZS": ("Basic sanitation, countryside", "% of rural population"),
    "SH.STA.ODFC.ZS": ("People without any toilet (open defecation)", "% of population"), "SH.STA.HYGN.ZS": ("Handwashing with soap and water at home", "% of population"), "SH.STA.WASH.P5": ("Deaths from unsafe water, sanitation and hygiene", "per 100,000 people"),
    "ER.H2O.FWAG.ZS": ("Freshwater used by farms", "% of all freshwater taken"), "ER.H2O.FWDM.ZS": ("Freshwater used by homes and services", "% of all freshwater taken"), "ER.H2O.FWIN.ZS": ("Freshwater used by industry", "% of all freshwater taken"),
    "ER.H2O.INTR.K3": ("Renewable freshwater inside the country", "billion cubic metres a year"), "ER.GDP.FWTL.M3.KD": ("Water productivity: GDP per cubic metre of freshwater", "constant 2015 US$"), "DT.DOD.DECT.CD": ("Foreign debt", "current US$"),
    "DT.TDS.DECT.CD": ("Foreign debt repayments and interest in the year", "current US$"), "DT.TDS.DECT.EX.ZS": ("Foreign debt service as a share of exports", "% of exports and primary income"), "DT.TDS.DECT.GN.ZS": ("Foreign debt service as a share of national income", "% of GNI"),
    "DT.DOD.DSTC.CD": ("Short-term foreign debt", "current US$"), "DT.DOD.DPPG.CD": ("Government and government-guaranteed foreign debt", "current US$"), "DT.DOD.PVLX.CD": ("Foreign debt, present value", "current US$"),
    "DT.DOD.MWBG.CD": ("Owed to the World Bank", "current US$"), "DT.DOD.DIMF.CD": ("Owed to the International Monetary Fund", "current US$"), "GC.XPN.INTP.RV.ZS": ("Interest payments as a share of government revenue", "% of revenue"),
    "DT.ODA.ODAT.CD": ("Development aid received", "current US$"), "DT.ODA.ALLD.CD": ("Development aid and official aid received", "current US$"), "DT.ODA.ODAT.XP.ZS": ("Aid received as a share of government spending", "% of central government expense"),
    "DC.DAC.TOTL.CD": ("Aid received directly from donor countries", "current US$"), "SH.STA.BRTW.ZS": ("Babies born with low birth weight", "% of births"), "SH.STA.BFED.ZS": ("Babies fed only breast milk", "% of babies under 6 months"),
    "SH.STA.ANV4.ZS": ("Pregnant women seen at least four times", "% of pregnant women"), "SH.MMR.LEVE": ("Maternity leave", "weeks"), "SP.REG.BRTH.ZS": ("Births officially registered", "% of children under 5"),
    "SH.VAC.TTNS.ZS": ("Newborns protected against tetanus", "% of newborns"), "SP.DYN.CONM.ZS": ("Women using modern contraception", "% of married women ages 15 to 49"), "SP.DYN.WFRT": ("Number of children women want", "births per woman"),
    "SP.UWT.TFRT": ("Women with an unmet need for contraception", "% of married women ages 15 to 49"), "IC.BUS.NREG": ("New companies registered", "companies"), "IP.IDS.NRCT": ("Industrial designs filed by people from abroad", "designs"),
    "SP.POP.TECH.RD.P6": ("Technicians in research and development", "per million people"), "BX.GSR.ROYL.CD": ("Money earned from patents, brands and copyright abroad", "current US$"), "BM.GSR.ROYL.CD": ("Money paid abroad for patents, brands and copyright", "current US$"),
    "NV.IND.MANF.ZS": ("Manufacturing as a share of the economy", "% of GDP"), "NV.IND.MANF.CD": ("Manufacturing output (value added)", "current US$"), "NV.MNF.TECH.ZS.UN": ("Medium and high-tech share of manufacturing", "% of manufacturing value added"),
    "CM.MKT.LDOM.NO": ("Companies listed on the stock exchange", "companies"), "CM.MKT.TRNR": ("Share turnover on the stock exchange", "% of the value of listed companies"), "CM.MKT.TRAD.GD.ZS": ("Value of shares traded", "% of GDP"),
    "NE.GDI.FTOT.ZS": ("Fixed investment as a share of the economy", "% of GDP"), "IC.FRM.OUTG.ZS": ("Sales lost to power cuts", "% of sales of affected companies"), "IC.FRM.TRNG.ZS": ("Companies that train their staff", "% of companies"),
    "TX.VAL.FUEL.ZS.UN": ("Fuel as a share of goods exports", "% of goods exports"), "TX.VAL.MMTL.ZS.UN": ("Metals and ores as a share of goods exports", "% of goods exports"), "TX.VAL.AGRI.ZS.UN": ("Farm raw materials as a share of goods exports", "% of goods exports"),
    "TX.VAL.MANF.ZS.UN": ("Factory goods as a share of goods exports", "% of goods exports"), "TM.VAL.FUEL.ZS.UN": ("Fuel as a share of goods imports", "% of goods imports"), "TM.VAL.MANF.ZS.UN": ("Factory goods as a share of goods imports", "% of goods imports"),
    "BX.GSR.NFSV.CD": ("Exports of services", "current US$"), "BM.GSR.NFSV.CD": ("Imports of services", "current US$"), "TX.VAL.TRVL.ZS.WT": ("Travel as a share of service exports", "% of commercial service exports"),
    "TX.VAL.TRAN.ZS.WT": ("Transport as a share of service exports", "% of commercial service exports"), "NY.GDP.PETR.RT.ZS": ("Oil earnings above cost (oil rents)", "% of GDP"), "NY.GDP.NGAS.RT.ZS": ("Gas earnings above cost (natural gas rents)", "% of GDP"),
    "NY.GDP.COAL.RT.ZS": ("Coal earnings above cost (coal rents)", "% of GDP"), "NY.GDP.MINR.RT.ZS": ("Mineral earnings above cost (mineral rents)", "% of GDP"),
}
WB_SETS = [
    ("governance-indicators", "Governance: corruption, rule of law, stability and three more",
     "Six measures of how countries are governed, each as an estimate and as a score out of 100, for the years since 1996.",
     "Government and finance", "World Bank, Worldwide Governance Indicators",
     ["CC.EST", "CC.SC", "GE.EST", "GE.SC", "PV.EST", "PV.SC", "RQ.EST", "RQ.SC", "RL.EST", "RL.SC", "VA.EST", "VA.SC"],
     dict(source_param=3, relabel=wgi_label, source_url="https://www.worldbank.org/en/publication/worldwide-governance-indicators", data360="WGI",
          labels={a + b: f"{n}: {k}" for a, n in WGI.items() for b, k in ((".EST", "governance estimate"), (".SC", "governance score, 0 to 100"))})),
    ("health-indicators", "Health: spending, disease, mothers and children, causes of death",
     "Health systems and outcomes by country and year, compiled by the World Bank from the World Health Organization, UNICEF and UN agencies.",
     "Health", "World Bank, World Development Indicators (WHO, UNICEF and UN sources)",
     ["SH.XPD.CHEX.PC.CD", "SH.XPD.OOPC.CH.ZS", "SH.XPD.GHED.GD.ZS", "SH.MED.BEDS.ZS", "SH.MED.NUMW.P3", "SH.IMM.IDPT", "SH.TBS.INCD", "SH.DYN.AIDS.ZS",
      "SH.MLR.INCD.P3", "SH.STA.STNT.ME.ZS", "SH.STA.WAST.ZS", "SH.STA.OWGH.ME.ZS", "SH.ANM.ALLW.ZS", "SH.STA.BRTC.ZS", "SP.ADO.TFRT", "SH.DYN.NMRT",
      "SP.DYN.CDRT.IN", "SP.DYN.CBRT.IN", "SH.DTH.COMM.ZS", "SH.DTH.NCOM.ZS", "SH.DTH.INJR.ZS", "SH.STA.SUIC.P5", "SH.STA.TRAF.P5", "SH.PRV.SMOK",
      "SH.ALC.PCAP.LI", "SH.STA.DIAB.ZS", "SH.DYN.NCOM.ZS", "SH.H2O.SMDW.ZS", "SH.STA.SMSS.ZS", "SH.STA.AIRP.P5",
      "SP.DYN.LE00.FE.IN", "SP.DYN.LE00.MA.IN", "SH.STA.ANVC.ZS", "SP.DYN.CONU.ZS"], {}),
    ("education-indicators", "Education: enrolment, completion, literacy, teachers and learning",
     "Schooling by country and year, compiled by the World Bank from the UNESCO Institute for Statistics.",
     "People and society", "World Bank, World Development Indicators (UNESCO Institute for Statistics)",
     ["SE.PRE.ENRR", "SE.PRM.NENR", "SE.PRM.CMPT.ZS", "SE.SEC.NENR", "SE.SEC.CMPT.LO.ZS", "SE.ADT.1524.LT.ZS", "SE.ADT.LITR.FE.ZS", "SE.ADT.LITR.MA.ZS",
      "SE.PRM.UNER", "SE.PRM.UNER.ZS", "SE.PRM.ENRL.TC.ZS", "SE.SEC.ENRL.TC.ZS", "SE.XPD.TOTL.GB.ZS", "SE.ENR.PRSC.FM.ZS", "SE.ENR.TERT.FM.ZS",
      "SE.COM.DURS", "SE.PRM.TCAQ.ZS", "SE.LPV.PRIM", "SE.TER.CUAT.BA.ZS", "SE.SEC.CUAT.UP.ZS", "HD.HCI.OVRL", "SE.TER.ENRR.FE"], {}),
    ("gender-indicators", "Women and men: work, law, management, marriage and money",
     "How women's lives compare with men's by country and year: work, legal rights, leadership, marriage and access to finance.",
     "People and society", "World Bank, World Development Indicators and Gender Data Portal",
     ["SL.TLF.CACT.MA.ZS", "SL.TLF.CACT.FM.ZS", "SL.EMP.SMGT.FE.ZS", "SP.M18.2024.FE.ZS", "SG.VAW.1549.ZS", "IC.FRM.FEMO.ZS",
      "SL.UEM.TOTL.FE.ZS", "SL.UEM.TOTL.MA.ZS", "FX.OWN.TOTL.FE.ZS", "FX.OWN.TOTL.MA.ZS", "SP.POP.TOTL.FE.ZS", "SL.EMP.WORK.FE.ZS", "SL.EMP.VULN.FE.ZS",
      "SE.SEC.ENRR.FE", "SG.GEN.MNST.ZS"], {}),
    ("poverty-and-inequality", "Poverty and inequality: poverty lines, income shares, shared prosperity",
     "Who is poor and how income is shared, by country and year, from household surveys compiled by the World Bank.",
     "People and society", "World Bank, Poverty and Inequality Platform, via World Development Indicators",
     ["SI.POV.LMIC", "SI.POV.UMIC", "SI.POV.NAHC", "SI.POV.GAPS", "SI.DST.FRST.20", "SI.DST.05TH.20", "SI.DST.10TH.10", "SI.DST.FRST.10",
      "SI.DST.50MD", "SI.POV.SOPO", "EN.POP.SLUM.UR.ZS"], {}),
    ("environment-indicators", "Environment: protected land and sea, water, threatened species, land",
     "Nature and natural resources by country and year, compiled by the World Bank from FAO, the IUCN Red List, AQUASTAT and UN Environment.",
     "Climate and environment", "World Bank, World Development Indicators (FAO, IUCN, AQUASTAT and UN sources)",
     ["ER.PTD.TOTL.ZS", "ER.LND.PTLD.ZS", "ER.MRN.PTMR.ZS", "AG.LND.FRST.K2", "ER.H2O.FWTL.ZS", "ER.H2O.FWTL.K3", "ER.H2O.INTR.PC", "ER.H2O.FWST.ZS",
      "EN.MAM.THRD.NO", "EN.BIR.THRD.NO", "EN.FSH.THRD.NO", "EN.HPT.THRD.NO", "EN.ATM.PM25.MC.ZS", "AG.LND.ARBL.ZS", "AG.LND.ARBL.HA.PC",
      "AG.LND.TOTL.K2", "AG.SRF.TOTL.K2", "NY.GDP.TOTL.RT.ZS", "NY.GDP.FRST.RT.ZS", "AG.LND.EL5M.ZS", "EN.POP.EL5M.ZS", "EG.USE.PCAP.KG.OE",
      "EG.CFT.ACCS.ZS", "EG.ELC.ACCS.RU.ZS", "AG.LND.PRCP.MM", "EN.GHG.ALL.PC.CE.AR5"], {}),
    ("trade-and-finance", "Trade, money and government finance",
     "Trade, debt, reserves, remittances, banking and public finances by country and year.",
     "Economy and development", "World Bank, World Development Indicators (IMF, WTO, UNCTAD and national sources)",
     ["NE.TRD.GNFS.ZS", "TX.VAL.MRCH.CD.WT", "TM.VAL.MRCH.CD.WT", "TG.VAL.TOTL.GD.ZS", "TM.TAX.MRCH.WM.AR.ZS", "BX.TRF.PWKR.DT.GD.ZS", "BX.TRF.PWKR.CD.DT",
      "FI.RES.TOTL.CD", "DT.DOD.DECT.GN.ZS", "GC.DOD.TOTL.GD.ZS", "GC.XPN.TOTL.GD.ZS", "GC.REV.XGRT.GD.ZS", "FS.AST.PRVT.GD.ZS", "CM.MKT.LCAP.GD.ZS",
      "FR.INR.LEND", "FR.INR.RINR", "FB.BNK.CAPA.ZS", "FB.AST.NPER.ZS", "FX.OWN.TOTL.ZS", "FB.CBK.BRCH.P5", "FB.ATM.TOTL.P5", "BX.KLT.DINV.CD.WD",
      "BM.KLT.DINV.WD.GD.ZS", "DT.ODA.ODAT.GN.ZS", "DT.ODA.ODAT.PC.ZS", "NY.GDP.DEFL.KD.ZG", "PA.NUS.PPP", "NY.GDP.MKTP.PP.CD", "NY.GDP.MKTP.KD",
      "NY.GDP.PCAP.KD", "NY.GDP.PCAP.KD.ZG", "NE.CON.PRVT.ZS", "NE.CON.GOVT.ZS", "IC.BUS.NDNS.ZS", "LP.LPI.OVRL.XQ"], {}),
    ("technology-and-transport", "Technology and transport: broadband, patents, research, flights, ports, rail",
     "How connected and inventive countries are, by year: internet and phones, patents and research, air, sea and rail traffic, tourism.",
     "Science and technology", "World Bank, World Development Indicators (ITU, WIPO, UNESCO, ICAO and UN sources)",
     ["IT.NET.BBND.P2", "IT.NET.SECR.P6", "IT.MLT.MAIN.P2", "IP.PAT.RESD", "IP.PAT.NRES", "IP.JRN.ARTC.SC", "SP.POP.SCIE.RD.P6",
      "TX.VAL.TECH.CD", "TX.VAL.ICTG.ZS.UN", "BX.GSR.CCIS.ZS", "IS.AIR.PSGR", "IS.AIR.DPRT", "IS.AIR.GOOD.MT.K1", "IS.SHP.GOOD.TU", "IS.RRS.TOTL.KM",
      "IS.RRS.PASG.KM", "ST.INT.RCPT.CD", "ST.INT.DPRT"], {}),
    ("labour-indicators", "Work: employment, youth out of work, sectors and kinds of jobs",
     "Jobs by country and year: who works, in which sector and on what terms, from International Labour Organization estimates compiled by the World Bank.",
     "People and society", "World Bank, World Development Indicators (International Labour Organization, ILOSTAT)",
     ["SL.EMP.TOTL.SP.ZS", "SL.TLF.CACT.ZS", "SL.UEM.1524.ZS", "SL.UEM.NEET.ZS", "SL.AGR.EMPL.ZS", "SL.IND.EMPL.ZS", "SL.SRV.EMPL.ZS", "SL.EMP.SELF.ZS",
      "SL.EMP.WORK.ZS", "SL.EMP.VULN.ZS", "SL.TLF.TOTL.IN", "SL.GDP.PCAP.EM.KD", "SL.TLF.0714.ZS", "SL.UEM.ADVN.ZS", "SL.TLF.PART.ZS", "SL.EMP.MPYR.ZS"], {}),
    ("food-and-agriculture", "Food and farming: yields, production, fisheries, hunger",
     "Farming and food by country and year, compiled by the World Bank from the Food and Agriculture Organization (FAOSTAT).",
     "Economy and development", "World Bank, World Development Indicators (Food and Agriculture Organization, FAOSTAT)",
     ["AG.YLD.CREL.KG", "AG.PRD.CREL.MT", "AG.PRD.FOOD.XD", "AG.PRD.CROP.XD", "AG.PRD.LVSK.XD", "AG.CON.FERT.ZS", "ER.FSH.PROD.MT", "ER.FSH.AQUA.MT",
      "ER.FSH.CAPT.MT", "AG.LND.IRIG.AG.ZS", "AG.LND.CREL.HA", "SN.ITK.SVFI.ZS", "SN.ITK.MSFI.ZS", "NV.AGR.EMPL.KD", "TM.VAL.FOOD.ZS.UN",
      "TX.VAL.FOOD.ZS.UN", "SP.RUR.TOTL.ZS", "SP.RUR.TOTL"], {}),
    ("cities-and-urban-life", "Cities: how many people live in them, and how fast they grow",
     "Urban life by country and year: people living in towns and cities, in the largest city and in cities of more than a million, how fast that is changing, and electricity in cities.",
     "People and society", "World Bank, World Development Indicators (UN World Urbanization Prospects and others)",
     ["SP.URB.TOTL", "SP.URB.GROW", "SP.RUR.TOTL.ZG", "EN.URB.MCTY", "EN.URB.MCTY.TL.ZS", "EN.URB.LCTY", "EN.URB.LCTY.UR.ZS", "EG.ELC.ACCS.UR.ZS"], dict(relabel=lambda label, ind: WB_PLAIN[ind])),
    ("water-and-sanitation", "Water and sanitation: clean water, toilets, handwashing and who uses the water",
     "Who has clean water and a decent toilet, in towns and in the countryside, and how much of the water goes to farms, factories and homes.",
     "Health", "World Bank, World Development Indicators (WHO and UNICEF Joint Monitoring Programme, and FAO AQUASTAT)",
     ["SH.H2O.BASW.UR.ZS", "SH.H2O.BASW.RU.ZS", "SH.STA.BASS.UR.ZS", "SH.STA.BASS.RU.ZS", "SH.STA.ODFC.ZS", "SH.STA.HYGN.ZS", "SH.STA.WASH.P5",
      "ER.H2O.FWAG.ZS", "ER.H2O.FWDM.ZS", "ER.H2O.FWIN.ZS", "ER.H2O.INTR.K3", "ER.GDP.FWTL.M3.KD"], dict(relabel=lambda label, ind: WB_PLAIN[ind])),
    ("debt-and-aid", "Foreign debt and aid: what countries owe, repay, give and receive",
     "Money owed abroad and aid, by country and year: the size of the debt, what it costs to service, who it is owed to, and official aid received and given.",
     "Economy and development", "World Bank, International Debt Statistics, and OECD Development Assistance Committee",
     ["DT.DOD.DECT.CD", "DT.TDS.DECT.CD", "DT.TDS.DECT.EX.ZS", "DT.TDS.DECT.GN.ZS", "DT.DOD.DSTC.CD", "DT.DOD.DPPG.CD", "DT.DOD.PVLX.CD", "DT.DOD.MWBG.CD", "DT.DOD.DIMF.CD",
      "GC.XPN.INTP.RV.ZS", "DT.ODA.ODAT.CD", "DT.ODA.ALLD.CD", "DT.ODA.ODAT.XP.ZS", "DC.DAC.TOTL.CD"], dict(relabel=lambda label, ind: WB_PLAIN[ind])),
    ("mothers-and-newborns", "Mothers and newborns: care, birth weight, breastfeeding and family planning",
     "The start of life by country and year: care during pregnancy, babies born small, breastfeeding, births registered, and access to family planning.",
     "Health", "World Bank, World Development Indicators (UNICEF, WHO, UN Population Division and household surveys)",
     ["SH.STA.BRTW.ZS", "SH.STA.BFED.ZS", "SH.STA.ANV4.ZS", "SH.MMR.LEVE", "SP.REG.BRTH.ZS", "SH.VAC.TTNS.ZS", "SP.DYN.CONM.ZS", "SP.DYN.WFRT", "SP.UWT.TFRT"], dict(relabel=lambda label, ind: WB_PLAIN[ind])),
    ("business-and-innovation", "Business, factories, ideas and investment",
     "How business works in each country, by year: new companies, factories, designs, payments for ideas, investment, and what companies say holds them back.",
     "Economy and development", "World Bank, World Development Indicators (WIPO, IMF, UNIDO, World Bank Enterprise Surveys and others)",
     ["IC.BUS.NREG", "IP.IDS.NRCT", "SP.POP.TECH.RD.P6", "BX.GSR.ROYL.CD", "BM.GSR.ROYL.CD", "NV.IND.MANF.ZS", "NV.IND.MANF.CD", "NV.MNF.TECH.ZS.UN", "CM.MKT.LDOM.NO",
      "CM.MKT.TRNR", "CM.MKT.TRAD.GD.ZS", "NE.GDI.FTOT.ZS", "IC.FRM.OUTG.ZS", "IC.FRM.TRNG.ZS"], dict(relabel=lambda label, ind: WB_PLAIN[ind])),
    ("exports-by-kind", "What countries sell and buy: fuel, metals, food, factory goods and services",
     "The make-up of trade by country and year, and how much of the economy rests on oil, gas, coal and minerals.",
     "Economy and development", "World Bank, World Development Indicators (UN Comtrade, IMF and World Bank estimates)",
     ["TX.VAL.FUEL.ZS.UN", "TX.VAL.MMTL.ZS.UN", "TX.VAL.AGRI.ZS.UN", "TX.VAL.MANF.ZS.UN", "TM.VAL.FUEL.ZS.UN", "TM.VAL.MANF.ZS.UN", "BX.GSR.NFSV.CD", "BM.GSR.NFSV.CD", "TX.VAL.TRVL.ZS.WT", "TX.VAL.TRAN.ZS.WT",
      "NY.GDP.PETR.RT.ZS", "NY.GDP.NGAS.RT.ZS", "NY.GDP.COAL.RT.ZS", "NY.GDP.MINR.RT.ZS"], dict(relabel=lambda label, ind: WB_PLAIN[ind])),
]


# ---------- IMF World Economic Outlook ----------
IMF = [  # code, column, title, unit, multiply by
    ("NGDP_RPCH", "real_gdp_growth", "Real GDP growth (IMF)", "% per year", 1),
    ("NGDPD", "gdp", "GDP, current prices (IMF)", "current US$", 1e9),
    ("NGDPDPC", "gdp_per_person", "GDP per person, current prices (IMF)", "current US$", 1),
    ("PPPPC", "gdp_per_person_ppp", "GDP per person, purchasing power parity (IMF)", "current international $", 1),
    ("PPPSH", "share_of_world_gdp", "Share of world GDP, purchasing power parity (IMF)", "% of world GDP", 1),
    ("PCPIPCH", "inflation", "Inflation, average consumer prices (IMF)", "% per year", 1),
    ("PCPIEPCH", "inflation_end_of_year", "Inflation, end of year (IMF)", "% per year", 1),
    ("LUR", "unemployment_rate", "Unemployment rate (IMF)", "% of labor force", 1),
    ("LP", "population", "Population (IMF)", "people", 1e6),
    ("BCA_NGDPD", "current_account_balance", "Current account balance (IMF)", "% of GDP", 1),
    ("GGXWDG_NGDP", "government_debt", "Government gross debt (IMF)", "% of GDP", 1),
    ("GGXCNL_NGDP", "government_balance", "Government net lending or borrowing (IMF)", "% of GDP", 1),
    ("GGR_NGDP", "government_revenue", "Government revenue (IMF)", "% of GDP", 1),
    ("GGX_NGDP", "government_spending", "Government spending (IMF)", "% of GDP", 1),
]


def imf():
    base = "https://www.imf.org/external/datamapper/api/v1/"
    names = {}
    for kind in ("countries", "regions", "groups"):
        try:
            for code, v in (J(base + kind).get(kind) or {}).items():
                if v.get("label"):
                    names[code] = v["label"]
        except Exception as e:
            print("  imf labels", kind, str(e)[:60])
        time.sleep(0.5)
    assert len(names) > 150, "IMF country list not loaded"
    alias = {"WEOWORLD": "WLD", "UVK": "XKX", "WBG": "PSE"}
    past, future, loaded = {}, {}, []
    for code, col, title, unit, k in IMF:
        try:
            vals = J(base + code)["values"][code]
            n = 0
            for c, by in vals.items():
                if c not in names:
                    continue
                for y, v in by.items():
                    if v is None:
                        continue
                    (past if int(y) <= THIS_YEAR else future).setdefault((alias.get(c, c), int(y)), {})[col] = v * k
                    n += 1
            if n < 500:
                raise ValueError(f"{n} values")
            loaded.append(col)
        except Exception as e:
            print(f"  imf {code}: {str(e)[:70]}")
        time.sleep(0.5)
    assert len(loaded) >= 6, f"only {len(loaded)} IMF indicators loaded"
    names = {alias.get(c, c): n for c, n in names.items()}
    names["WLD"] = "World"
    meta = {col: dict(title=title, unit=unit, description=f"IMF World Economic Outlook series {code}. Recent years are IMF estimates.") for code, col, title, unit, _ in IMF}
    url, src = "https://www.imf.org/external/datamapper/datasets/WEO", "International Monetary Fund, World Economic Outlook"
    lic = "Free to use with attribution (IMF copyright and usage terms)"
    out = [country_year("imf-world-economic-outlook", "IMF World Economic Outlook: growth, inflation, debt, jobs",
                        "The IMF's own figures for every economy, from 1980 to this year. The latest years are estimates.",
                        "Economy and development", src, url, lic, past, names, meta, loaded)]
    if future:
        fmeta = {c: dict(title=m["title"].replace(" (IMF)", ", IMF projection"), unit=m["unit"], description=m["description"].replace("Recent years are IMF estimates.", "These are projections, not measurements.")) for c, m in meta.items()}
        out.append(country_year("imf-projections", "IMF projections for the next five years",
                                "What the IMF expects for growth, inflation, debt and jobs in each economy over the coming years. Projections, not measurements.",
                                "Economy and development", src, url, lic, future, names, fmeta, loaded, min_rows=100))
    return out


# ---------- United Nations: population estimates and projections ----------
WPP = [  # column in the UN file, our column, title, unit, multiply by
    ("TPopulation1July", "population", "Population (UN)", "people", 1000), ("PopDensity", "population_density", "Population density (UN)", "people per km²", 1),
    ("MedianAgePop", "median_age", "Median age", "years", 1), ("PopGrowthRate", "population_growth_rate", "Population growth rate (UN)", "% per year", 1),
    ("TFR", "total_fertility_rate", "Total fertility rate (UN)", "births per woman", 1), ("CBR", "birth_rate", "Birth rate (UN)", "births per 1,000 people", 1),
    ("CDR", "death_rate", "Death rate (UN)", "deaths per 1,000 people", 1), ("LEx", "life_expectancy", "Life expectancy at birth (UN)", "years", 1),
    ("LExMale", "life_expectancy_men", "Life expectancy at birth, men (UN)", "years", 1), ("LExFemale", "life_expectancy_women", "Life expectancy at birth, women (UN)", "years", 1),
    ("IMR", "infant_mortality_rate", "Infant mortality rate (UN)", "deaths per 1,000 live births", 1), ("Q5", "under_5_mortality_rate", "Under-five mortality rate (UN)", "deaths per 1,000 live births", 1),
    ("Births", "births", "Births in the year", "births", 1000), ("Deaths", "deaths", "Deaths in the year", "deaths", 1000),
    ("NetMigrations", "net_migration", "Net migration in the year (UN)", "people", 1000), ("CNMR", "net_migration_rate", "Net migration rate", "per 1,000 people", 1),
    ("PopSexRatio", "sex_ratio", "Sex ratio", "men per 100 women", 1), ("NatChangeRT", "natural_change_rate", "Rate of natural change", "per 1,000 people", 1),
]


def un_population():
    urls = ["https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/CSV_FILES/WPP2024_Demographic_Indicators_Medium.csv.gz",
            "https://population.un.org/wpp/Download/Files/1_Indicator%20(Standard)/CSV_FILES/WPP2024_Demographic_Indicators_Medium.csv.gz"]
    raw, err = None, ""
    for u in urls:
        try:
            raw = fetch(u, timeout=300)
            break
        except Exception as e:
            err = str(e)[:80]
    assert raw, "UN population file not reachable: " + err
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    past, future, names = {}, {}, {}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8-sig", "replace"))):
        code = r.get("ISO3_code") or ("WLD" if r.get("Location") == "World" else "")
        if not code or not r.get("Time", "").isdigit():
            continue
        y = int(r["Time"])
        names[code] = r["Location"]
        row = {col: float(r[f]) * k for f, col, _, _, k in WPP if r.get(f) not in ("", None)}
        if row:
            (past if y <= THIS_YEAR else future)[(code, y)] = row
    cols = [c for _, c, _, _, _ in WPP]
    meta = {c: dict(title=t, unit=u, description=f"UN World Population Prospects 2024, medium variant, column {f}. Figures up to 2023 are estimates; later years are projections.") for f, c, t, u, _ in WPP}
    src, url, lic = "United Nations, World Population Prospects 2024", "https://population.un.org/wpp/", "CC BY 3.0 IGO"
    out = [country_year("un-population", "Population, births, deaths and migration since 1950 (UN)",
                        "The United Nations' demographic figures for every country: population, age, fertility, life expectancy, deaths and migration.",
                        "People and society", src, url, lic, past, names, meta, cols)]
    if future:
        fmeta = {c: dict(title=m["title"].replace(" (UN)", "") + ", UN projection", unit=m["unit"], description="UN World Population Prospects 2024, medium-variant projection. A projection, not a measurement.") for c, m in meta.items()}
        out.append(country_year("un-population-projections", "Population projections to 2100 (UN)",
                                "Where the United Nations expects each country's population, ageing, births and life expectancy to go by 2100, in its medium scenario.",
                                "People and society", src, url, lic, future, names, fmeta, cols))
    return out


# ---------- UNDP: Human Development Index ----------
HDR = [("hdi", "human_development_index", "Human Development Index", "index, 0 to 1"), ("eys", "expected_years_of_schooling", "Expected years of schooling", "years"),
       ("mys", "mean_years_of_schooling", "Mean years of schooling", "years"), ("gnipc", "gni_per_person_ppp", "Gross national income per person (UNDP)", "2021 PPP $"),
       ("ihdi", "inequality_adjusted_hdi", "Inequality-adjusted Human Development Index", "index, 0 to 1"), ("gii", "gender_inequality_index", "Gender Inequality Index", "index, 0 (equal) to 1"),
       ("gdi", "gender_development_index", "Gender Development Index", "ratio of women's HDI to men's"), ("phdi", "planetary_pressures_adjusted_hdi", "Planetary pressures-adjusted Human Development Index", "index, 0 to 1"),
       ("mf", "material_footprint_per_person", "Material footprint per person", "tonnes")]


def undp():
    urls = [f"https://hdr.undp.org/sites/default/files/{y}_HDR/HDR{str(y)[2:]}_Composite_indices_complete_time_series.csv" for y in (THIS_YEAR, THIS_YEAR - 1)] + \
           ["https://hdr.undp.org/sites/default/files/2025_HDR/HDR25_Composite_indices_complete_time_series.csv",
            "https://hdr.undp.org/sites/default/files/2023-24_HDR/HDR23-24_Composite_indices_complete_time_series.csv"]
    raw, err = None, ""
    for u in dict.fromkeys(urls):
        try:
            raw = fetch(u, tries=1).decode("utf-8-sig", "replace")
            if "iso3" in raw[:300].lower():
                break
            raw = None
        except Exception as e:
            err = str(e)[:80]
    assert raw, "UNDP file not reachable: " + err
    cell, names, want = {}, {}, {p: c for p, c, _, _ in HDR}
    for r in csv.DictReader(io.StringIO(raw)):
        code = (r.get("iso3") or "").strip()
        if not code or code.startswith("ZZ"):
            continue
        names[code] = r.get("country", code).strip()
        for k, v in r.items():
            m = re.fullmatch(r"([a-z_0-9]+?)_(\d{4})", k or "")
            if m and m.group(1) in want and v not in ("", None):
                try:
                    cell.setdefault((code, int(m.group(2))), {})[want[m.group(1)]] = float(v)
                except ValueError:
                    pass
    meta = {c: dict(title=t, unit=u, description=f"UNDP Human Development Report, series {p}.") for p, c, t, u in HDR}
    return country_year("human-development-index", "Human Development Index and its parts (UNDP)",
                        "The UN's measure of how well people live: health, schooling and income in one index, with versions adjusted for inequality, gender and pressure on the planet.",
                        "People and society", "United Nations Development Programme, Human Development Report", "https://hdr.undp.org/data-center", "CC BY 3.0 IGO",
                        cell, names, meta, [c for _, c, _, _ in HDR])


# ---------- WHO Global Health Observatory ----------
GHO = {  # WHO indicator code: (column, title, unit)
    "WHOSIS_000002": ("healthy_life_expectancy", "Healthy life expectancy at birth (WHO)", "years"), "WHOSIS_000015": ("life_expectancy_at_60", "Life expectancy at age 60 (WHO)", "years"),
    "NCD_BMI_30A": ("adults_with_obesity", "Adults with obesity (WHO)", "% of adults"), "NCD_BMI_25A": ("adults_overweight", "Adults who are overweight (WHO)", "% of adults"),
    "BP_04": ("adults_with_raised_blood_pressure", "Adults with raised blood pressure (WHO)", "% of adults"), "NCD_PAA": ("adults_not_active_enough", "Adults who are not physically active enough (WHO)", "% of adults"),
    "HWF_0001": ("medical_doctors", "Medical doctors (WHO)", "per 10,000 people"), "HWF_0006": ("nurses_and_midwives", "Nurses and midwives (WHO)", "per 10,000 people"),
    "HWF_0010": ("dentists", "Dentists (WHO)", "per 10,000 people"), "HWF_0014": ("pharmacists", "Pharmacists (WHO)", "per 10,000 people"),
    "SA_0000001688": ("alcohol_per_adult", "Alcohol consumed per adult in a year (WHO)", "litres of pure alcohol"), "M_Est_tob_curr_std": ("adults_using_tobacco", "Adults who use tobacco (WHO)", "% of adults"),
    "MH_12": ("suicide_rate", "Suicide rate (WHO)", "per 100,000 people"), "RS_198": ("road_traffic_death_rate", "Road traffic death rate (WHO)", "per 100,000 people"),
}


def who():
    base, cell, names, meta, cols = "https://ghoapi.azureedge.net/api/", {}, {}, {}, []
    for code, (col, title, unit) in GHO.items():
        try:
            rows = J(base + code + "?$filter=" + urllib.parse.quote("SpatialDimType eq 'COUNTRY'"))["value"]
            both = [r for r in rows if r.get("NumericValue") is not None and (r.get("Dim1") in (None, "", "SEX_BTSX", "BTSX")) and str(r.get("TimeDim", "")).isdigit() and int(r["TimeDim"]) <= THIS_YEAR]
            got = {}
            for r in both:
                got.setdefault((r["SpatialDim"], int(r["TimeDim"])), []).append(r["NumericValue"])
            clean = {k: v[0] for k, v in got.items() if len(v) == 1}
            if len(clean) < 200 or len(clean) < 0.95 * len(got):   # more than one figure for a country and year: the series has breakdowns we cannot pick from safely
                raise ValueError(f"{len(clean)} single values of {len(got)}")
            label = J(base + "Indicator?$filter=" + urllib.parse.quote(f"IndicatorCode eq '{code}'"))["value"][0]["IndicatorName"]
            meta[col] = dict(title=title, unit=unit, description=f"WHO Global Health Observatory indicator {code}: {label}. Both sexes; rates for adults are age-standardized where WHO publishes them that way.")
            cols.append(col)
            for k, v in clean.items():
                cell.setdefault(k, {})[col] = v
        except Exception as e:
            print(f"  who {code}: {str(e)[:80]}")
        time.sleep(0.4)
    assert len(cols) >= 4, f"only {len(cols)} WHO indicators loaded"
    nm = iso()["name"]
    for c, _ in cell:
        names[c] = nm.get(c, c)
    return country_year("who-health-observatory", "WHO health observatory: healthy life, obesity, blood pressure, health workers",
                        "Health measures published by the World Health Organization itself, by country and year.",
                        "Health", "World Health Organization, Global Health Observatory", "https://www.who.int/data/gho", "CC BY-NC-SA 3.0 IGO", cell, names, meta, cols)


# ---------- Our World in Data charts: many original sources, already harmonised by country and year ----------
# What Our World in Data calls a column -> (our column, a title that stands on its own, unit). An empty unit keeps theirs.
OWID_NAMES = {
    "electoral_democracy_index": ("electoral_democracy_index", "Electoral democracy index (V-Dem)", "index, 0 (least democratic) to 1 (most)"),
    "liberal_democracy_index": ("liberal_democracy_index", "Liberal democracy index (V-Dem)", "index, 0 (least democratic) to 1 (most)"),
    "human_rights_index": ("human_rights_index", "Human rights index (V-Dem)", "index, 0 (least protected) to 1 (most)"),
    "rule_of_law_index": ("rule_of_law_index", "Rule of law index (V-Dem)", "index, 0 (weakest) to 1 (strongest)"),
    "women_s_political_empowerment_index": ("womens_political_empowerment_index", "Women's political empowerment index (V-Dem)", "index, 0 (least) to 1 (most)"),
    "press_freedom_index": ("press_freedom_index", "Press freedom index (Reporters Without Borders)", "score, 0 to 100 (most free)"),
    "corruption_perceptions_index_cpi": ("corruption_perceptions_index", "Corruption Perceptions Index (Transparency International)", "score, 0 (highly corrupt) to 100 (very clean)"),
    "military_expenditure": ("military_spending", "Military spending", ""),
    "number_of_nuclear_warheads": ("nuclear_warheads", "Nuclear warheads", "warheads"),
    "homicide_rate_per_100_000_population": ("homicide_rate", "Homicide rate", "homicides per 100,000 people"),
    "fatalities": ("terrorism_deaths", "Deaths from terrorist attacks", "deaths"),
    "attacks": ("terrorist_attacks", "Terrorist attacks", "attacks"),
    "refugees_by_country_of_origin": ("refugees_by_origin", "Refugees, by the country they fled", "people"),
    "refugees_by_country_of_asylum": ("refugees_hosted", "Refugees, by the country hosting them", "people"),
    "agriculture": ("ghg_agriculture", "Greenhouse gas emissions from agriculture", "tonnes of CO2 equivalent"),
    "land_use_change_and_forestry": ("ghg_land_use_change_and_forestry", "Greenhouse gas emissions from land-use change and forestry", "tonnes of CO2 equivalent"),
    "waste": ("ghg_waste", "Greenhouse gas emissions from waste", "tonnes of CO2 equivalent"),
    "buildings": ("ghg_buildings", "Greenhouse gas emissions from buildings", "tonnes of CO2 equivalent"),
    "industry": ("ghg_industry", "Greenhouse gas emissions from industry", "tonnes of CO2 equivalent"),
    "manufacturing_and_construction": ("ghg_manufacturing_and_construction", "Greenhouse gas emissions from manufacturing and construction", "tonnes of CO2 equivalent"),
    "transport": ("ghg_transport", "Greenhouse gas emissions from transport", "tonnes of CO2 equivalent"),
    "electricity_and_heat": ("ghg_electricity_and_heat", "Greenhouse gas emissions from electricity and heat", "tonnes of CO2 equivalent"),
    "fugitive_emissions": ("ghg_fugitive", "Greenhouse gas emissions from leaks (fugitive emissions)", "tonnes of CO2 equivalent"),
    "other_fuel_combustion": ("ghg_other_fuel_combustion", "Greenhouse gas emissions from other fuel burning", "tonnes of CO2 equivalent"),
    "aviation_and_shipping": ("ghg_aviation_and_shipping", "Greenhouse gas emissions from aviation and shipping", "tonnes of CO2 equivalent"),
    "self_reported_life_satisfaction": ("life_satisfaction", "Life satisfaction (happiness score)", "score, 0 (worst possible life) to 10 (best)"),
    "working_hours_per_worker": ("working_hours_per_worker", "Working hours per worker in a year", "hours a year"),
    "total": ("tree_cover_loss", "Tree cover loss", "hectares"),
    "red_list_index": ("red_list_index", "Red List Index (survival of species)", "index, 1 (no species threatened) to 0 (all extinct)"),
    "total_deaths_from_natural_disasters_among_both_sexes": ("deaths_from_natural_disasters", "Deaths from natural disasters", "deaths"),
    "yearly_per_capita_supply_of_all_meat": ("meat_supply_per_person", "Meat supply per person", "kilograms a year"),
    "share_richest_1_pct_before_tax": ("income_share_top_1_pct", "Share of income going to the richest 1% (before tax)", "% of all income"),
    "share_richest_decile_before_tax": ("income_share_top_10_pct", "Share of income going to the richest 10% (before tax)", "% of all income"),
    "best_estimate": ("deaths_in_armed_conflicts", "Deaths in armed conflicts (best estimate)", "deaths"),
    "total_solar_capacity": ("solar_capacity", "Solar power capacity installed", "gigawatts"), "total_wind_capacity": ("wind_capacity", "Wind power capacity installed", "gigawatts"),
    "annual_number_of_objects_launched_into_outer_space": ("objects_launched_into_space", "Objects launched into space in the year", "objects"),
    "ai_scholarly_publications_field_all": ("ai_research_papers", "Research papers on artificial intelligence", "publications"),
}


OWID_TIDY = [  # (what their title looks like, our column prefix, our title, unit)
    (r"Annual number of people affected by (.+)$", "people_affected_by_", "People affected by {}", "people"),
    (r"Annual rate of deaths from (.+)$", "death_rate_from_", "Death rate from {}", "deaths per 100,000 people"),
    (r"Annual number of people left homeless by (.+)$", "people_left_homeless_by_", "People left homeless by {}", "people"),
    (r"Annual economic damages as a share of GDP from (.+)$", "damage_share_of_gdp_from_", "Economic damage from {}, share of GDP", "% of GDP"),
]
OWID_RENAME = [  # (how their title starts, our column, our title, unit): for long titles that would otherwise give clumsy column names
    (r"Average price on emissions covered by a carbon tax", "carbon_tax_price", "Carbon tax: average price, weighted by the share of emissions it covers", "2021 US$ per tonne of CO₂ equivalent"),
    (r"Average price on emissions covered by an ETS", "emissions_trading_price", "Emissions trading (ETS): average price, weighted by the share of emissions it covers", "2021 US$ per tonne of CO₂ equivalent"),
    (r"Fossil-fuel subsidies \(consumption and production\) per capita", "fossil_fuel_subsidies_per_person", "Fossil fuel subsidies per person", "US$"),
    (r"Fossil-fuel subsidies \(consumption and production\) as a proportion of total GDP", "fossil_fuel_subsidies_share_of_gdp", "Fossil fuel subsidies as a share of GDP", "% of GDP"),
    (r"Fossil-fuel subsidies \(consumption and production\)", "fossil_fuel_subsidies", "Fossil fuel subsidies", "billion US$"),
    (r"International financial flows to developing countries in support of clean energy", "clean_energy_finance_received", "International finance received for clean energy", "million US$, constant prices"),
    (r"Consumption of controlled substance .*Ozone-depleting", "ozone_depleting_substances", "Ozone-depleting substances consumed (Montreal Protocol)", "ODP tonnes"),
    (r"Average proportion of Terrestrial Key Biodiversity Areas", "protected_key_biodiversity_areas", "Key biodiversity areas on land that are protected", "%"),
    (r"Score of adoption and implementation of national DRR strategies", "disaster_risk_strategy_score", "National disaster risk reduction strategy score (Sendai Framework)", "score, 0 to 1"),
]
MAIN_HAZARDS = r"all natural disasters|floods|storms|droughts|earthquakes|extreme temperatures|wildfires"
OWID_KEEP = {"conflict-and-security": lambda t: t not in ("High estimate", "Low estimate"),
             "natural-disasters": lambda t: t == "Deaths from natural disasters" or re.search(r"^(People affected by|Death rate from) (" + MAIN_HAZARDS + ")$", t) or "all natural disasters" in t}


def owid_charts(id, title, description, domain, source, slugs, licence="CC BY 4.0 (Our World in Data; original sources named per variable)"):
    cell, names, meta, cols = {}, {}, {}, []
    q = "?v=1&csvType=full&useColumnShortNames=true"
    for s in slugs:
        s, named = s if isinstance(s, tuple) else (s, {})       # (chart, {part of their column name: (our column, title, unit)}) keeps only those columns, under our names
        try:
            rows = [{k.lower() if k.lower() in ("entity", "code", "year") else k: v for k, v in r.items()} for r in csv.DictReader(io.StringIO(text(f"https://ourworldindata.org/grapher/{s}.csv{q}")))]
            info = J(f"https://ourworldindata.org/grapher/{s}.metadata.json{q}").get("columns", {})
            fields = [c for c in rows[0] if c not in ("entity", "code", "year", "owid_region")]
            for f in fields:
                m = info.get(f, {})
                ours = next((v for k, v in named.items() if k in f), None)
                if named and not ours:
                    continue
                vals = {}
                for r in rows:
                    if r[f] in ("", None) or not str(r["year"]).lstrip("-").isdigit():
                        continue
                    try:
                        v = float(r[f])
                    except ValueError:
                        continue
                    code = {"OWID_WRL": "WLD", "OWID_KOS": "XKX"}.get(r["code"], r["code"]) or "OWID_" + re.sub(r"[^A-Z0-9]+", "_", r["entity"].upper()).strip("_")
                    vals[(code, int(r["year"]))] = v
                    names[code] = r["entity"]
                if len(vals) < (30 if ours else 100):
                    continue
                t = m.get("titleShort") or m.get("titleLong") or f.replace("_", " ").capitalize()
                col, unit = slug(t), m.get("unit") or m.get("shortUnit") or ""
                if col in OWID_NAMES:
                    col, t, u = OWID_NAMES[col]
                    unit = u or unit
                for pattern, c2, t2, u2 in OWID_RENAME:
                    if re.match(pattern, t):
                        col, t, unit = c2, t2, u2
                        break
                for pattern, c2, t2, u2 in OWID_TIDY:
                    hit = re.match(pattern, t)
                    if hit:
                        what = hit.group(1).replace("all disasters", "all natural disasters")
                        col, t, unit = c2 + slug(what), t2.format(what), u2 or unit
                        break
                if ours:
                    col, t, unit = ours
                if id in OWID_KEEP and not OWID_KEEP[id](t):
                    continue
                n = 2
                while col in meta:
                    col, n = f"{slug(t, 44)}_{n}", n + 1
                cite = m.get("citationShort") or ""
                meta[col] = dict(title=t, unit=unit, description=((m.get("descriptionShort") or "") + (f" Source: {cite}." if cite else "") + f" Our World in Data chart: {s}.").strip())
                cols.append(col)
                for k, v in vals.items():
                    if 1750 <= k[1] <= THIS_YEAR:
                        cell.setdefault(k, {})[col] = v
        except Exception as e:
            print(f"  owid {s}: {str(e)[:80]}")
        time.sleep(0.5)
    assert cols, f"{id}: no chart loaded"
    return country_year(id, title, description, domain, source, "https://ourworldindata.org", licence, cell, names, meta, cols, min_rows=100)


def owid_probe(slugs):
    """Print which Our World in Data charts exist and what they hold. Used when choosing charts; not part of a normal run."""
    q = "?v=1&csvType=full&useColumnShortNames=true"
    for s in slugs:
        try:
            rows = list(csv.DictReader(io.StringIO(text(f"https://ourworldindata.org/grapher/{s}.csv{q}", tries=1))))
            info = J(f"https://ourworldindata.org/grapher/{s}.metadata.json{q}", tries=1).get("columns", {})
            print(f"OWID head {s}: {list(rows[0])[:8]}")
            E, Y = ("Entity", "Year") if "Entity" in rows[0] else ("entity", "year")
            fields = [c for c in rows[0] if c.lower() not in ("entity", "code", "year")]
            ents, yrs = {r[E] for r in rows}, [int(r[Y]) for r in rows if str(r[Y]).lstrip("-").isdigit()]
            print(f"OWID ok   {s}: {len(rows)} rows, {len(ents)} entities, {min(yrs)}-{max(yrs)}")
            for f in fields[:14]:
                m = info.get(f, {})
                print(f"       {f} | {m.get('titleShort') or m.get('titleLong')} | unit={m.get('unit')!r} | {str(m.get('citationShort'))[:70]}")
        except Exception as e:
            print(f"OWID FAIL {s}: {str(e)[:60]}")
        time.sleep(0.4)


# ---------- Penn World Table ----------
PWT = [("rgdpe", "real_gdp_expenditure_side", "Real GDP, expenditure side (Penn World Table)", "2017 US$, PPP", 1e6), ("rgdpo", "real_gdp_output_side", "Real GDP, output side (Penn World Table)", "2017 US$, PPP", 1e6),
       ("pop", "population", "Population (Penn World Table)", "people", 1e6), ("emp", "people_employed", "People in work", "people", 1e6), ("avh", "hours_worked_per_worker", "Hours worked per worker in a year", "hours", 1),
       ("hc", "human_capital_index", "Human capital index", "index (years of schooling and returns to education)", 1), ("ctfp", "productivity_level_vs_usa", "Productivity level compared with the United States", "USA = 1", 1),
       ("rtfpna", "productivity_index", "Total factor productivity", "index, 2017 = 1", 1), ("labsh", "labour_share_of_income", "Share of national income going to labour", "share, 0 to 1", 1),
       ("csh_c", "household_consumption_share", "Household consumption as a share of GDP", "share, 0 to 1", 1), ("csh_i", "investment_share", "Investment as a share of GDP", "share, 0 to 1", 1),
       ("csh_g", "government_consumption_share", "Government consumption as a share of GDP", "share, 0 to 1", 1), ("xr", "exchange_rate", "Exchange rate (Penn World Table)", "national currency per US$", 1),
       ("pl_gdpo", "price_level", "Price level of GDP", "USA in 2017 = 1", 1)]


def pwt():
    import openpyxl
    raw, err = None, ""
    for u in ("https://www.rug.nl/ggdc/docs/pwt1001.xlsx", "https://dataverse.nl/api/access/datafile/354095"):
        try:
            raw = fetch(u, tries=2, timeout=300)
            if raw[:2] == b"PK":
                break
            raw = None
        except Exception as e:
            err = str(e)[:80]
    assert raw, "Penn World Table file not reachable: " + err
    ws = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)["Data"]
    it = ws.iter_rows(values_only=True)
    h = [str(c) for c in next(it)]
    i = {c: k for k, c in enumerate(h)}
    cell, names = {}, {}
    for r in it:
        if not r or not r[i["countrycode"]] or r[i["year"]] is None:
            continue
        code, y = r[i["countrycode"]], int(r[i["year"]])
        names[code] = r[i["country"]]
        row = {col: float(r[i[f]]) * k for f, col, _, _, k in PWT if f in i and isinstance(r[i[f]], (int, float))}
        if row:
            cell[(code, y)] = row
    meta = {c: dict(title=t, unit=u, description=f"Penn World Table 10.01, variable {f}.") for f, c, t, u, _ in PWT}
    return country_year("penn-world-table", "Penn World Table: real GDP, productivity, hours worked, human capital",
                        "The economists' standard table for comparing living standards and productivity across countries and decades, 1950 to 2019.",
                        "Economy and development", "Groningen Growth and Development Centre, Penn World Table 10.01", "https://www.rug.nl/ggdc/productivity/pwt/", "CC BY 4.0",
                        cell, names, meta, [c for _, c, _, _, _ in PWT])


# ---------- US economy, from the agencies' own series as carried by FRED ----------
def fred(sid):
    out = {}
    for r in csv.reader(io.StringIO(text(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"))):
        if len(r) >= 2 and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r[0]) and r[1] not in ("", "."):
            try:
                out[r[0]] = float(r[1])
            except ValueError:
                pass
    if len(out) < 20:
        raise ValueError(f"{sid}: {len(out)} values")
    time.sleep(0.4)
    return out


def yoy(s, months=12):
    """Percent change from the same month a year earlier."""
    out = {}
    for d, v in s.items():
        y, m = int(d[:4]), int(d[5:7])
        p = s.get(f"{y - 1}{d[4:]}") if months == 12 else None
        if p:
            out[d] = (v / p - 1) * 100
    return out


FRED_MONTHLY = [  # FRED id, column, title, unit, multiply by, agency
    ("UNRATE", "unemployment_rate", "US unemployment rate", "% of labor force", 1, "BLS"), ("CIVPART", "labor_force_participation", "US labor force participation rate", "% of people 16 and over", 1, "BLS"),
    ("PAYEMS", "nonfarm_payrolls", "US jobs (nonfarm payrolls)", "jobs", 1000, "BLS"), ("JTSJOL", "job_openings", "US job openings", "openings", 1000, "BLS"),
    ("AHETPI", "average_hourly_earnings", "US average hourly earnings, production workers", "US$ per hour", 1, "BLS"), ("CPIAUCSL", "consumer_price_index", "US consumer price index", "index, 1982-84 = 100", 1, "BLS"),
    ("CPILFESL", "core_consumer_price_index", "US consumer price index without food and energy", "index, 1982-84 = 100", 1, "BLS"), ("PPIACO", "producer_price_index", "US producer price index, all commodities", "index, 1982 = 100", 1, "BLS"),
    ("PCEPI", "pce_price_index", "US personal consumption price index", "index, 2017 = 100", 1, "BEA"), ("PSAVERT", "personal_saving_rate", "US personal saving rate", "% of disposable income", 1, "BEA"),
    ("DSPIC96", "real_disposable_income", "US real disposable personal income", "2017 US$ a year", 1e9, "BEA"), ("TOTALSA", "vehicle_sales", "US vehicle sales", "vehicles a year, annual rate", 1e6, "BEA"),
    ("FEDFUNDS", "federal_funds_rate", "US federal funds rate", "% a year", 1, "Federal Reserve"), ("GS10", "treasury_10_year_yield", "US 10-year Treasury yield, monthly", "% a year", 1, "Federal Reserve"),
    ("GS2", "treasury_2_year_yield", "US 2-year Treasury yield, monthly", "% a year", 1, "Federal Reserve"), ("INDPRO", "industrial_production", "US industrial production", "index, 2017 = 100", 1, "Federal Reserve"),
    ("M2SL", "money_supply_m2", "US money supply (M2)", "current US$", 1e9, "Federal Reserve"), ("RSAFS", "retail_sales", "US retail and food services sales", "current US$ a month", 1e6, "Census Bureau"),
    ("HOUST", "housing_starts", "US housing starts", "homes a year, annual rate", 1000, "Census Bureau"), ("PERMIT", "building_permits", "US building permits for new homes", "homes a year, annual rate", 1000, "Census Bureau"),
    ("BOPGSTB", "trade_balance", "US trade balance in goods and services", "current US$ a month", 1e6, "Census Bureau and BEA"), ("HPIPONM226S", "house_price_index", "US house price index, purchases only (FHFA)", "index, January 1991 = 100", 1, "FHFA"),
]
FRED_QUARTERLY = [
    ("GDPC1", "real_gdp", "US real GDP", "2017 US$ a year, annual rate", 1e9, "BEA"), ("GDP", "gdp", "US GDP, current dollars", "current US$ a year, annual rate", 1e9, "BEA"),
    ("A191RL1Q225SBEA", "real_gdp_growth", "US real GDP growth, quarterly at an annual rate", "% a year", 1, "BEA"), ("A939RX0Q048SBEA", "real_gdp_per_person", "US real GDP per person", "2017 US$ a year", 1, "BEA"),
    ("GFDEGDQ188S", "federal_debt_share_of_gdp", "US federal debt as a share of GDP", "% of GDP", 1, "Office of Management and Budget"), ("USSTHPI", "house_price_index_all_transactions", "US house price index, all transactions (FHFA)", "index, 1980 Q1 = 100", 1, "FHFA"),
    ("CP", "corporate_profits_after_tax", "US corporate profits after tax", "current US$ a year, annual rate", 1e9, "BEA"), ("MSPUS", "median_home_sale_price", "US median sale price of houses sold", "current US$", 1, "Census Bureau and HUD"),
]
FRED_DAILY = [
    ("DFF", "federal_funds_rate_daily", "US federal funds rate, daily", "% a year", 1, "Federal Reserve"), ("DGS2", "treasury_2_year", "US 2-year Treasury yield", "% a year", 1, "Federal Reserve"),
    ("DGS10", "treasury_10_year", "US 10-year Treasury yield", "% a year", 1, "Federal Reserve"), ("DGS30", "treasury_30_year", "US 30-year Treasury yield", "% a year", 1, "Federal Reserve"),
    ("T10Y2Y", "yield_curve_10_year_minus_2_year", "US yield curve: 10-year minus 2-year Treasury yield", "percentage points", 1, "Federal Reserve"), ("T10YIE", "expected_inflation_10_year", "US expected inflation over 10 years (breakeven rate)", "% a year", 1, "Federal Reserve"),
    ("DEXUSEU", "dollars_per_euro", "US dollars per euro", "US$ per euro", 1, "Federal Reserve"), ("DEXINUS", "rupees_per_dollar", "Indian rupees per US dollar", "rupees per US$", 1, "Federal Reserve"),
    ("DEXCHUS", "yuan_per_dollar", "Chinese yuan per US dollar", "yuan per US$", 1, "Federal Reserve"), ("DEXJPUS", "yen_per_dollar", "Japanese yen per US dollar", "yen per US$", 1, "Federal Reserve"),
]


def fred_set(id, title, description, spec_list, step, derived=()):
    cell, meta, cols, missed = {}, {}, [], []
    for sid, col, t, u, k, agency in spec_list:
        try:
            s = fred(sid)
            for d, v in s.items():
                cell.setdefault(d, {})[col] = v * k
            meta[col] = dict(title=t, unit=u, description=f"Published by {agency}; FRED series {sid}.")
            cols.append(col)
            for src, dcol, dt in derived:
                if src == sid:
                    for d, v in yoy(s).items():
                        cell.setdefault(d, {})[dcol] = v
                    meta[dcol] = dict(title=dt, unit="% a year", description=f"Change in FRED series {sid} from the same month a year earlier, worked out here.")
                    cols.append(dcol)
        except Exception as e:
            missed.append(f"{sid}: {str(e)[:60]}")
    if missed:
        print(f"  {id}: not loaded:", "; ".join(missed[:6]))
    assert len(cols) >= len(spec_list) // 2, f"{id}: only {len(cols)} series loaded"
    return series(id, title, description, "US", "Economy and development",
                  "US Bureau of Labor Statistics, Bureau of Economic Analysis, Census Bureau, Federal Reserve and FHFA, via FRED", "https://fred.stlouisfed.org",
                  PD + ", retrieved from FRED, Federal Reserve Bank of St. Louis", cell, meta, cols, step)


def us_monthly():
    return fred_set("us-economy-monthly", "US economy, monthly: jobs, prices, rates, spending, housing",
                    "The headline monthly numbers for the United States: unemployment, payrolls, inflation, interest rates, retail sales, housing and trade.",
                    FRED_MONTHLY, "month", derived=[("CPIAUCSL", "inflation", "US inflation (consumer prices, change over a year)"), ("CPILFESL", "core_inflation", "US core inflation (without food and energy)"),
                                                    ("PCEPI", "pce_inflation", "US inflation, personal consumption prices"), ("AHETPI", "wage_growth", "US wage growth (average hourly earnings, change over a year)")])


def us_quarterly():
    return fred_set("us-economy-quarterly", "US economy, quarterly: GDP, debt, profits, home prices",
                    "Quarterly figures for the United States: real GDP and its growth, GDP per person, federal debt against GDP, corporate profits and house prices.", FRED_QUARTERLY, "quarter")


def us_daily():
    return fred_set("us-rates-and-currencies-daily", "US interest rates and exchange rates, daily",
                    "Daily Treasury yields, the federal funds rate, the yield curve, expected inflation, and the dollar against the euro, rupee, yuan and yen.", FRED_DAILY, "day")


# ---------- US Treasury: the national debt, every day ----------
def us_debt():
    cell, page, pages = {}, 1, 1
    while page <= pages:
        j = J("https://api.fiscaldata.treasury.gov/services/api/fiscal_service/v2/accounting/od/debt_to_penny"
              f"?fields=record_date,tot_pub_debt_out_amt,debt_held_public_amt,intragov_hold_amt&sort=record_date&page[size]=10000&page[number]={page}")
        pages = int(j["meta"]["total-pages"])
        for r in j["data"]:
            row = {c: float(r[f]) for f, c in (("tot_pub_debt_out_amt", "total_public_debt"), ("debt_held_public_amt", "debt_held_by_the_public"), ("intragov_hold_amt", "intragovernmental_holdings")) if r.get(f) not in (None, "", "null")}
            if row:
                cell[r["record_date"]] = row
        page += 1
    meta = dict(total_public_debt=dict(title="US national debt", unit="current US$", description="Total public debt outstanding: everything the federal government owes."),
                debt_held_by_the_public=dict(title="US debt held by the public", unit="current US$", description="Federal debt held by investors outside the government."),
                intragovernmental_holdings=dict(title="US debt held by government accounts", unit="current US$", description="Federal debt held by government trust funds such as Social Security."))
    return series("us-national-debt", "US national debt, daily", "What the US federal government owes, to the penny, for every business day since 1993.",
                  "US", "Government and finance", "US Treasury, Fiscal Data: Debt to the Penny", "https://fiscaldata.treasury.gov/datasets/debt-to-the-penny/", PD, cell, meta, list(meta), "day")


# ---------- NOAA: United States climate, monthly since 1895 ----------
def us_climate():
    cell, got = {}, []
    for par, col in (("tavg", "average_temperature_f"), ("pcp", "precipitation_inches"), ("tmax", "average_high_f"), ("tmin", "average_low_f")):
        raw, base = None, f"https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/national/time-series/110/{par}/"
        for u in (base + f"1/0/1895-{THIS_YEAR}/data.csv", base + f"1/0/1895-{THIS_YEAR}.csv", base + f"all/1/1895-{THIS_YEAR}.csv"):
            try:
                raw = text(u, tries=1)
                if re.search(r"^\d{6},", raw, re.M):
                    break
                raw = None
            except Exception:
                pass
        if not raw:
            print(f"  us-climate: {par} not loaded")
            continue
        for line in raw.splitlines():
            p = line.split(",")
            if re.fullmatch(r"\d{6}", p[0]) and len(p) > 1 and bd.is_num(p[1]) and float(p[1]) > -99:
                cell.setdefault(f"{p[0][:4]}-{p[0][4:]}-01", {})[col] = float(p[1])
        got.append(col)
        time.sleep(0.5)
    meta = dict(average_temperature_f=dict(title="US average temperature, monthly", unit="°F", description="Average temperature across the contiguous United States for the month."),
                precipitation_inches=dict(title="US precipitation, monthly", unit="inches", description="Total precipitation averaged across the contiguous United States for the month."),
                average_high_f=dict(title="US average daily high temperature, monthly", unit="°F"), average_low_f=dict(title="US average daily low temperature, monthly", unit="°F"))
    return series("us-climate-monthly", "United States temperature and rainfall, monthly since 1895", "Monthly average temperature and precipitation for the contiguous United States, from NOAA's climate record.",
                  "US", "Climate and environment", "NOAA National Centers for Environmental Information, Climate at a Glance", "https://www.ncei.noaa.gov/access/monitoring/climate-at-a-glance/", PD, cell, meta, got, "month")


# ---------- research and the internet ----------
WIKIS = [("all-projects", "all_wikipedias_and_sister_projects", "Wikimedia page views, all projects"), ("en.wikipedia", "english_wikipedia", "English Wikipedia page views"),
         ("es.wikipedia", "spanish_wikipedia", "Spanish Wikipedia page views"), ("de.wikipedia", "german_wikipedia", "German Wikipedia page views"),
         ("ja.wikipedia", "japanese_wikipedia", "Japanese Wikipedia page views"), ("fr.wikipedia", "french_wikipedia", "French Wikipedia page views"),
         ("ru.wikipedia", "russian_wikipedia", "Russian Wikipedia page views"), ("zh.wikipedia", "chinese_wikipedia", "Chinese Wikipedia page views"),
         ("hi.wikipedia", "hindi_wikipedia", "Hindi Wikipedia page views"), ("pt.wikipedia", "portuguese_wikipedia", "Portuguese Wikipedia page views")]


def wikipedia():
    cell, cols, meta, end = {}, [], {}, date.today().strftime("%Y%m") + "0100"
    for proj, col, title in WIKIS:
        try:
            for it in J(f"https://wikimedia.org/api/rest_v1/metrics/pageviews/aggregate/{proj}/all-access/user/monthly/2015070100/{end}")["items"]:
                t = it["timestamp"]
                cell.setdefault(f"{t[:4]}-{t[4:6]}-01", {})[col] = it["views"]
            cols.append(col)
            meta[col] = dict(title=title + ", monthly", unit="page views", description=f"Views by people (not bots) of {proj} in the month, all devices.")
        except Exception as e:
            print(f"  wikipedia {proj}: {str(e)[:70]}")
        time.sleep(2)
    cell.pop(date.today().strftime("%Y-%m-01"), None)
    return series("wikipedia-pageviews", "Wikipedia page views, monthly, by language", "How many pages people read on Wikipedia each month since July 2015, in total and for nine languages.",
                  "World", "Science and technology", "Wikimedia Foundation, Pageviews API", "https://wikitech.wikimedia.org/wiki/Analytics/AQS/Pageviews", "CC0", cell, meta, cols, "month")


def research():
    """Papers by year for the world (OpenAlex, Crossref) and by country and year (OpenAlex)."""
    out, cell, meta, cols = [], {}, {}, []
    oa = "https://api.openalex.org/works"
    try:
        tot = {g["key"]: g["count"] for g in J(oa + "?group_by=publication_year")["group_by"]}
        opn = {g["key"]: g["count"] for g in J(oa + "?filter=is_oa:true&group_by=publication_year")["group_by"]}
        for y, n in tot.items():
            if str(y).isdigit() and 1950 <= int(y) < THIS_YEAR:
                cell.setdefault(f"{y}-01-01", {}).update(works=n, **({"open_access_share": opn[y] / n * 100} if n and y in opn else {}))
        cols += ["works", "open_access_share"]
        meta.update(works=dict(title="Research works published in the year (OpenAlex)", unit="works", description="Papers, books, datasets and other scholarly works indexed by OpenAlex, by year of publication."),
                    open_access_share=dict(title="Share of research works that are free to read (OpenAlex)", unit="% of works"))
    except Exception as e:
        print("  openalex world:", str(e)[:80])
    try:
        vals = J("https://api.crossref.org/works?rows=0&facet=published:*")["message"]["facets"]["published"]["values"]
        for y, n in vals.items():
            if str(y).isdigit() and 1950 <= int(y) < THIS_YEAR:
                cell.setdefault(f"{y}-01-01", {})["crossref_records"] = n
        cols.append("crossref_records")
        meta["crossref_records"] = dict(title="Scholarly records registered with Crossref, by year published", unit="records", description="Journal articles, books, preprints and other items with a Crossref DOI, by publication year.")
    except Exception as e:
        print("  crossref:", str(e)[:80])
    try:                                                    # arXiv asks for one request every three seconds; years already on disk are not asked again
        _, old = prior("research-papers-by-year")
        for y in range(1991, THIS_YEAR):
            d = f"{y}-01-01"
            if d in old and old[d].get("arxiv_papers") and y < THIS_YEAR - 2:
                n = float(old[d]["arxiv_papers"])
            else:
                m = re.search(r"<opensearch:totalResults[^>]*>(\d+)<", text(f"https://export.arxiv.org/api/query?search_query=submittedDate:[{y}01010000+TO+{y}12312359]&max_results=1"))
                n = int(m.group(1))
                time.sleep(3)
            if n:
                cell.setdefault(d, {})["arxiv_papers"] = n
        cols.append("arxiv_papers")
        meta["arxiv_papers"] = dict(title="Papers submitted to arXiv in the year", unit="papers", description="Preprints first submitted to arXiv in the year, counted through arXiv's public search.")
    except Exception as e:
        print("  arxiv:", str(e)[:80])
    if cols:
        out.append(series("research-papers-by-year", "Research papers published each year, worldwide", "How much research the world publishes: works indexed by OpenAlex, the share that is free to read, records registered with Crossref, and preprints posted to arXiv.",
                          "World", "Science and technology", "OpenAlex, Crossref and arXiv", "https://openalex.org", "CC0", cell, meta, cols, "year"))
    # by country: only the last three years are asked again; earlier years are read back from the file
    try:
        h, old = prior("research-papers-by-country")
        a2, nm, cc, names = iso()["a2"], iso()["name"], {}, {}
        if h:
            with open(SETS / "research-papers-by-country.csv", newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    if r.get("works"):
                        cc[(r["code"], int(r["year"]))] = dict(works=float(r["works"]))
                        names[r["code"]] = r["country"]
        have = {y for _, y in cc}
        for y in range(2000, THIS_YEAR):
            if y in have and y < THIS_YEAR - 3:
                continue
            for g in J(f"{oa}?filter=publication_year:{y}&group_by=authorships.countries&per_page=200")["group_by"]:
                code = a2.get(str(g["key"]).rsplit("/", 1)[-1].upper())
                if code and g["count"]:
                    cc[(code, y)] = dict(works=g["count"])
                    names[code] = nm.get(code, g.get("key_display_name") or code)
            time.sleep(0.4)
        out.append(country_year("research-papers-by-country", "Research papers by country and year", "How many research works have at least one author working in each country, by year of publication.",
                                "Science and technology", "OpenAlex", "https://openalex.org", "CC0", cc, names,
                                dict(works=dict(title="Research works with an author in the country", unit="works", description="OpenAlex works with at least one author affiliated with an institution in the country. A work with authors in several countries counts once for each.")), ["works"]))
    except Exception as e:
        print("  openalex by country:", str(e)[:80])
    assert out, "no research data loaded"
    return out


def gbif():
    """Records of living things in the Global Biodiversity Information Facility: by year observed, and by country."""
    base, out = "https://api.gbif.org/v1/occurrence/search?limit=0", []
    kingdoms = [("", "all_records", "Records of living things (GBIF)"), ("&kingdomKey=1", "animal_records", "Animal records (GBIF)"), ("&kingdomKey=6", "plant_records", "Plant records (GBIF)"), ("&kingdomKey=5", "fungus_records", "Fungus records (GBIF)")]
    cell, cc, names, cols = {}, {}, {}, []
    a2, nm = iso()["a2"], iso()["name"]
    for q, col, title in kingdoms:
        try:
            for c in J(base + q + "&facet=year&facetLimit=500")["facets"][0]["counts"]:
                if c["name"].isdigit() and 1900 <= int(c["name"]) < THIS_YEAR:
                    cell.setdefault(f"{c['name']}-01-01", {})[col] = c["count"]
            for c in J(base + q + "&facet=country&facetLimit=300")["facets"][0]["counts"]:
                code = a2.get(c["name"])
                if code:
                    cc.setdefault((code, THIS_YEAR), {})[col] = c["count"]
                    names[code] = nm.get(code, code)
            cols.append(col)
        except Exception as e:
            print(f"  gbif {col}: {str(e)[:70]}")
        time.sleep(0.5)
    meta = {col: dict(title=title, unit="records", description="Occurrence records shared through GBIF: sightings, specimens and samples of living things.") for _, col, title in kingdoms}
    ymeta = {c: dict(title=m["title"].replace(" (GBIF)", ", by year observed (GBIF)"), unit=m["unit"], description=m["description"] + " Counted by the year the organism was observed or collected.") for c, m in meta.items()}
    out.append(series("biodiversity-records-by-year", "Biodiversity records by year observed (GBIF)", "How many sightings and specimens of animals, plants and fungi were recorded in each year, as shared through GBIF.",
                      "World", "Climate and environment", "Global Biodiversity Information Facility (GBIF)", "https://www.gbif.org", "CC BY 4.0 (GBIF; individual datasets CC0, CC BY or CC BY-NC)", cell, ymeta, cols, "year"))
    h, _ = prior("biodiversity-records-by-country")                 # keep earlier years' snapshots
    if h:
        with open(SETS / "biodiversity-records-by-country.csv", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if int(r["year"]) != THIS_YEAR:
                    cc[(r["code"], int(r["year"]))] = {c: float(r[c]) for c in cols if r.get(c)}
                    names.setdefault(r["code"], r["country"])
    cmeta = {c: dict(title=m["title"].replace(" (GBIF)", " located in the country (GBIF)"), unit=m["unit"], description=m["description"] + " All records located in the country, counted in the year shown.") for c, m in meta.items()}
    out.append(country_year("biodiversity-records-by-country", "Biodiversity records by country (GBIF)", "How many records of animals, plants and fungi GBIF holds for each country. More records means more observing, not necessarily more species.",
                            "Climate and environment", "Global Biodiversity Information Facility (GBIF)", "https://www.gbif.org", "CC BY 4.0 (GBIF; individual datasets CC0, CC BY or CC BY-NC)", cc, names, cmeta, cols, min_rows=100))
    return out


def github_activity():
    a2, nm, cell, names = iso()["a2"], iso()["name"], {}, {}
    files = [("developers", "developers", "Developers on GitHub", "accounts", "last"), ("repositories", "repositories", "Repositories on GitHub", "repositories", "last"),
             ("organizations", "organizations", "Organizations on GitHub", "organizations", "last"), ("git_pushes", "code_pushes", "Code pushes to GitHub in the year", "pushes", "sum")]
    for f, col, _, _, how in files:
        by = {}
        for r in csv.DictReader(io.StringIO(text(f"{RAW}github/innovationgraph/main/data/{f}.csv"))):
            code = "EUU" if r["iso2_code"] == "EU" else a2.get(r["iso2_code"])
            if code and r[f].isdigit():
                by.setdefault((code, int(r["year"])), {})[int(r["quarter"])] = int(r[f])
                names[code] = "European Union" if code == "EUU" else nm.get(code, code)
        for k, q in by.items():
            if how == "last":
                cell.setdefault(k, {})[col] = q[max(q)]
            elif len(q) == 4:                               # a flow: only whole years
                cell.setdefault(k, {})[col] = sum(q.values())
    meta = {col: dict(title=t, unit=u, description=("Counted at the end of the year (or the latest quarter of the current year)." if how == "last" else "Total over the four quarters of the year; the current year is left out until it is complete.") + " Economies with fewer than 100 are not published.") for _, col, t, u, how in files}
    return country_year("github-activity-by-country", "Software development on GitHub, by country", "How many developers, repositories and organizations each country has on GitHub, and how much code they push.",
                        "Science and technology", "GitHub Innovation Graph", "https://innovationgraph.github.com", "CC0", cell, names, meta, [c for _, c, _, _, _ in files], min_rows=300)


# ---------- US government: rules, drugs, trials, disasters, banks ----------
def yearly(id, first, count, cols, recent=2):
    """{date: {col: n}} for every year from `first`, asking only for the last `recent` years when earlier ones are on disk."""
    h, old = prior(id)
    cell = {}
    for y in range(first, THIS_YEAR + 1):
        d = f"{y}-01-01"
        if d in old and y < THIS_YEAR - recent + 1 and all(old[d].get(c, "") != "" for c in cols):
            cell[d] = {c: float(old[d][c]) for c in cols}
            continue
        row = {}
        for c in cols:
            try:
                row[c] = count(y, c)
            except Exception as e:
                print(f"  {id} {y} {c}: {str(e)[:60]}")
            time.sleep(0.25)
        if row:
            cell[d] = row
    return cell


def federal_register():
    kinds = dict(final_rules="conditions[type][]=RULE", proposed_rules="conditions[type][]=PRORULE",
                 presidential_documents="conditions[type][]=PRESDOCU", executive_orders="conditions[presidential_document_type][]=executive_order")

    def count(y, c):
        n = J(f"https://www.federalregister.gov/api/v1/documents.json?per_page=1&conditions[publication_date][year]={y}&{kinds[c]}")["count"]
        assert n < 10000, "the count is capped at 10,000"
        return n
    cell = yearly("us-federal-register", 1995, count, list(kinds))
    meta = dict(final_rules=dict(title="US federal final rules published in the year", unit="documents"), proposed_rules=dict(title="US federal proposed rules published in the year", unit="documents"),
                presidential_documents=dict(title="US presidential documents published in the year", unit="documents"), executive_orders=dict(title="US executive orders published in the year", unit="orders"))
    out = series("us-federal-register", "US federal rules and executive orders, by year", "How much the US government regulates: final rules, proposed rules, presidential documents and executive orders published in the Federal Register each year since 1995.",
                 "US", "Government and finance", "US National Archives, Federal Register", "https://www.federalregister.gov", PD, cell, meta, list(kinds), "year")
    out["partial"] = True                                   # the newest year is a count so far
    return out


def fda():
    feeds = [("drug/event.json?count=receivedate", "drug_side_effect_reports", "US reports of drug side effects received in the month"), ("device/event.json?count=date_received", "device_problem_reports", "US reports of medical device problems received in the month"),
             ("drug/enforcement.json?count=report_date", "drug_recalls", "US drug recalls reported in the month"), ("food/enforcement.json?count=report_date", "food_recalls", "US food recalls reported in the month"),
             ("device/enforcement.json?count=report_date", "device_recalls", "US medical device recalls reported in the month")]
    cell, cols, this = {}, [], date.today().strftime("%Y-%m")
    for path, col, _ in feeds:
        try:
            for r in J("https://api.fda.gov/" + path)["results"]:
                t = str(r["time"])
                if len(t) == 8 and "2004" <= t[:4] <= str(THIS_YEAR) and f"{t[:4]}-{t[4:6]}" < this:   # the public record starts in 2004
                    k = f"{t[:4]}-{t[4:6]}-01"
                    cell.setdefault(k, {})[col] = cell.get(k, {}).get(col, 0) + r["count"]
            cols.append(col)
        except Exception as e:
            print(f"  fda {col}: {str(e)[:70]}")
        time.sleep(1)
    meta = {col: dict(title=t, unit="reports" if "report" in col else "recalls", description="From openFDA. Reports are unverified and do not show that a product caused harm.") for _, col, t in feeds}
    return series("us-fda-reports", "US drug and device safety reports and recalls, monthly", "Monthly counts of side-effect reports for drugs, problem reports for medical devices, and recalls of drugs, food and devices.",
                  "US", "Health", "US Food and Drug Administration, openFDA", "https://open.fda.gov", "CC0 (openFDA)", cell, meta, cols, "month")


def clinical_trials():
    kinds = dict(studies_started="", interventional_studies_started=" AND AREA[StudyType]INTERVENTIONAL", phase_3_trials_started=" AND AREA[Phase]PHASE3")

    def count(y, c):
        q = urllib.parse.quote(f"AREA[StartDate]RANGE[{y}-01-01,{y}-12-31]{kinds[c]}")
        return J(f"https://clinicaltrials.gov/api/v2/studies?countTotal=true&pageSize=1&fields=NCTId&filter.advanced={q}")["totalCount"]
    cell = yearly("clinical-trials-started", 2000, count, list(kinds), recent=4)
    meta = dict(studies_started=dict(title="Clinical studies started in the year", unit="studies", description="Studies registered on ClinicalTrials.gov by the year they started, worldwide. The current year includes studies registered to start before it ends."),
                interventional_studies_started=dict(title="Clinical trials (interventional studies) started in the year", unit="trials"), phase_3_trials_started=dict(title="Phase 3 clinical trials started in the year", unit="trials"))
    out = series("clinical-trials-started", "Clinical trials started each year", "How many medical studies begin each year, from the world's largest trial registry.",
                 "World", "Health", "US National Library of Medicine, ClinicalTrials.gov", "https://clinicaltrials.gov", PD, cell, meta, list(kinds), "year")
    out["partial"] = True
    return out


def fema():
    seen, skip, url = {}, 0, "https://www.fema.gov/api/open/v2/DisasterDeclarationsSummaries?$select=disasterNumber,state,declarationType,incidentType,declarationDate,declarationTitle&$orderby=disasterNumber&$top=10000"
    while True:
        rows = J(f"{url}&$skip={skip}".replace(" ", "%20"))["DisasterDeclarationsSummaries"]
        for r in rows:
            seen.setdefault(r["disasterNumber"], r)             # one line per county in the source; one per disaster here
        if len(rows) < 10000:
            break
        skip += 10000
        time.sleep(0.5)
    kind = {"Hurricane": "hurricanes", "Tropical Storm": "hurricanes", "Typhoon": "hurricanes", "Flood": "floods", "Fire": "fires", "Severe Storm": "severe_storms", "Severe Storm(s)": "severe_storms",
            "Tornado": "tornadoes", "Snowstorm": "winter_storms", "Severe Ice Storm": "winter_storms", "Winter Storm": "winter_storms", "Freezing": "winter_storms", "Earthquake": "earthquakes", "Drought": "droughts", "Biological": "biological"}
    cols, cell, rows = ["all_declarations", "major_disasters", "emergencies", "fire_management", "hurricanes", "floods", "fires", "severe_storms", "tornadoes", "winter_storms", "earthquakes", "droughts", "biological", "other"], {}, []
    for n, r in sorted(seen.items()):
        y = r["declarationDate"][:4]
        c = cell.setdefault(f"{y}-01-01", {k: 0 for k in cols})
        c["all_declarations"] += 1
        t = {"DR": "major_disasters", "EM": "emergencies", "FM": "fire_management"}.get(r["declarationType"])
        if t:
            c[t] += 1
        c[kind.get(r["incidentType"], "other")] += 1
        rows.append([n, r["declarationDate"][:10], r["state"], r["declarationType"], r["incidentType"], (r.get("declarationTitle") or "").strip()])
    label = dict(all_declarations="US federal disaster declarations in the year", major_disasters="US major disaster declarations in the year", emergencies="US emergency declarations in the year", fire_management="US fire management declarations in the year",
                 hurricanes="US disaster declarations for hurricanes and tropical storms", floods="US disaster declarations for floods", fires="US disaster declarations for fires", severe_storms="US disaster declarations for severe storms",
                 tornadoes="US disaster declarations for tornadoes", winter_storms="US disaster declarations for snow and ice storms", earthquakes="US disaster declarations for earthquakes", droughts="US disaster declarations for droughts",
                 biological="US disaster declarations for biological events (such as COVID-19)", other="US disaster declarations for other causes")
    meta = {c: dict(title=t, unit="declarations", description="Each disaster is counted once for each state or territory it was declared in. The current year is a count so far.") for c, t in label.items()}
    yearly_counts = series("us-disaster-declarations", "US disaster declarations by year and cause", "How many disasters the US government has declared each year since 1953, and what caused them.",
                           "US", "Natural hazards", "Federal Emergency Management Agency, OpenFEMA", "https://www.fema.gov/about/openfema", PD, cell, meta, cols, "year")
    yearly_counts["partial"] = True
    return [yearly_counts,
            table("us-disaster-declarations-list", "Every US disaster declaration since 1953", "One line for each federally declared disaster, with its date, state, type and name.",
                  "US", "Natural hazards", "Federal Emergency Management Agency, OpenFEMA", "https://www.fema.gov/about/openfema", PD, ["disaster_number"], "declared", "date", None,
                  ["disaster_number", "declared", "state", "declaration_type", "incident_type", "name"], rows,
                  dict(state=dict(title="State or territory"), declaration_type=dict(title="Declaration type", description="DR major disaster, EM emergency, FM fire management."), incident_type=dict(title="Cause"), name=dict(title="Name of the disaster")))]


def fdic():
    j = J("https://banks.data.fdic.gov/api/failures?fields=NAME,CERT,CITYST,FAILDATE,RESTYPE1,QBFDEP,QBFASSET,COST&sort_by=FAILDATE&sort_order=ASC&limit=10000&format=json")
    rows, cell = [], {}
    for k, it in enumerate(j["data"]):
        r = it.get("data", it)
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", str(r.get("FAILDATE", "")))
        if not m:
            continue
        d = f"{m.group(3)}-{int(m.group(1)):02d}-{int(m.group(2)):02d}"
        assets, dep, cost = (num(r.get(f) * 1000) if isinstance(r.get(f), (int, float)) else "" for f in ("QBFASSET", "QBFDEP", "COST"))
        rows.append([k + 1, d, r.get("NAME", ""), r.get("CITYST", ""), assets, dep, cost, r.get("RESTYPE1", "")])
        c = cell.setdefault(d[:4] + "-01-01", dict(bank_failures=0, assets_of_failed_banks=0))
        c["bank_failures"] += 1
        c["assets_of_failed_banks"] += assets or 0
    for y in range(int(min(cell)[:4]), THIS_YEAR + 1):
        cell.setdefault(f"{y}-01-01", dict(bank_failures=0, assets_of_failed_banks=0))
    by_year = series("us-bank-failures", "US bank failures by year", "How many banks failed in the United States each year since 1934, and how large they were.",
                     "US", "Government and finance", "Federal Deposit Insurance Corporation, BankFind", "https://banks.data.fdic.gov", PD, cell,
                     dict(bank_failures=dict(title="US bank failures in the year", unit="banks"), assets_of_failed_banks=dict(title="Assets of US banks that failed in the year", unit="current US$")), ["bank_failures", "assets_of_failed_banks"], "year")
    by_year["partial"] = True
    return [by_year,
            table("us-bank-failures-list", "Every US bank failure since 1934", "One line for each failed bank: date, name, place, assets, deposits and the estimated cost to the insurance fund.",
                  "US", "Government and finance", "Federal Deposit Insurance Corporation, BankFind", "https://banks.data.fdic.gov", PD, ["id"], "failed", "date", None,
                  ["id", "failed", "bank", "city_and_state", "assets", "deposits", "estimated_cost", "resolution"], rows,
                  dict(bank=dict(title="Bank"), city_and_state=dict(title="City and state"), assets=dict(title="Assets at failure", unit="current US$"), deposits=dict(title="Deposits at failure", unit="current US$"),
                       estimated_cost=dict(title="Estimated cost to the insurance fund", unit="current US$"), resolution=dict(title="How it was resolved")))]


# ---------- US health and cities ----------
def flu():
    cell, states = {}, {}
    for r in csv.DictReader(io.StringIO(text(f"{RAW}cdcepi/FluSight-forecast-hub/main/target-data/target-hospital-admissions.csv"))):
        if r["value"] in ("", "NA"):
            continue
        col = "united_states" if r["location"] == "US" else slug(r["location_name"])
        states[col] = "the United States" if r["location"] == "US" else r["location_name"]
        cell.setdefault(r["date"], {})[col] = float(r["value"])
    cols = ["united_states"] + sorted(c for c in states if c != "united_states")
    meta = {c: dict(title=f"Flu hospital admissions in the week, {n}", unit="people admitted", description="People newly admitted to hospital with confirmed influenza in the week ending on the date, as reported by hospitals to CDC.") for c, n in states.items()}
    return series("us-flu-hospital-admissions", "US flu hospital admissions, weekly, by state", "How many people were admitted to hospital with confirmed flu each week, for the country and every state. This is the series the CDC FluSight forecasts are scored against.",
                  "US", "Health", "Centers for Disease Control and Prevention (NHSN), via the FluSight Forecast Hub", "https://github.com/cdcepi/FluSight-forecast-hub", PD, cell, meta, cols, "week")


def socrata(url):
    return J(url.replace(" ", "%20"), timeout=240)


def chicago():
    rows = socrata("https://data.cityofchicago.org/resource/ijzp-q8t2.json?$select=date_trunc_ym(date) as month,primary_type,count(*) as n&$group=month,primary_type&$limit=50000")
    pick = {"THEFT": "thefts", "BATTERY": "batteries", "CRIMINAL DAMAGE": "criminal_damage", "ASSAULT": "assaults", "MOTOR VEHICLE THEFT": "vehicle_thefts", "BURGLARY": "burglaries", "ROBBERY": "robberies", "NARCOTICS": "narcotics_offences", "HOMICIDE": "homicides", "WEAPONS VIOLATION": "weapons_violations"}
    cell, this = {}, date.today().strftime("%Y-%m")
    for r in rows:
        m = str(r.get("month", ""))[:7]
        if not re.fullmatch(r"\d{4}-\d{2}", m) or m >= this:
            continue
        c = cell.setdefault(m + "-01", {"all_reported_crimes": 0})
        c["all_reported_crimes"] += int(r["n"])
        if r.get("primary_type") in pick:
            c[pick[r["primary_type"]]] = c.get(pick[r["primary_type"]], 0) + int(r["n"])
    cols = ["all_reported_crimes"] + list(pick.values())
    meta = {c: dict(title=f"Chicago: {c.replace('_', ' ')} in the month", unit="incidents", description="Incidents reported to the Chicago Police Department, counted by the month they happened.") for c in cols}
    return series("chicago-crime-monthly", "Chicago: reported crime by month and type", "Crimes reported in Chicago each month since 2001, in total and for the ten most common types.",
                  "US", "Government and finance", "City of Chicago Data Portal, Chicago Police Department", "https://data.cityofchicago.org/Public-Safety/Crimes-2001-to-Present/ijzp-q8t2", "Chicago Data Portal terms of use (free to use with attribution)", cell, meta, cols, "month")


def nyc():
    rows = socrata("https://data.cityofnewyork.us/resource/h9gi-nx95.json?$select=date_trunc_ym(crash_date) as month,count(*) as crashes,sum(number_of_persons_injured) as injured,sum(number_of_persons_killed) as killed,"
                   "sum(number_of_pedestrians_killed) as pedestrians_killed,sum(number_of_cyclist_killed) as cyclists_killed&$group=month&$order=month&$limit=5000")
    cell, this = {}, date.today().strftime("%Y-%m")
    for r in rows:
        m = str(r.get("month", ""))[:7]
        if re.fullmatch(r"\d{4}-\d{2}", m) and m < this:
            cell[m + "-01"] = {c: float(r[k]) for k, c in (("crashes", "crashes"), ("injured", "people_injured"), ("killed", "people_killed"), ("pedestrians_killed", "pedestrians_killed"), ("cyclists_killed", "cyclists_killed")) if r.get(k) not in (None, "")}
    meta = dict(crashes=dict(title="New York City: motor vehicle crashes in the month", unit="crashes"), people_injured=dict(title="New York City: people injured in crashes in the month", unit="people"),
                people_killed=dict(title="New York City: people killed in crashes in the month", unit="people"), pedestrians_killed=dict(title="New York City: pedestrians killed in crashes in the month", unit="people"),
                cyclists_killed=dict(title="New York City: cyclists killed in crashes in the month", unit="people"))
    return series("nyc-traffic-crashes-monthly", "New York City: traffic crashes, injuries and deaths by month", "Motor vehicle collisions reported by the NYPD each month since mid-2012, with the people injured and killed.",
                  "US", "Government and finance", "NYC Open Data, New York Police Department", "https://data.cityofnewyork.us/Public-Safety/Motor-Vehicle-Collisions-Crashes/h9gi-nx95", "NYC Open Data terms of use (free to use)", cell, meta, list(meta), "month")


def us_spending():
    j = J("https://api.usaspending.gov/api/v2/references/toptier_agencies/")
    rows, fy = [], None
    for a in j["results"]:
        fy = fy or a.get("active_fy")
        if a.get("budget_authority_amount") is None:
            continue
        rows.append([a.get("abbreviation") or slug(a["agency_name"]).upper()[:12], a["agency_name"], int(a.get("active_fy") or fy or THIS_YEAR), num(a.get("budget_authority_amount")), num(a.get("obligated_amount")),
                     num(a.get("outlay_amount")), num((a.get("percentage_of_total_budget_authority") or 0) * 100)])
    seen, uniq = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            uniq.append(r)
    return table("us-federal-spending-by-agency", "US federal spending by agency, this fiscal year", "What each federal agency may spend, has committed and has paid out in the current fiscal year.",
                 "US", "Government and finance", "US Treasury, USAspending.gov", "https://www.usaspending.gov/agency", PD, ["agency", "fiscal_year"], "fiscal_year", "year",
                 dict(col="agency", label_col="agency_name", label="Agency"), ["agency", "agency_name", "fiscal_year", "budget_authority", "obligations", "outlays", "share_of_federal_budget"], uniq,
                 dict(budget_authority=dict(title="Budget authority", unit="current US$", description="What Congress has allowed the agency to spend."), obligations=dict(title="Obligations", unit="current US$", description="What the agency has committed to pay."),
                      outlays=dict(title="Outlays", unit="current US$", description="What has actually been paid out."), share_of_federal_budget=dict(title="Share of total federal budget authority", unit="% of the total")))


OWID_SETS = [
    ("democracy-and-rights", "Democracy, human rights, press freedom and corruption", "How free and how clean countries are: democracy and rights scores from V-Dem, press freedom from Reporters Without Borders, and perceived corruption from Transparency International.",
     "Government and finance", "V-Dem, Reporters Without Borders and Transparency International, via Our World in Data",
     ["electoral-democracy-index", "liberal-democracy-index", "human-rights-index-vdem", "rule-of-law-index", "women-political-empowerment-index", "press-freedom-index-rsf", "ti-corruption-perception-index"]),
    ("conflict-and-security", "Military spending, nuclear weapons, homicide, terrorism and refugees", "War and safety by country and year: what armies cost, who holds nuclear warheads, how many people are killed, and how many flee.",
     "Government and finance", "SIPRI, Federation of American Scientists, UNODC, Global Terrorism Database, UCDP and UNHCR, via Our World in Data",
     ["military-expenditure-total", "nuclear-warhead-stockpiles", "homicide-rate-unodc", "fatalities-from-terrorism", "terrorist-attacks", "refugee-population-by-country-or-territory-of-origin", "refugee-population-by-country-or-territory-of-asylum", "deaths-in-armed-conflicts"]),
    ("climate-and-environment-policy", "Climate and environment policy: carbon prices, fossil fuel subsidies, net-zero targets, treaties",
     "What governments have done about climate and the environment, by country and year: the price they put on carbon, what they spend subsidising fossil fuels, whether they have set a net-zero target, clean energy finance given to poorer countries, ozone-depleting substances phased out under the Montreal Protocol, biodiversity sites under protection and disaster risk laws.",
     "Climate and environment", "World Carbon Pricing Database, IMF, Net Zero Tracker, UN Environment Programme, OECD and IRENA, BirdLife International and UNDRR, via Our World in Data",
     ["emissions-weighted-carbon-price", "weighted-carbon-price-ets", "carbon-tax-instruments", "fossil-fuel-subsidies", "fossil-fuel-subsidies-per-capita", "fossil-fuel-subsidies-gdp", "net-zero-target-set", "net-zero-targets",
      "international-finance-clean-energy", "consumption-of-ozone-depleting-substances", "protected-terrestrial-biodiversity-sites", "legislative-provisions-for-managing-disaster-risk"]),
    ("renewable-capacity", "Solar and wind power capacity installed", "How much solar and wind generating capacity each country has built.",
     "Energy", "International Renewable Energy Agency (IRENA), via Our World in Data", ["installed-solar-pv-capacity", "cumulative-installed-wind-energy-capacity-gigawatts"]),
    ("emissions-by-sector", "Greenhouse gas emissions by sector", "Where each country's emissions come from: electricity and heat, transport, industry, buildings, farming, land use and waste.",
     "Climate and environment", "Climate Watch (World Resources Institute), via Our World in Data", ["ghg-emissions-by-sector"]),
    ("wellbeing-and-schooling", "Happiness, working hours and years of schooling", "How people say their lives are going, how long they work, and how long they stay in school.",
     "People and society", "World Happiness Report, Penn World Table, Barro and Lee, and the World Bank, via Our World in Data",
     ["happiness-cantril-ladder", "annual-working-hours-per-worker", "mean-years-of-schooling-long-run", "learning-adjusted-years-of-school-lays"]),
    ("forests-wildlife-and-plastic", "Forest loss, threatened wildlife and plastic in the ocean", "Pressure on nature by country: forest cleared each year, tree cover lost, how close species are to extinction, and plastic reaching the sea.",
     "Climate and environment", "FAO, Global Forest Watch, IUCN Red List and Meijer et al., via Our World in Data", ["annual-deforestation", "tree-cover-loss", "red-list-index", "plastic-waste-emitted-to-the-ocean"]),
    ("natural-disasters", "Natural disasters: deaths, people affected and damage", "How many people natural disasters kill and affect in each country each year, and what they cost.",
     "Natural hazards", "EM-DAT, CRED, UCLouvain, via Our World in Data", ["deaths-from-natural-disasters", "total-affected-by-natural-disasters", "natural-disaster-death-rates", "number-homeless-from-natural-disasters", "economic-damages-from-natural-disasters-as-a-share-of-gdp"]),
    ("food-supply", "Food supply: calories and meat per person", "How much food is available per person in each country: daily calories and meat.",
     "Economy and development", "Food and Agriculture Organization (FAOSTAT), via Our World in Data", ["daily-per-capita-caloric-supply", "meat-supply-per-person"]),
    ("top-incomes", "Income going to the top 1% and top 10%", "How much of each country's income goes to its highest earners, before tax.",
     "People and society", "World Inequality Database, via Our World in Data", ["income-share-top-1-before-tax-wid", "income-share-top-10-before-tax-wid"]),
    ("space-and-ai", "Objects launched into space, and AI research", "Satellites and other objects launched each year by country, and research papers on artificial intelligence.",
     "Science and technology", "UN Office for Outer Space Affairs and CSET, via Our World in Data", ["yearly-number-of-objects-launched-into-outer-space", "annual-scholarly-publications-on-artificial-intelligence"]),
    ("child-vaccination", "Childhood vaccination: measles, polio, diphtheria, hepatitis B and more", "The share of children vaccinated against each disease, by country and year since 1980.",
     "Health", "World Health Organization and UNICEF, via Our World in Data",
     [("global-vaccination-coverage", {k: (c, f"Children vaccinated against {n}", "% of one-year-olds") for k, c, n in [
         ("mcv1", "vaccinated_measles_first_dose", "measles (first dose)"), ("dtpcv3", "vaccinated_dtp3", "diphtheria, tetanus and whooping cough (third dose)"), ("pol3", "vaccinated_polio", "polio (third dose)"),
         ("hepb3", "vaccinated_hepatitis_b", "hepatitis B (third dose)"), ("hib3", "vaccinated_hib", "Haemophilus influenzae type b"), ("pcvc", "vaccinated_pneumococcal", "pneumococcal disease"),
         ("rotac", "vaccinated_rotavirus", "rotavirus"), ("rcv1", "vaccinated_rubella", "rubella")]}),
      ("share-of-children-vaccinated-with-mcv2", {"mcv2": ("vaccinated_measles_second_dose", "Children vaccinated against measles (second dose)", "% of children")})]),
    ("infectious-diseases", "Infectious diseases: measles, polio, tuberculosis, malaria and HIV treatment", "How much infectious disease each country has, by year: cases of measles and polio, new cases of tuberculosis and malaria, and people with HIV on treatment.",
     "Health", "World Health Organization and UNAIDS, via Our World in Data",
     [("reported-cases-of-measles", {"measles": ("measles_cases", "Measles cases reported", "cases")}), ("number-of-estimated-paralytic-polio-cases-by-world-region", {"estimated": ("polio_cases", "Polio cases (estimated)", "cases")}),
      ("incidence-of-tuberculosis-sdgs", {"e_inc": ("tuberculosis_new_cases_rate", "Tuberculosis: new cases a year", "per 100,000 people")}), ("incidence-of-malaria", {"incd": ("malaria_new_cases_rate", "Malaria: new cases a year", "per 1,000 people at risk")}),
      ("antiretroviral-therapy-coverage-among-people-living-with-hiv", {"artc": ("hiv_treatment_coverage", "People with HIV who are on treatment", "% of people living with HIV")})]),
    ("long-run-health", "Health over the centuries: child deaths, deaths in childbirth, life expectancy and births per woman", "The long history of staying alive: some countries go back to the 1700s and 1800s.",
     "Health", "Gapminder, UN, Human Mortality Database and other historical sources, via Our World in Data",
     [("child-mortality", {"child_mortality": ("child_mortality_long_run", "Child mortality since the 1700s: children who die before age five", "deaths per 100 live births")}),
      ("maternal-mortality", {"mmr": ("maternal_mortality_long_run", "Maternal mortality since the 1700s", "deaths per 100,000 live births")}),
      ("life-expectancy", {"life_expectancy": ("life_expectancy_long_run", "Life expectancy at birth since the 1700s", "years")}),
      ("children-born-per-woman", {"fertility": ("births_per_woman_long_run", "Births per woman since the 1890s", "live births per woman")}),
      ("youth-mortality-rate", {"fifteen": ("deaths_before_age_15", "Children who die before age fifteen", "deaths per 100 live births")})]),
    ("marriage-and-families", "Marriage, divorce, births outside marriage and the age of mothers", "How family life has changed, by country and year. Marriage and divorce figures cover mostly richer countries.",
     "People and society", "OECD, UN and Human Fertility Database, via Our World in Data",
     [("marriage-rate-per-1000-inhabitants", {"marriage": ("marriage_rate", "Marriages in the year", "per 1,000 people")}), ("divorces-per-1000-people", {"divorce": ("divorce_rate", "Divorces in the year", "per 1,000 people")}),
      ("share-of-births-outside-marriage", {"births": ("births_outside_marriage", "Births outside marriage", "% of births")}), ("age-at-marriage-women", {"age": ("age_at_first_marriage_women", "Average age of women at first marriage", "years")}),
      ("period-average-age-of-mothers", {"age": ("average_age_of_mothers", "Average age of mothers when their children are born", "years")})]),
    ("migrants", "Migrants: people living outside the country where they were born", "How many immigrants live in each country and what share of the population they are, every five years or so since 1990.",
     "People and society", "United Nations Department of Economic and Social Affairs, via Our World in Data",
     [("migrant-stock-total", {"immigrants": ("immigrants", "Immigrants living in the country", "people")}), ("migrant-stock-share", {"immigrant": ("immigrants_share_of_population", "Immigrants as a share of the population", "% of population")})]),
    ("tourism", "Tourism: visitors from abroad and how long people stay", "Tourists arriving from abroad each year, and nights spent in hotels per stay.",
     "Economy and development", "UN Tourism, via Our World in Data",
     [("international-tourist-arrivals", {"arrivals": ("tourist_arrivals", "Tourists arriving from abroad", "arrivals")}), ("average-length-of-stay", {"length": ("length_of_hotel_stay", "Average length of stay in hotels", "days")})]),
    ("electric-cars", "Electric cars: sold, on the road and share of new cars", "How fast each country is moving to electric cars, battery and plug-in hybrid.",
     "Energy", "International Energy Agency, Global EV Outlook, via Our World in Data",
     [("electric-car-sales", {"ev_sales": ("electric_cars_sold", "Electric cars sold in the year", "cars")}), ("electric-car-sales-share", {"share": ("electric_share_of_new_cars", "Share of new cars that are electric", "% of new cars")}),
      ("electric-car-stocks", {"stock": ("electric_cars_on_the_road", "Electric cars on the road", "cars")})]),
    ("cost-of-renewables", "What renewable electricity costs: solar, wind, hydro, geothermal and biomass", "The full lifetime cost of electricity from new renewable power plants, by country and year, after inflation.",
     "Energy", "International Renewable Energy Agency (IRENA), via Our World in Data",
     [("levelized-cost-of-energy", {k: (f"cost_of_{k}", f"Cost of electricity from {n}", "constant 2025 US$ per kilowatt-hour") for k, n in [("solar_photovoltaic", "solar panels"), ("onshore_wind", "onshore wind"), ("offshore_wind", "offshore wind"),
        ("hydropower", "hydropower"), ("geothermal", "geothermal"), ("bioenergy", "biomass"), ("concentrated_solar", "concentrated solar power")]})]),
    ("crops", "Crops: wheat, rice, maize, soybeans, coffee, cocoa and more", "How much of each crop every country grows, and how much a hectare yields, since 1961.",
     "Economy and development", "Food and Agriculture Organization (FAOSTAT), via Our World in Data",
     [(f"{g}-production", {"production": (f"{c}_production", f"{n} production", "tonnes")}) for g, c, n in [("wheat", "wheat", "Wheat"), ("rice", "rice", "Rice"), ("maize", "maize", "Maize (corn)"), ("soybean", "soybean", "Soybean"),
        ("potato", "potato", "Potato"), ("cassava", "cassava", "Cassava"), ("sugar-cane", "sugar_cane", "Sugar cane"), ("banana", "banana", "Banana"), ("tomato", "tomato", "Tomato"), ("coffee-bean", "coffee", "Coffee"),
        ("cocoa-bean", "cocoa", "Cocoa"), ("palm-oil", "palm_oil", "Palm oil")]] +
     [(f"{g}-yields", {"yield": (f"{g}_yield", f"{n} yield", "tonnes per hectare")}) for g, n in [("wheat", "Wheat"), ("rice", "Rice"), ("maize", "Maize (corn)")]]),
    ("livestock-and-pesticides", "Farm animals, meat, milk, eggs and pesticides", "Animals kept and slaughtered, what they produce, and pesticides used on farms, by country and year.",
     "Economy and development", "Food and Agriculture Organization (FAOSTAT), via Our World in Data",
     [("cattle-livestock-count-heads", {"cattle": ("cattle", "Cattle kept", "animals")}), ("pig-livestock-count-heads", {"swine": ("pigs", "Pigs kept", "animals")}),
      ("land-animals-slaughtered-for-meat", {f"animal_{k}": (f"{k}_slaughtered", f"{k.capitalize()} slaughtered for meat", "animals") for k in ("chickens", "pigs", "cattle", "sheep", "goats")}),
      ("meat-production-tonnes", {"meat": ("meat_production", "Meat production", "tonnes")}), ("milk-production-tonnes", {"milk": ("milk_production", "Milk production", "tonnes")}), ("egg-production-thousand-tonnes", {"eggs": ("egg_production", "Egg production", "tonnes")}),
      ("pesticide-use-tonnes", {"pesticides": ("pesticide_use", "Pesticides used", "tonnes")}), ("pesticide-use-per-hectare-of-cropland", {"pesticides": ("pesticide_use_per_hectare", "Pesticides used per hectare of cropland", "kilograms per hectare")}),
      ("antibiotic-use-in-livestock", {"antimicrobial": ("antibiotics_in_livestock", "Antibiotics used on farm animals", "mg per kilogram of animal")})]),
    ("weather-by-country", "Temperature and rain by country, every year since 1940", "The average temperature of each country, how far it is from the 1991 to 2020 average, and how much rain and snow falls.",
     "Climate and environment", "Copernicus Climate Change Service (ERA5), via Our World in Data",
     [("average-annual-surface-temperature", {"temperature": ("average_temperature", "Average temperature in the year", "°C")}), ("annual-temperature-anomalies", {"anomaly": ("temperature_anomaly", "Temperature compared with the 1991 to 2020 average", "°C")}),
      ("average-precipitation-per-year", {"precipitation": ("precipitation", "Rain and snow in the year", "millimetres")})]),
    ("wildfires", "Wildfires: area burnt and number of fires by country", "How much land burns each year, seen by satellite since 2012. The current year counts only what has burnt so far.",
     "Natural hazards", "Global Wildfire Information System, via Our World in Data",
     [("annual-area-burnt-by-wildfires", {"area": ("area_burnt", "Area burnt by wildfires", "hectares")}), ("share-of-the-total-land-area-burnt-by-wildfires-each-year", {"share": ("share_of_land_burnt", "Share of land burnt by wildfires", "% of land")}),
      ("annual-number-of-fires", {"events": ("number_of_wildfires", "Number of wildfires", "wildfires")})]),
    ("school-test-scores", "School test scores: PISA maths and reading at age 15", "How 15-year-olds do in the OECD's international tests, every three years or so.",
     "People and society", "OECD Programme for International Student Assessment (PISA), via Our World in Data",
     [("pisa-test-score-mean-performance-on-the-mathematics-scale", {"math": ("pisa_maths_score", "PISA maths score", "score")}), ("pisa-test-score-mean-performance-on-the-reading-scale", {"reading": ("pisa_reading_score", "PISA reading score", "score")})]),
    ("tax-and-public-spending", "Tax and social spending over the long run", "How much tax governments raise, and what they spend on pensions, health and welfare, as a share of the economy. Social spending goes back to 1880 for some countries.",
     "Government and finance", "UNU-WIDER Government Revenue Dataset and OECD, via Our World in Data",
     [("tax-revenues-as-a-share-of-gdp-unu-wider", {"tax": ("tax_share_of_gdp", "Tax collected, including social contributions", "% of GDP")}), ("social-spending-oecd-longrun", {"share_gdp": ("social_spending_share_of_gdp", "Public social spending", "% of GDP")})]),
    ("trust", "Trust: in other people and in government", "The share of people who say most people can be trusted, and who trust their national government.",
     "People and society", "Integrated Values Surveys and OECD, via Our World in Data",
     [("self-reported-trust-attitudes", {"trust": ("trust_in_others", "People who say most people can be trusted", "% of people")}), ("oecd-average-trust-in-governments", {"trust": ("trust_in_government", "People who trust their national government", "% of people")})]),
    ("hunger", "Hunger: people who do not get enough to eat", "How many people are undernourished, and what share of the population, by country and year since 2000.",
     "Health", "Food and Agriculture Organization (FAOSTAT), via Our World in Data",
     [("prevalence-of-undernourishment", {"undernourishment": ("undernourished_share", "People who are undernourished", "% of population")}), ("number-undernourished", {"undernourished": ("undernourished_people", "Number of undernourished people", "people")})]),
    ("battery-minerals", "Battery minerals: lithium, cobalt and graphite mined", "Where the minerals in batteries come from, since 1995.",
     "Energy", "Energy Institute, Statistical Review of World Energy, via Our World in Data",
     [(f"{m}-production", {f"{m}_production": (f"{m}_production", f"{m.capitalize()} mined", "tonnes")}) for m in ("lithium", "cobalt", "graphite")]),
]

# ---------- US National Institutes of Health: research projects funded each year ----------
def nih():
    def count(y, c):
        body = json.dumps({"criteria": {"fiscal_years": [y]}, "offset": 0, "limit": 1}).encode()
        return J("https://api.reporter.nih.gov/v2/projects/search", data=body, headers={"Content-Type": "application/json", "Accept": "application/json"}, tries=2)["meta"]["total"]
    cell = yearly("us-nih-research-projects", 1990, count, ["projects_funded"], recent=3)
    meta = dict(projects_funded=dict(title="Research projects funded by the US National Institutes of Health", unit="projects",
                                     description="Project records in NIH RePORTER for each US government fiscal year (October to September), including continuing awards. The current year is not complete."))
    out = series("us-nih-research-projects", "US medical research projects funded each year", "How many research projects the US National Institutes of Health pays for in each fiscal year.",
                 "US", "Health", "US National Institutes of Health, RePORTER", "https://reporter.nih.gov", PD, cell, meta, ["projects_funded"], "year")
    out["partial"] = True
    return out


# ---------- keys: a few sources ask for a free key, which the site's owner adds as a GitHub secret ----------
class NeedsKey(Exception):
    """Raised by a builder whose key has not been added yet: the builder is skipped, not counted as a failure."""


def key(name):
    v = os.environ.get(name, "").strip()
    if not v:
        raise NeedsKey(name)
    return v


# ---------- Eurostat: the European Union's statistics office ----------
EUROSTAT = [  # (table, filters that leave one figure for a country and a year, column, title, unit)
    ("une_rt_a", "age=Y15-74&unit=PC_ACT&sex=T", "unemployment_rate", "Unemployment rate (Eurostat)", "% of the labour force"),
    ("lfsi_emp_a", "indic_em=EMP_LFS&sex=T&age=Y20-64&unit=PC_POP", "employment_rate", "Employment rate, ages 20 to 64 (Eurostat)", "% of people aged 20 to 64"),
    ("prc_hicp_aind", "unit=RCH_A_AVG&coicop=CP00", "inflation", "Inflation, harmonised consumer prices (Eurostat)", "% a year"),
    ("nama_10_pc", "unit=CP_EUR_HAB&na_item=B1GQ", "gdp_per_person", "GDP per person (Eurostat)", "euros, current prices"),
    ("nama_10_gdp", "unit=CLV_PCH_PRE&na_item=B1GQ", "real_gdp_growth", "Real GDP growth (Eurostat)", "% a year"),
    ("gov_10dd_edpt1", "unit=PC_GDP&sector=S13&na_item=GD", "government_debt", "Government debt (Eurostat)", "% of GDP"),
    ("nrg_ind_ren", "nrg_bal=REN&unit=PC", "renewable_energy_share", "Renewable energy in final energy use (Eurostat)", "% of energy use"),
    ("demo_mlexpec", "sex=T&age=Y_LT1", "life_expectancy", "Life expectancy at birth (Eurostat)", "years"),
    ("demo_pjan", "sex=T&age=TOTAL", "population", "Population on 1 January (Eurostat)", "people"),
    ("ilc_peps01n", "unit=PC&sex=T&age=TOTAL", "at_risk_of_poverty", "People at risk of poverty or social exclusion (Eurostat)", "% of people"),
    ("ilc_di12", "age=TOTAL", "gini_coefficient", "Gini coefficient of disposable income (Eurostat)", "0 (equal) to 100"),
    ("isoc_ci_ifp_iu", "indic_is=I_IU3&unit=PC_IND&ind_type=IND_TOTAL", "internet_users", "People who used the internet in the past three months (Eurostat)", "% of people aged 16 to 74"),
]


def eurostat_table(table, filt):
    j = J(f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{table}?format=JSON&lang=EN&freq=A{'&' + filt if filt else ''}", tries=2, timeout=240)
    ids, size = j["id"], j["size"]
    index = {}
    for d in ids:
        ix = j["dimension"][d]["category"]["index"]
        index[d] = {c: i for i, c in enumerate(ix)} if isinstance(ix, list) else ix
    gi, ti = ids.index("geo"), ids.index("time")
    assert all(size[k] == 1 for k in range(len(ids)) if k not in (gi, ti)), f"breakdowns left: {dict(zip(ids, size))}"
    mult = [1] * len(ids)
    for k in range(len(ids) - 2, -1, -1):
        mult[k] = mult[k + 1] * size[k + 1]
    geo, when, out = {v: g for g, v in index["geo"].items()}, {v: t for t, v in index["time"].items()}, {}
    values = j["value"].items() if isinstance(j["value"], dict) else enumerate(j["value"])
    for k, v in values:
        k = int(k)
        g, t = geo[(k // mult[gi]) % size[gi]], str(when[(k // mult[ti]) % size[ti]])
        if v is not None and t[:4].isdigit():
            out[(g, int(t[:4]))] = v
    return out


def eurostat():
    a2, name = iso()["a2"], iso()["name"]
    cell, names, meta, cols = {}, {}, {}, []
    for table, filt, col, title, unit in EUROSTAT:
        try:
            got = eurostat_table(table, filt)
            n = 0
            for (g, y), v in got.items():
                code = "EUU" if g == "EU27_2020" else a2.get({"EL": "GR", "UK": "GB"}.get(g, g))
                if code and y <= THIS_YEAR:
                    cell.setdefault((code, y), {})[col] = v
                    names[code] = "European Union" if code == "EUU" else name.get(code, code)
                    n += 1
            if n < 100:
                raise ValueError(f"{n} values")
            meta[col] = dict(title=title, unit=unit, description=f"Eurostat table {table}.")
            cols.append(col)
        except Exception as e:
            print(f"  eurostat {table}: {str(e)[:110]}")
        time.sleep(0.5)
    assert len(cols) >= 4, f"eurostat: only {len(cols)} tables loaded"
    return country_year("europe-eurostat", "Europe: jobs, prices, income, energy and population", "Official statistics for the countries of Europe, harmonised so that they compare like with like, with the European Union as a whole.",
                        "Economy and development", "Eurostat", "https://ec.europa.eu/eurostat/data/database", "Eurostat: free reuse with the source named", cell, names, meta, cols)


# ---------- OECD and BIS series, through FRED ----------
def world_monthly():
    places = [("USA", "the United States"), ("CHN", "China"), ("JPN", "Japan"), ("DEU", "Germany"), ("GBR", "the United Kingdom"), ("FRA", "France"), ("IND", "India"), ("BRA", "Brazil")]
    bis = [("US", "the United States"), ("CN", "China"), ("JP", "Japan"), ("XM", "the euro area"), ("GB", "the United Kingdom"), ("IN", "India"), ("BR", "Brazil"), ("MX", "Mexico")]
    cell, meta, cols = {}, {}, []
    def add(sid, col, title, unit, who):
        try:
            for d, v in fred(sid).items():
                cell.setdefault(d, {})[col] = v
            meta[col] = dict(title=title, unit=unit, description=f"Published by {who}; FRED series {sid}.")
            cols.append(col)
        except Exception as e:
            print(f"  world_monthly {sid}: {str(e)[:60]}")
    for c3, label in places:
        add(f"{c3}LOLITONOSTSAM", f"leading_indicator_{c3.lower()}", f"OECD leading indicator for {label}", "index, long-run trend = 100", "the OECD")
    for c2, label in bis:
        add(f"RB{c2}BIS", f"real_exchange_rate_{slug(label.replace('the ', ''))}", f"Real exchange rate of {label}, against a broad basket of currencies", "index, 2020 = 100", "the Bank for International Settlements")
    assert len(cols) >= 6, f"world_monthly: only {len(cols)} series loaded"
    return series("world-leading-indicators-and-exchange-rates", "Leading indicators and real exchange rates, monthly", "The OECD's early signals of turning points in eight large economies, and how strong each currency is after allowing for prices.",
                  "World", "Economy and development", "OECD and Bank for International Settlements, via FRED", "https://fred.stlouisfed.org", "Free reuse with the source named (OECD and BIS terms), retrieved from FRED", cell, meta, cols, "month")


# ---------- US Geological Survey: river flow ----------
RIVERS = [("07010000", "mississippi_at_st_louis", "Mississippi River at St. Louis"), ("06934500", "missouri_at_hermann", "Missouri River at Hermann"), ("03294500", "ohio_at_louisville", "Ohio River at Louisville"),
          ("14105700", "columbia_at_the_dalles", "Columbia River at The Dalles"), ("09380000", "colorado_at_lees_ferry", "Colorado River at Lees Ferry"), ("01646500", "potomac_near_washington", "Potomac River near Washington, DC"),
          ("01358000", "hudson_at_green_island", "Hudson River at Green Island"), ("11447650", "sacramento_at_freeport", "Sacramento River at Freeport")]


def usgs_water():
    cell, meta, cols = {}, {}, []
    this = date.today().strftime("%Y-%m")
    _, old = prior("us-river-flow-monthly")
    for site, col, label in RIVERS:
        try:
            kept = {d: float(r[col]) for d, r in old.items() if r.get(col, "") != ""}
            start = f"{THIS_YEAR - 1}-01-01" if len(kept) >= 60 else "1950-01-01"        # earlier months do not change
            j = J(f"https://waterservices.usgs.gov/nwis/dv/?format=json&sites={site}&parameterCd=00060&statCd=00003&startDT={start}", tries=2, timeout=300)
            months = {}
            for x in j["value"]["timeSeries"][0]["values"][0]["value"]:
                v = float(x["value"])
                if v >= 0:
                    months.setdefault(x["dateTime"][:7], []).append(v)
            good = {m + "-01": round(sum(v) / len(v)) for m, v in months.items() if len(v) >= 25 and m < this}
            good = {**{d: v for d, v in kept.items() if d < start}, **good}
            if len(good) < 60:
                raise ValueError(f"{len(good)} months")
            for d, v in good.items():
                cell.setdefault(d, {})[col] = v
            meta[col] = dict(title=f"Flow of the {label}, monthly average", unit="cubic feet per second", description=f"US Geological Survey stream gauge {site}: the average of the daily mean flow in each month with at least 25 days recorded.")
            cols.append(col)
        except Exception as e:
            print(f"  usgs_water {site}: {str(e)[:90]}")
        time.sleep(0.5)
    assert len(cols) >= 3, f"usgs_water: only {len(cols)} rivers loaded"
    return series("us-river-flow-monthly", "Flow of major US rivers, monthly", "How much water eight major US rivers carry, month by month, from stream gauges that have run for decades.",
                  "US", "Climate and environment", "US Geological Survey, National Water Information System", "https://waterdata.usgs.gov", PD, cell, meta, cols, "month")


# ---------- US Centers for Disease Control and Prevention: deaths from drug overdoses ----------
OVERDOSE = {"Number of Drug Overdose Deaths": ("all_drug_overdose_deaths", "US deaths from drug overdoses"), "Opioids (T40.0-T40.4,T40.6)": ("opioid_deaths", "US overdose deaths involving opioids"),
            "Synthetic opioids, excl. methadone (T40.4)": ("synthetic_opioid_deaths", "US overdose deaths involving synthetic opioids such as fentanyl"), "Heroin (T40.1)": ("heroin_deaths", "US overdose deaths involving heroin"),
            "Cocaine (T40.5)": ("cocaine_deaths", "US overdose deaths involving cocaine"), "Psychostimulants with abuse potential (T43.6)": ("stimulant_deaths", "US overdose deaths involving methamphetamine and similar stimulants")}
MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}


def cdc_overdose():
    q = urllib.parse.quote("state='US' AND period='12 month-ending'")
    rows = J(f"https://data.cdc.gov/resource/xkb8-kh2a.json?$select=year,month,indicator,data_value,predicted_value&$where={q}&$limit=50000", tries=2)
    assert isinstance(rows, list) and rows, "no rows: " + json.dumps(rows)[:200]
    cell, meta = {}, {}
    for r in rows:
        hit = OVERDOSE.get(r.get("indicator"))
        raw = r.get("predicted_value") if r.get("indicator") == "Number of Drug Overdose Deaths" and r.get("predicted_value") else r.get("data_value")
        if hit and raw and r.get("month") in MONTHS:
            try:
                cell.setdefault(f"{int(r['year'])}-{MONTHS[r['month']]:02d}-01", {})[hit[0]] = float(str(raw).replace(",", ""))
            except ValueError:
                pass
    for col, title in OVERDOSE.values():
        meta[col] = dict(title=title + ", past 12 months", unit="deaths in the 12 months ending that month", description="Provisional counts from death certificates, CDC National Center for Health Statistics. A death can involve more than one drug, so the drug columns overlap. "
                         + ("This column uses CDC's figure adjusted for reports still to arrive." if col == "all_drug_overdose_deaths" else "Recent months are incomplete."))
    return series("us-drug-overdose-deaths", "US deaths from drug overdoses, 12-month running count", "How many people in the United States died of a drug overdose in the 12 months ending each month, in total and for the main drugs involved.",
                  "US", "Health", "US Centers for Disease Control and Prevention, National Center for Health Statistics", "https://www.cdc.gov/nchs/nvss/vsrr/drug-overdose-data.htm", PD, cell, meta, [c for c, _ in OVERDOSE.values()], "month")


# ---------- Maryland Open Data: crime in the state, year by year ----------
def maryland():
    rows = J("https://opendata.maryland.gov/resource/hyg2-hy98.json?$limit=500", tries=2)
    assert isinstance(rows, list) and len(rows) >= 20 and "year" in rows[0], "unexpected reply: " + json.dumps(rows)[:300]
    print("  maryland fields:", sorted(rows[0])[:40])
    want = [("population", "Maryland population", "people"), ("murder", "Maryland: murders", "offences"), ("rape", "Maryland: rapes", "offences"), ("robbery", "Maryland: robberies", "offences"),
            ("agg_assault", "Maryland: aggravated assaults", "offences"), ("b_e", "Maryland: breaking and entering", "offences"), ("larceny_theft", "Maryland: larceny and theft", "offences"),
            ("m_v_theft", "Maryland: motor vehicle thefts", "offences"), ("grand_total", "Maryland: all serious crimes reported", "offences"), ("violent_crime_total", "Maryland: violent crimes", "offences"),
            ("property_crime_totals", "Maryland: property crimes", "offences"), ("violent_crime_rate_per_100_000_people", "Maryland: violent crime rate", "per 100,000 people"),
            ("property_crime_rate_per_100_000_people", "Maryland: property crime rate", "per 100,000 people"), ("murder_per_100_000_people", "Maryland: murder rate", "per 100,000 people")]
    names = {"b_e": "breaking_and_entering", "agg_assault": "aggravated_assaults", "m_v_theft": "motor_vehicle_thefts", "grand_total": "all_serious_crimes", "violent_crime_total": "violent_crimes", "property_crime_totals": "property_crimes",
             "violent_crime_rate_per_100_000_people": "violent_crime_rate", "property_crime_rate_per_100_000_people": "property_crime_rate", "murder_per_100_000_people": "murder_rate", "murder": "murders", "rape": "rapes", "robbery": "robberies"}
    cell, meta, cols = {}, {}, []
    for f, title, unit in want:
        col = names.get(f, f)
        for r in rows:
            try:
                cell.setdefault(f"{int(float(r['year']))}-01-01", {})[col] = float(r[f])
            except (KeyError, TypeError, ValueError):
                pass
        if any(col in v for v in cell.values()):
            meta[col] = dict(title=title, unit=unit, description="Maryland Statistical Analysis Center, Uniform Crime Reports, statewide totals.")
            cols.append(col)
    return series("maryland-crime", "Maryland: reported crime, year by year", "Serious crimes reported to police across the state of Maryland each year since 1975, as counts and as rates.",
                  "US", "Government and finance", "State of Maryland, Open Data Portal", "https://opendata.maryland.gov", "Open data, State of Maryland", cell, meta, cols, "year")


# ---------- United Kingdom: Office for National Statistics ----------
def uk():
    want = [("economy/inflationandpriceindices/timeseries/d7g7/mm23", "inflation", "UK inflation (consumer prices, change over a year)", "% a year"),
            ("economy/inflationandpriceindices/timeseries/l55o/mm23", "inflation_with_housing", "UK inflation including owner-occupiers' housing costs", "% a year"),
            ("employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms", "unemployment_rate", "UK unemployment rate", "% of people 16 and over in the labour force"),
            ("employmentandlabourmarket/peopleinwork/employmentandemployeetypes/timeseries/lf24/lms", "employment_rate", "UK employment rate, ages 16 to 64", "% of people aged 16 to 64"),
            ("economy/grossdomesticproductgdp/timeseries/ecy2/mgdp", "monthly_gdp_index", "UK monthly GDP", "index")]
    mon = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
    cell, meta, cols = {}, {}, []
    for uri, col, title, unit in want:
        try:
            n = 0
            for r in csv.reader(io.StringIO(text(f"https://www.ons.gov.uk/generator?format=csv&uri=/{uri}", tries=2))):
                m = re.fullmatch(r"(\d{4}) ([A-Z]{3})", r[0].strip()) if r else None
                if m and len(r) > 1 and r[1].strip() not in ("", ".."):
                    cell.setdefault(f"{m.group(1)}-{mon[m.group(2)]:02d}-01", {})[col] = float(r[1])
                    n += 1
            if n < 24:
                raise ValueError(f"{n} months")
            meta[col] = dict(title=title, unit=unit, description=f"UK Office for National Statistics series {uri.split('/')[-2].upper()}.")
            cols.append(col)
        except Exception as e:
            print(f"  uk {uri.split('/')[-2]}: {str(e)[:80]}")
        time.sleep(1)
    assert len(cols) >= 2, f"uk: only {len(cols)} series loaded"
    return series("uk-economy-monthly", "United Kingdom economy, monthly", "Prices, jobs and output in the United Kingdom, month by month, from its national statistics office.",
                  "World", "Economy and development", "UK Office for National Statistics", "https://www.ons.gov.uk", "Open Government Licence v3.0", cell, meta, cols, "month")


# ---------- Climate TRACE: emissions counted from satellites and sensors ----------
def climate_trace():
    cell, names = {}, {}
    known = iso()["name"]
    codes = sorted(c for c in known if len(c) == 3)
    groups = [codes[i:i + 50] for i in range(0, len(codes), 50)]
    _, old = prior("climate-trace-emissions", key=None) if False else (None, {})
    shown = False
    for y in range(2015, THIS_YEAR):
        for g in [None] + groups:
            try:
                j = J(f"https://api.climatetrace.org/v6/country/emissions?since={y}&to={y}" + (f"&countries={','.join(g)}" if g else ""), tries=2)
                rows = j if isinstance(j, list) else [j]
                if g and not shown:
                    print(f"  climate_trace sample: {json.dumps(j)[:300]}")
                    shown = True
                for r in rows:
                    c, e = r.get("country"), r.get("emissions") or {}
                    c = "WLD" if c == "all" else c
                    if c and len(c) == 3 and e.get("co2e_100yr"):
                        cell.setdefault((c, y), {})["greenhouse_gas_emissions"] = e["co2e_100yr"]
                        names[c] = "World" if c == "WLD" else known.get(c, c)
                        for gas in ("co2", "ch4", "n2o"):
                            if e.get(gas):
                                cell[(c, y)][gas] = e[gas]
            except Exception as e:
                print(f"  climate_trace {y}: {str(e)[:80]}")
            time.sleep(0.3)
    assert len(names) >= 100, f"climate_trace: only {len(names)} places"
    meta = dict(greenhouse_gas_emissions=dict(title="Greenhouse gas emissions (Climate TRACE)", unit="tonnes of CO2 equivalent", description="All greenhouse gases over 100 years, estimated independently from satellites and other sensors rather than from what countries report."),
                co2=dict(title="Carbon dioxide emissions (Climate TRACE)", unit="tonnes"), ch4=dict(title="Methane emissions (Climate TRACE)", unit="tonnes of methane"), n2o=dict(title="Nitrous oxide emissions (Climate TRACE)", unit="tonnes of nitrous oxide"))
    return country_year("climate-trace-emissions", "Emissions measured independently (Climate TRACE)", "Greenhouse gas emissions for every country, estimated from satellites and sensors rather than from national reports.",
                        "Climate and environment", "Climate TRACE", "https://climatetrace.org", "CC BY 4.0", cell, names, meta, ["greenhouse_gas_emissions", "co2", "ch4", "n2o"])


# ---------- US mortgages: yearly totals from the Home Mortgage Disclosure Act records ----------
def hmda():
    kinds = dict(mortgages_made="1", applications_denied="3")
    cell = {}
    for y in range(2018, THIS_YEAR):
        for col, action in kinds.items():
            try:
                j = J(f"https://ffiec.cfpb.gov/v2/data-browser-api/view/nationwide/aggregations?years={y}&actions_taken={action}", tries=2)
                a = (j.get("aggregations") or [{}])[0]
                if y == 2018 and col == "mortgages_made":
                    print(f"  hmda {y}: {json.dumps(j)[:220]}")
                if a.get("count"):
                    cell.setdefault(f"{y}-01-01", {})[col] = a["count"]
                    if col == "mortgages_made" and a.get("sum"):
                        cell[f"{y}-01-01"]["amount_lent"] = a["sum"]
            except Exception as e:
                print(f"  hmda {y} {col}: {str(e)[:60]}")
            time.sleep(0.4)
    meta = dict(mortgages_made=dict(title="US mortgages made in the year", unit="loans", description="Home loans originated, from the records lenders file under the Home Mortgage Disclosure Act."),
                amount_lent=dict(title="Amount lent in US mortgages made in the year", unit="current US$"), applications_denied=dict(title="US mortgage applications denied in the year", unit="applications"))
    return series("us-mortgage-lending", "US mortgage lending, year by year", "How many home loans US lenders made each year, how much they lent, and how many applications they turned down.",
                  "US", "Economy and development", "US Federal Financial Institutions Examination Council, HMDA Data Browser", "https://ffiec.cfpb.gov/data-browser/", PD, cell, meta, ["mortgages_made", "amount_lent", "applications_denied"], "year", min_rows=4)


# ---------- loaders that wait for a free key ----------
GRID = [("US48", "the lower 48 states"), ("PJM", "PJM (mid-Atlantic and Midwest)"), ("MISO", "MISO (Midwest and South)"), ("ERCO", "ERCOT (Texas)"), ("CISO", "California ISO"), ("SWPP", "Southwest Power Pool"), ("NYIS", "New York ISO"), ("ISNE", "ISO New England")]


def eia_grid():
    k = key("EIA_API_KEY")
    cell, meta, cols = {}, {}, []
    today = date.today().isoformat()
    for code, label in GRID:
        col, got, offset = f"demand_{code.lower()}", 0, 0
        try:
            while True:
                j = J("https://api.eia.gov/v2/electricity/rto/daily-region-data/data/?frequency=daily&data[0]=value&facets[type][]=D&facets[timezone][]=Eastern"
                      f"&facets[respondent][]={code}&start=2019-01-01&sort[0][column]=period&sort[0][direction]=asc&length=5000&offset={offset}&api_key={k}", tries=2)
                rows = j["response"]["data"]
                for r in rows:
                    if r.get("value") is not None and r["period"] < today:
                        cell.setdefault(r["period"][:10], {})[col] = float(r["value"])
                        got += 1
                offset += len(rows)
                if len(rows) < 5000:
                    break
            if got < 100:
                raise ValueError(f"{got} days")
            meta[col] = dict(title=f"Electricity demand in {label}, daily", unit="megawatt-hours in the day", description=f"US Energy Information Administration, Hourly Electric Grid Monitor, balancing authority {code}.")
            cols.append(col)
        except Exception as e:
            print(f"  eia_grid {code}: {str(e)[:60]}")
    assert len(cols) >= 4, f"eia_grid: only {len(cols)} regions loaded"
    return series("us-grid-demand-daily", "US electricity demand by grid operator, daily", "How much electricity the main US power grids deliver each day, from the grid operators' own reports.",
                  "US", "Energy", "US Energy Information Administration, Hourly Electric Grid Monitor (data from PJM, MISO, ERCOT, CAISO, SPP, NYISO and ISO New England)", "https://www.eia.gov/electricity/gridmonitor/", PD, cell, meta, cols, "day")


def us_lawmaking():
    k = key("DATA_GOV_API_KEY")
    h = {"X-Api-Key": k}
    cell = {}
    for n in range(93, 1 + (THIS_YEAR - 1789) // 2 + 1):          # the 93rd Congress sat from 1973
        d = f"{1789 + 2 * (n - 1)}-01-01"
        for col, path in (("bills_introduced", "bill"), ("laws_enacted", "law")):
            try:
                cell.setdefault(d, {})[col] = J(f"https://api.congress.gov/v3/{path}/{n}?format=json&limit=1", headers=h, tries=2)["pagination"]["count"]
            except Exception as e:
                print(f"  congress {n} {col}: {str(e)[:50]}")
            time.sleep(0.3)
    for y in range(2006, THIS_YEAR + 1):
        d = f"{y}-01-01"
        for col, path in (("regulatory_documents_posted", "documents"), ("public_comments_posted", "comments")):
            try:
                cell.setdefault(d, {})[col] = J(f"https://api.regulations.gov/v4/{path}?filter[postedDate][ge]={y}-01-01&filter[postedDate][le]={y}-12-31&page[size]=5", headers=h, tries=2)["meta"]["totalElements"]
            except Exception as e:
                print(f"  regulations {y} {col}: {str(e)[:50]}")
            time.sleep(0.3)
    cell = {d: v for d, v in cell.items() if v}
    meta = dict(bills_introduced=dict(title="Bills introduced in the US Congress that began that year", unit="bills", description="Congress.gov. Each Congress lasts two years, so there is one figure every second year; the current Congress is not finished."),
                laws_enacted=dict(title="Laws enacted by the US Congress that began that year", unit="laws", description="Congress.gov."),
                regulatory_documents_posted=dict(title="Documents posted on Regulations.gov in the year", unit="documents", description="Rules, proposed rules, notices and supporting papers posted by US federal agencies."),
                public_comments_posted=dict(title="Public comments posted on Regulations.gov in the year", unit="comments"))
    out = series("us-congress-and-rulemaking", "US Congress and federal rulemaking, by year", "How many bills Congress takes up and passes, and how much federal agencies post and the public comments on.",
                 "US", "Government and finance", "Library of Congress (Congress.gov) and US General Services Administration (Regulations.gov)", "https://api.data.gov", PD, cell, meta,
                 ["bills_introduced", "laws_enacted", "regulatory_documents_posted", "public_comments_posted"], "year", min_rows=8)
    out["partial"] = True
    return out


# ---------- US Census Bureau: every state, year by year ----------
USPS = dict(zip("01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56 72".split(),
                "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR".split()))
ACS = [("B01003_001E", "population"), ("B19013_001E", "median_household_income"), ("B01002_001E", "median_age"), ("B25077_001E", "median_home_value"), ("B25064_001E", "median_rent")]
ACS_SHARES = [  # (codes, column, how to turn the counts into a percentage)
    ("B17001_002E,B17001_001E", "poverty_rate", lambda v: 100 * v[0] / v[1]),
    ("B15003_022E,B15003_023E,B15003_024E,B15003_025E,B15003_001E", "adults_with_a_degree", lambda v: 100 * sum(v[:4]) / v[4]),
    ("B23025_005E,B23025_003E", "unemployment_rate", lambda v: 100 * v[0] / v[1]),
]


def census_states():
    k = key("CENSUS_API_KEY")
    id, cell, names = "us-states-census", {}, {}
    path = SETS / f"{id}.csv"
    if path.exists():                                       # earlier years do not change: keep them and ask only for the recent ones
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                names[r["state"]] = r["state_name"]
                cell[(r["state"], int(r["year"]))] = {c: float(v) for c, v in r.items() if c not in ("state", "state_name", "year") and v != ""}
    have = {y for _, y in cell}

    def grab(url):
        raw = fetch(url, tries=2)
        try:
            rows = json.loads(raw)
        except ValueError:
            said = " ".join(re.sub(r"<[^>]+>", " ", raw[:1500].decode("utf-8", "replace")).split()).replace(k, "[key]")
            raise ValueError("the Census service answered: " + said[:160])
        return [dict(zip(rows[0], r)) for r in rows[1:]]

    def val(x):
        try:
            v = float(x)
            return v if v >= 0 else None                    # the Census Bureau writes large negative numbers for "not available"
        except (TypeError, ValueError):
            return None
    for y in range(2010, THIS_YEAR):
        if y in have and y < THIS_YEAR - 3:
            continue
        base = f"https://api.census.gov/data/{y}/acs/acs1?key={k}&for=state:*&get=NAME,"
        try:
            for r in grab(base + ",".join(c for c, _ in ACS)):
                st = USPS.get(r["state"])
                if not st:
                    continue
                names[st] = r["NAME"]
                for code, col in ACS:
                    if val(r[code]) is not None:
                        cell.setdefault((st, y), {})[col] = val(r[code])
        except Exception as e:
            print(f"  census acs {y}: {str(e)[:70]}")
            continue
        for codes, col, share in ACS_SHARES:
            try:
                for r in grab(base + codes):
                    v = [val(r[c]) for c in codes.split(",")]
                    if USPS.get(r["state"]) and None not in v and v[-1]:
                        cell.setdefault((USPS[r["state"]], y), {})[col] = round(share(v), 2)
            except Exception as e:
                print(f"  census acs {y} {col}: {str(e)[:60]}")
            time.sleep(0.3)
        for vintage in ("NAICS2022", "NAICS2017", "NAICS2012"):   # businesses, from County Business Patterns; the industry list is renamed every five years
            try:
                for r in grab(f"https://api.census.gov/data/{y}/cbp?key={k}&get=ESTAB,EMP,PAYANN&for=state:*&{vintage}=00"):
                    st = USPS.get(r["state"])
                    if st and val(r["ESTAB"]):
                        cell.setdefault((st, y), {}).update({k: v for k, v in (("business_establishments", val(r["ESTAB"])), ("employees_at_businesses", val(r["EMP"])),
                                                                             ("annual_payroll", val(r["PAYANN"]) * 1000 if val(r["PAYANN"]) is not None else None)) if v is not None})
                break
            except Exception:
                time.sleep(0.2)
        time.sleep(0.3)
    cols = [c for _, c in ACS] + [c for _, c, _ in ACS_SHARES] + ["business_establishments", "employees_at_businesses", "annual_payroll"]
    cols = [c for c in cols if any(c in v for v in cell.values())]
    S = "US Census Bureau, American Community Survey, 1-year estimates"
    meta = dict(population=dict(title="Population of the state", unit="people", description=S + ", table B01003."),
                median_household_income=dict(title="Median household income", unit="US$ a year, in that year's dollars", description=S + ", table B19013. Not adjusted for inflation."),
                median_age=dict(title="Median age", unit="years", description=S + ", table B01002."),
                median_home_value=dict(title="Median value of owner-occupied homes", unit="US$", description=S + ", table B25077."),
                median_rent=dict(title="Median monthly rent, with utilities", unit="US$ a month", description=S + ", table B25064 (gross rent)."),
                poverty_rate=dict(title="People living below the poverty line", unit="% of people", description=S + ", table B17001."),
                adults_with_a_degree=dict(title="Adults aged 25 and over with a bachelor's degree or higher", unit="% of adults 25 and over", description=S + ", table B15003."),
                unemployment_rate=dict(title="Unemployment rate (survey-based)", unit="% of the civilian labour force", description=S + ", table B23025. This differs slightly from the official monthly rate."),
                business_establishments=dict(title="Business establishments", unit="establishments", description="US Census Bureau, County Business Patterns: places of business with paid employees."),
                employees_at_businesses=dict(title="Employees at those businesses", unit="people", description="US Census Bureau, County Business Patterns: employees in the pay period including March 12."),
                annual_payroll=dict(title="Annual payroll of those businesses", unit="US$", description="US Census Bureau, County Business Patterns."))
    rows = [[st, names.get(st, st), y] + [num(v.get(c)) for c in cols] for (st, y), v in sorted(cell.items())]
    assert len(rows) >= 200 and len({r[2] for r in rows}) >= 5, f"{id}: only {len(rows)} rows"
    return table(id, "US states: people, income, housing and business", "Every US state, the District of Columbia and Puerto Rico, year by year: population, income, age, home values, rent, poverty, education, unemployment and businesses.",
                 "US", "People and society", "US Census Bureau, American Community Survey and County Business Patterns", "https://www.census.gov/data/developers/data-sets.html", PD,
                 ["state", "year"], "year", "year", dict(col="state", label_col="state_name", label="State"), ["state", "state_name", "year"] + cols, rows, meta)



# ---------- CDC PLACES: health in every US state, built up from its counties ----------
def cdc_places():
    found = J("https://api.us.socrata.com/api/catalog/v1?domains=data.cdc.gov&q=PLACES%20county%20data&limit=30", tries=2)["results"]
    picks = []
    for r in found:
        m = re.search(r"PLACES: County Data \(GIS Friendly Format\), (\d{4}) release", r["resource"]["name"])
        if m:
            picks.append((int(m.group(1)), r["resource"]["id"], r["resource"].get("columns_field_name") or []))
    assert picks, "cdc_places: the county file was not found in the CDC catalog"
    year, rid, fields = max(picks)
    want = [("obesity", "Adults with obesity"), ("diabetes", "Adults with diabetes"), ("csmoking", "Adults who smoke"), ("bphigh", "Adults with high blood pressure"), ("depression", "Adults ever told they have depression"),
            ("lpa", "Adults with no physical activity in their free time"), ("access2", "Adults aged 18 to 64 with no health insurance"), ("sleep", "Adults who sleep less than seven hours"), ("binge", "Adults who binge drink"),
            ("ghlth", "Adults in fair or poor health")]
    have = [(k, t) for k, t in want if f"{k}_crudeprev" in fields]
    pop = "totalpopulation" if "totalpopulation" in fields else "totalpop18plus"
    assert len(have) >= 4 and pop in fields, f"cdc_places: unexpected columns {fields[:30]}"
    rows = J(f"https://data.cdc.gov/resource/{rid}.json?$select=stateabbr,statedesc,{pop}," + ",".join(f"{k}_crudeprev" for k, _ in have) + "&$limit=6000", tries=2, timeout=200)
    agg = {}
    for r in rows:
        try:
            w = float(r[pop])
        except (KeyError, TypeError, ValueError):
            continue
        a = agg.setdefault((r.get("stateabbr"), r.get("statedesc")), dict(pop=0.0))
        a["pop"] += w
        for k, _ in have:
            try:
                a[k] = a.get(k, 0.0) + float(r[f"{k}_crudeprev"]) * w
                a["w_" + k] = a.get("w_" + k, 0.0) + w
            except (KeyError, TypeError, ValueError):
                pass
    cols = ["population"] + [k for k, _ in have]
    names = {"csmoking": "adults_who_smoke", "bphigh": "high_blood_pressure", "lpa": "no_leisure_physical_activity", "access2": "no_health_insurance", "sleep": "short_sleep", "binge": "binge_drinking", "ghlth": "fair_or_poor_health"}
    out_cols = ["population"] + [names.get(k, k) for k, _ in have]
    out = [[st, name, year, round(a["pop"])] + [num(a[k] / a["w_" + k]) if a.get("w_" + k) else "" for k, _ in have] for (st, name), a in sorted(agg.items()) if st and name]
    meta = {names.get(k, k): dict(title=t, unit="% of adults", description="CDC PLACES model-based county estimates, averaged across each state's counties in proportion to their population. A guide, not an official state figure.") for k, t in have}
    meta["population"] = dict(title="Population covered", unit="people")
    return table("us-states-health", "Health in every US state", "How common obesity, diabetes, smoking, high blood pressure and other conditions are among adults in each state, built up from county estimates.",
                 "US", "Health", "US Centers for Disease Control and Prevention, PLACES", "https://www.cdc.gov/places/", PD, ["state", "year"], "year", "year", dict(col="state", label_col="state_name", label="State"),
                 ["state", "state_name", "year"] + out_cols, out, meta, min_rows=40)


# ---------- UN Comtrade: what every country sells to and buys from the rest of the world ----------
COMTRADE_CODES = {"842": "USA", "699": "IND", "251": "FRA", "579": "NOR", "757": "CHE", "381": "ITA", "490": "TWN"}      # where its numbering differs from the UN's usual one


def comtrade():
    id, cell, names = "world-trade-in-goods", {}, {}
    path = SETS / f"{id}.csv"
    if path.exists():                                       # earlier years rarely change: keep them and ask only for recent ones
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                names[r["code"]] = r["country"]
                cell[(r["code"], int(r["year"]))] = {c: float(r[c]) for c in ("goods_exports", "goods_imports") if r.get(c, "") != ""}
    have = {}
    for (_, y) in cell:
        have[y] = have.get(y, 0) + 1
    h = {"Ocp-Apim-Subscription-Key": os.environ["COMTRADE_API_KEY"].strip()} if os.environ.get("COMTRADE_API_KEY", "").strip() else None
    m49, known, shown = iso()["m49"], iso()["name"], False
    for y in range(2000, THIS_YEAR):
        if have.get(y, 0) >= 100 and y < THIS_YEAR - 3:
            continue
        for flow, col in (("X", "goods_exports"), ("M", "goods_imports")):
            try:
                j = J(f"https://comtradeapi.un.org/public/v1/preview/C/A/HS?period={y}&partnerCode=0&cmdCode=TOTAL&flowCode={flow}&includeDesc=true", headers=h, tries=2, timeout=120)
                rows = j.get("data") or []
                if not shown:
                    print(f"  comtrade {y}: {len(rows)} rows; {json.dumps(rows[:1])[:420] if rows else json.dumps(j)[:300]}")
                    shown = True
                for r in rows:
                    num_code = str(r.get("reporterCode"))
                    code = r.get("reporterISO") or COMTRADE_CODES.get(num_code) or m49.get(num_code)
                    if code and len(code) == 3 and r.get("primaryValue") and str(r.get("partnerCode")) == "0":
                        cell.setdefault((code, y), {})[col] = r["primaryValue"]
                        names[code] = known.get(code) or r.get("reporterDesc") or code
            except Exception as e:
                print(f"  comtrade {y} {flow}: {str(e)[:70]}")
            time.sleep(1.5)                                 # the public service allows only a slow pace
    for v in cell.values():
        if "goods_exports" in v and "goods_imports" in v:
            v["goods_trade_balance"] = v["goods_exports"] - v["goods_imports"]
    S = "UN Comtrade, as each country reported it, all goods, all trading partners together."
    meta = dict(goods_exports=dict(title="Goods exported (UN Comtrade)", unit="current US$", description=S), goods_imports=dict(title="Goods imported (UN Comtrade)", unit="current US$", description=S),
                goods_trade_balance=dict(title="Goods trade balance (UN Comtrade)", unit="current US$", description="Exports minus imports of goods, worked out here from the two reported totals."))
    return country_year(id, "World trade in goods: exports and imports by country", "What each country sold to and bought from the rest of the world in goods each year, as reported to the United Nations.",
                        "Economy and development", "UN Comtrade (UN Statistics Division)", "https://comtrade.un.org", "UN Comtrade terms: free to use with the source named; check them before commercial reuse", cell, names, meta,
                        ["goods_exports", "goods_imports", "goods_trade_balance"])


# ---------- more loaders that wait for a free key ----------
def us_crops():
    k = key("NASS_API_KEY")
    want = [("CORN, GRAIN - PRODUCTION, MEASURED IN BU", "corn_production", "US corn production", "bushels"), ("CORN, GRAIN - YIELD, MEASURED IN BU / ACRE", "corn_yield", "US corn yield", "bushels per acre"),
            ("SOYBEANS - PRODUCTION, MEASURED IN BU", "soybean_production", "US soybean production", "bushels"), ("SOYBEANS - YIELD, MEASURED IN BU / ACRE", "soybean_yield", "US soybean yield", "bushels per acre"),
            ("WHEAT - PRODUCTION, MEASURED IN BU", "wheat_production", "US wheat production", "bushels"), ("WHEAT - YIELD, MEASURED IN BU / ACRE", "wheat_yield", "US wheat yield", "bushels per acre"),
            ("COTTON - PRODUCTION, MEASURED IN 480 LB BALES", "cotton_production", "US cotton production", "bales of 480 pounds"), ("RICE - PRODUCTION, MEASURED IN CWT", "rice_production", "US rice production", "hundredweight (100 pounds)")]
    cell, meta, cols = {}, {}, []
    for sd, col, title, unit in want:
        try:
            q = urllib.parse.urlencode(dict(key=k, short_desc=sd, agg_level_desc="NATIONAL", source_desc="SURVEY", reference_period_desc="YEAR", format="JSON"))
            rows = J("https://quickstats.nass.usda.gov/api/api_GET/?" + q, tries=2, timeout=200)["data"]
            n = 0
            for r in rows:
                v = str(r.get("Value", "")).replace(",", "").strip()
                if r.get("domain_desc", "TOTAL") == "TOTAL" and re.fullmatch(r"\d+(\.\d+)?", v) and int(r["year"]) < THIS_YEAR:
                    cell.setdefault(f"{int(r['year'])}-01-01", {})[col] = float(v)
                    n += 1
            if n < 20:
                raise ValueError(f"{n} years")
            meta[col] = dict(title=title, unit=unit, description=f"USDA National Agricultural Statistics Service, survey estimate: {sd.title()}.")
            cols.append(col)
        except Exception as e:
            print(f"  us_crops {col}: {str(e)[:80]}")
        time.sleep(0.5)
    assert len(cols) >= 3, f"us_crops: only {len(cols)} series loaded"
    return series("us-crop-production", "US crop production and yields, year by year", "How much corn, soybeans, wheat, cotton and rice US farms grow each year, and how much they get from each acre.",
                  "US", "Economy and development", "US Department of Agriculture, National Agricultural Statistics Service (Quick Stats)", "https://quickstats.nass.usda.gov", PD, cell, meta, cols, "year")


def us_elections():
    k = key("DATA_GOV_API_KEY")
    kinds = dict(candidates_for_president="candidates/?office=P&", candidates_for_senate="candidates/?office=S&", candidates_for_house="candidates/?office=H&", political_committees="committees/?")
    _, old = prior("us-election-candidates")
    cell, last = {}, THIS_YEAR + THIS_YEAR % 2
    for cyc in range(1980, last + 1, 2):
        d = f"{cyc}-01-01"
        if d in old and cyc < last - 2 and all(old[d].get(c, "") != "" for c in kinds):
            cell[d] = {c: float(old[d][c]) for c in kinds}
            continue
        for col, path in kinds.items():
            try:
                n = J(f"https://api.open.fec.gov/v1/{path}cycle={cyc}&per_page=1&api_key={k}", tries=2)["pagination"]["count"]
                if n:
                    cell.setdefault(d, {})[col] = n
            except Exception as e:
                print(f"  us_elections {cyc} {col}: {str(e)[:50]}")
            time.sleep(0.4)
    meta = dict(candidates_for_president=dict(title="Candidates registered for US president in the two-year election cycle", unit="candidates", description="Federal Election Commission. A cycle is named for the year it ends; most presidential hopefuls never appear on a ballot."),
                candidates_for_senate=dict(title="Candidates registered for the US Senate in the election cycle", unit="candidates"), candidates_for_house=dict(title="Candidates registered for the US House in the election cycle", unit="candidates"),
                political_committees=dict(title="Political committees registered with the US election regulator in the cycle", unit="committees"))
    out = series("us-election-candidates", "US federal elections: candidates and committees by cycle", "How many people register to run for president, the Senate and the House in each two-year election cycle, and how many political committees are active.",
                 "US", "Government and finance", "US Federal Election Commission", "https://www.fec.gov/data/", PD, cell, meta, list(kinds), "year", min_rows=8)
    out["partial"] = True
    return out


def dated(j, path=""):
    """A dict of 'MM-YYYY' -> number found anywhere in a reply, preferring actual counts for the United States."""
    best = None
    if isinstance(j, dict):
        keys = list(j)
        if keys and sum(bool(re.fullmatch(r"\d{2}-\d{4}", str(x))) for x in keys) >= 0.8 * len(keys):
            return (("actuals" in path.lower()) * 2 + ("united states" in path.lower() and "clearance" not in path.lower()), j)
        for a, v in j.items():
            r = dated(v, f"{path}/{a}")
            if r and (best is None or r[0] > best[0]):
                best = r
    return best


def us_crime():
    k = key("DATA_GOV_API_KEY")
    kinds = [("violent-crime", "violent_crimes", "US violent crimes reported to police in the month"), ("property-crime", "property_crimes", "US property crimes reported to police in the month"),
             ("homicide", "homicides", "US homicides reported to police in the month"), ("motor-vehicle-theft", "motor_vehicle_thefts", "US motor vehicle thefts reported to police in the month")]
    cell, meta, cols, this = {}, {}, [], date.today().strftime("%Y-%m")
    for slug_, col, title in kinds:
        try:
            j = J(f"https://api.usa.gov/crime/fbi/cde/summarized/national/{slug_}?from=01-2015&to={date.today().strftime('%m-%Y')}&API_KEY={k}", tries=2)
            hit = dated(j)
            if not hit:
                raise ValueError("no monthly counts: " + json.dumps(j)[:160])
            n = 0
            for mmyyyy, v in hit[1].items():
                d = f"{mmyyyy[3:]}-{mmyyyy[:2]}"
                if v is not None and d < this:
                    cell.setdefault(d + "-01", {})[col] = float(v)
                    n += 1
            if n < 24:
                raise ValueError(f"{n} months")
            meta[col] = dict(title=title, unit="offences", description="FBI Crime Data Explorer, from the police agencies that report. The three newest months are left out, because agencies are still sending their reports for them.")
            cols.append(col)
        except Exception as e:
            print(f"  us_crime {slug_}: {str(e)[:200]}")
        time.sleep(0.5)
    assert cols, "us_crime: nothing loaded"
    print("  us_crime newest months:", [(d, v.get("violent_crimes")) for d, v in sorted(cell.items())[-8:]])
    for d in sorted(cell)[-3:]:
        del cell[d]
    return series("us-crime-monthly", "US crime reported to police, monthly", "Violent crime, property crime, homicides and vehicle thefts reported by US police agencies each month.",
                  "US", "Government and finance", "US Federal Bureau of Investigation, Crime Data Explorer", "https://cde.ucr.cjis.gov", PD, cell, meta, cols, "month")


def us_colleges():
    k = key("DATA_GOV_API_KEY")
    F = ["id", "school.name", "school.city", "school.state", "latest.student.size", "latest.admissions.admission_rate.overall", "latest.cost.tuition.in_state", "latest.cost.tuition.out_of_state",
         "latest.completion.rate_suppressed.overall", "latest.earnings.10_yrs_after_entry.median"]
    rows = []
    for page in range(10):                                   # the 1,000 largest colleges that are open
        j = J(f"https://api.data.gov/ed/collegescorecard/v1/schools.json?fields={','.join(F)}&per_page=100&page={page}&sort=latest.student.size:desc&school.operating=1", headers={"X-Api-Key": k}, tries=2)
        if page == 0:
            print("  us_colleges sample:", json.dumps(j.get("results", [{}])[:1])[:300])
        pct = lambda x: "" if x is None else round(100 * x, 1)
        for r in j.get("results") or []:
            g = lambda f: r.get(f)
            if g("id") and g("school.name"):
                rows.append([g("id"), g("school.name"), THIS_YEAR, g("school.city") or "", g("school.state") or "", num(g("latest.student.size")), pct(g("latest.admissions.admission_rate.overall")),
                             num(g("latest.cost.tuition.in_state")), num(g("latest.cost.tuition.out_of_state")), pct(g("latest.completion.rate_suppressed.overall")), num(g("latest.earnings.10_yrs_after_entry.median"))])
        time.sleep(0.4)
    S = "US Department of Education, College Scorecard, latest figures."
    meta = dict(city=dict(title="City"), state=dict(title="State"), undergraduates=dict(title="Undergraduate students", unit="students", description=S), admission_rate=dict(title="Share of applicants admitted", unit="% of applicants", description=S),
                tuition_in_state=dict(title="Tuition and fees for in-state students", unit="US$ a year", description=S), tuition_out_of_state=dict(title="Tuition and fees for out-of-state students", unit="US$ a year", description=S),
                graduation_rate=dict(title="Share of students who complete their course", unit="% of students", description=S), median_earnings_after_10_years=dict(title="Median earnings ten years after starting", unit="US$ a year", description=S + " Former students who received federal aid."))
    return table("us-colleges", "US colleges: size, cost, graduation and earnings", "The thousand largest US colleges and universities: how many students, how hard to get in, what it costs, how many finish and what they earn later.",
                 "US", "People and society", "US Department of Education, College Scorecard", "https://collegescorecard.ed.gov/data/", PD, ["id", "year"], "year", "year", dict(col="id", label_col="college", label="College"),
                 ["id", "college", "year", "city", "state", "undergraduates", "admission_rate", "tuition_in_state", "tuition_out_of_state", "graduation_rate", "median_earnings_after_10_years"], rows, meta, min_rows=200)


def us_ev_charging():
    k = key("DATA_GOV_API_KEY")
    raw, why = None, ""
    for host in ("developer.nlr.gov", "developer.nrel.gov"):        # the laboratory was renamed in 2025 and its address moved with it
        try:
            raw = text(f"https://{host}/api/alt-fuel-stations/v1.csv?api_key={k}&fuel_type=ELEC&status=E&access=public", tries=2, timeout=400)
            break
        except Exception as e:
            why += f" {host}: {str(e)[:70]};"
    assert raw, "us_ev_charging:" + why.replace(k, "[key]")
    rows = list(csv.DictReader(io.StringIO(raw)))
    assert len(rows) > 5000, f"us_ev_charging: {len(rows)} stations: {raw[:150]}"
    norm = {h: re.sub(r"[^a-z0-9]+", "_", h.lower()).strip("_") for h in rows[0]}
    col = lambda *words: next((h for h, n in norm.items() if all(w in n for w in words)), None)
    opened, l2, fast = col("open", "date"), col("level2"), col("dc", "fast")
    assert opened, f"us_ev_charging: no opening date among {list(norm.values())[:40]}"
    add = {}
    for r in rows:
        m = (r.get(opened) or "")[:7]
        m = m if re.fullmatch(r"\d{4}-\d{2}", m) and m >= "2010-01" else "2010-01"       # stations with no date, or older ones, count from the start
        a = add.setdefault(m, [0, 0, 0])
        a[0] += 1
        a[1] += int(float(r.get(l2) or 0)) + int(float(r.get(fast) or 0)) if l2 and fast else 0
        a[2] += int(float(r.get(fast) or 0)) if fast else 0
    cell, run, this = {}, [0, 0, 0], date.today().strftime("%Y-%m")
    for m in sorted(add):
        run = [run[i] + add[m][i] for i in range(3)]
        if m < this:
            cell[m + "-01"] = dict(charging_stations=run[0], charging_ports=run[1], fast_charging_ports=run[2])
    D = "US Department of Energy, Alternative Fuels Data Center, kept by the National Renewable Energy Laboratory. Counts stations open to the public today by the month they opened, so stations that have since closed are not in earlier months."
    meta = dict(charging_stations=dict(title="US public electric vehicle charging stations", unit="stations", description=D), charging_ports=dict(title="US public electric vehicle charging ports", unit="ports", description=D),
                fast_charging_ports=dict(title="US public fast-charging ports", unit="ports", description=D))
    return series("us-ev-charging-stations", "US electric vehicle charging stations, monthly", "How the public network for charging electric cars has grown in the United States.",
                  "US", "Energy", "US Department of Energy and National Renewable Energy Laboratory, Alternative Fuels Data Center", "https://afdc.energy.gov/stations", PD, cell, meta, ["charging_stations", "charging_ports", "fast_charging_ports"], "month")


def foods():
    k = key("DATA_GOV_API_KEY")
    N = {"208": "calories", "957": "calories", "958": "calories", "203": "protein", "204": "fat", "205": "carbohydrate", "291": "fibre", "269": "sugars", "307": "sodium", "301": "calcium", "303": "iron", "401": "vitamin_c"}
    cols = ["calories", "protein", "fat", "carbohydrate", "fibre", "sugars", "sodium", "calcium", "iron", "vitamin_c"]
    rows, seen = [], set()
    for page in range(1, 6):
        j = J(f"https://api.nal.usda.gov/fdc/v1/foods/list?dataType=Foundation&pageSize=200&pageNumber={page}", headers={"X-Api-Key": k}, tries=2)
        if page == 1:
            print("  foods sample:", json.dumps(j[:1] if isinstance(j, list) else j)[:300])
        if not isinstance(j, list) or not j:
            break
        for f in j:
            got = {}
            for n in f.get("foodNutrients") or []:
                c = N.get(str(n.get("number")))
                if c and n.get("amount") is not None and c not in got:
                    got[c] = n["amount"]
            name = (f.get("description") or "").strip()
            if f.get("fdcId") and name and name.lower() not in seen and len(got) >= 3:
                seen.add(name.lower())
                rows.append([f["fdcId"], name, THIS_YEAR] + [num(got.get(c)) for c in cols])
        time.sleep(0.4)
    U = dict(calories="kilocalories per 100 g", sodium="mg per 100 g", calcium="mg per 100 g", iron="mg per 100 g", vitamin_c="mg per 100 g")
    meta = {c: dict(title=c.replace("_", " ").capitalize(), unit=U.get(c, "g per 100 g"), description="USDA FoodData Central, Foundation Foods: laboratory analysis of the food as described.") for c in cols}
    return table("food-nutrients", "What is in common foods: calories, protein, fat and more", "Laboratory measurements of the nutrients in a few hundred everyday foods, per 100 grams.",
                 "US", "Health", "US Department of Agriculture, FoodData Central", "https://fdc.nal.usda.gov", "Public domain (CC0)", ["food_id", "year"], "year", "year", dict(col="food_id", label_col="food", label="Food"),
                 ["food_id", "food", "year"] + cols, rows, meta, min_rows=50)


def hud_rents():
    k = key("HUD_API_TOKEN")
    h = {"Authorization": "Bearer " + k, "Accept": "application/json"}
    id, cell, names = "us-states-rents", {}, {}
    path = SETS / f"{id}.csv"
    if path.exists():                                       # a year's rents do not change once published
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                names[r["state"]] = r["state_name"]
                cell[(r["state"], int(r["year"]))] = {c: float(v) for c, v in r.items() if c not in ("state", "state_name", "year") and v != ""}
    have = {y for _, y in cell}
    states = J("https://www.huduser.gov/hudapi/public/fmr/listStates", headers=h, tries=2)
    states = states.get("data", states) if isinstance(states, dict) else states
    codes = [(x.get("state_code"), x.get("state_name")) for x in states if x.get("state_code") and len(x["state_code"]) == 2]
    assert len(codes) >= 50, "hud_rents: states list: " + json.dumps(states)[:200]

    def one(code, y):
        j = J(f"https://www.huduser.gov/hudapi/public/fmr/statedata/{code}?year={y}", headers=h, tries=2)
        d = j.get("data", j)
        rows = (d.get("counties") or []) + (d.get("metroareas") or [])
        pick = lambda r, *names_: next((float(r[n]) for n in names_ if r.get(n) not in (None, "")), None)
        return [(pick(r, "One-Bedroom", "one_bedroom"), pick(r, "Two-Bedroom", "two_bedroom"), pick(r, "Three-Bedroom", "three_bedroom")) for r in rows], j
    median = lambda v: sorted(v)[len(v) // 2] if len(v) % 2 else sum(sorted(v)[len(v) // 2 - 1:len(v) // 2 + 1]) / 2
    shown = False
    for y in range(2021, THIS_YEAR + 2):
        if y in have:
            continue
        try:
            first, raw = one("MD", y)
            if not shown:
                print(f"  hud_rents {y}: {json.dumps(raw)[:380]}")
                shown = True
            if not first:
                continue                                    # that year is not published yet
        except Exception as e:
            print(f"  hud_rents {y}: {str(e)[:70]}")
            continue
        for code, name in codes:
            try:
                rows, _ = (first, None) if code == "MD" else one(code, y)
                two = [r[1] for r in rows if r[1]]
                if two:
                    names[code] = name
                    cell[(code, y)] = dict(one_bedroom_rent=median([r[0] for r in rows if r[0]] or two), two_bedroom_rent=median(two), three_bedroom_rent=median([r[2] for r in rows if r[2]] or two),
                                           highest_two_bedroom_rent=max(two), lowest_two_bedroom_rent=min(two), areas=len(two))
            except Exception as e:
                print(f"  hud_rents {code} {y}: {str(e)[:60]}")
            time.sleep(1.1)                                 # the service allows about one request a second
    cols = ["one_bedroom_rent", "two_bedroom_rent", "three_bedroom_rent", "lowest_two_bedroom_rent", "highest_two_bedroom_rent", "areas"]
    D = "US Department of Housing and Urban Development, Fair Market Rents: the rent, with utilities, that 40% of typical homes in an area fall under. Here, the middle value across the state's counties and metropolitan areas, each counted once."
    meta = dict(one_bedroom_rent=dict(title="Typical fair market rent, one bedroom", unit="US$ a month", description=D), two_bedroom_rent=dict(title="Typical fair market rent, two bedrooms", unit="US$ a month", description=D),
                three_bedroom_rent=dict(title="Typical fair market rent, three bedrooms", unit="US$ a month", description=D), lowest_two_bedroom_rent=dict(title="Lowest two-bedroom fair market rent in the state", unit="US$ a month"),
                highest_two_bedroom_rent=dict(title="Highest two-bedroom fair market rent in the state", unit="US$ a month"), areas=dict(title="Counties and metropolitan areas counted", unit="areas"))
    rows = [[st, names.get(st, st), y] + [num(v.get(c)) for c in cols] for (st, y), v in sorted(cell.items())]
    return table(id, "US rents by state: fair market rents", "What a modest home rents for in each US state, from the federal government's yearly fair market rents.",
                 "US", "People and society", "US Department of Housing and Urban Development, Fair Market Rents", "https://www.huduser.gov/portal/datasets/fmr.html", PD,
                 ["state", "year"], "year", "year", dict(col="state", label_col="state_name", label="State"), ["state", "state_name", "year"] + cols, rows, meta, min_rows=40)


def us_air_quality():
    k, email = key("AQS_KEY"), key("AQS_EMAIL")
    id, cell, names = "us-states-air-quality", {}, {}
    path = SETS / f"{id}.csv"
    if path.exists():
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                names[r["state"]] = r["state_name"]
                cell[(r["state"], int(r["year"]))] = {c: float(v) for c, v in r.items() if c not in ("state", "state_name", "year") and v != ""}
    have = {y for _, y in cell}
    missing = [y for y in range(THIS_YEAR - 1, THIS_YEAR - 6, -1) if y not in have][:1]      # the service is slow by design: one new year on each run, newest first
    shown = False
    for y in missing:
        for fips, st in USPS.items():
            try:
                j = J(f"https://aqs.epa.gov/data/api/annualData/byState?email={urllib.parse.quote(email)}&key={k}&param=88101&bdate={y}0101&edate={y}1231&state={fips}", tries=2, timeout=200)
                rows = j.get("Data") or []
                if not shown and rows:
                    print("  us_air_quality sample:", {a: rows[0].get(a) for a in ("state", "county", "pollutant_standard", "event_type", "arithmetic_mean", "units_of_measure", "validity_indicator")})
                    shown = True
                sites = {}
                for r in rows:
                    if str(r.get("pollutant_standard", "")).startswith("PM25 Annual") and r.get("event_type") != "Events Excluded" and r.get("validity_indicator") == "Y" and r.get("arithmetic_mean") is not None:
                        sites.setdefault((r.get("county_code"), r.get("site_number")), []).append(float(r["arithmetic_mean"]))
                if sites:
                    means = [sum(v) / len(v) for v in sites.values()]
                    names[st] = rows[0].get("state") or st
                    cell[(st, y)] = dict(fine_particles=round(sum(means) / len(means), 2), dirtiest_monitor=round(max(means), 2), cleanest_monitor=round(min(means), 2), monitors=len(means))
            except Exception as e:
                print(f"  us_air_quality {st} {y}: {str(e)[:60]}")
            time.sleep(5.5)                                 # the service asks for five seconds between requests
    D = "US Environmental Protection Agency, Air Quality System: the yearly average of fine particles (PM2.5) at each valid monitor, then averaged across the state's monitors. Monitors are not spread evenly, so this is a guide rather than what the average resident breathes."
    meta = dict(fine_particles=dict(title="Fine particle pollution (PM2.5), average across the state's monitors", unit="micrograms per cubic metre", description=D), dirtiest_monitor=dict(title="Highest yearly PM2.5 at any monitor in the state", unit="micrograms per cubic metre"),
                cleanest_monitor=dict(title="Lowest yearly PM2.5 at any monitor in the state", unit="micrograms per cubic metre"), monitors=dict(title="Monitors counted", unit="monitors"))
    cols = ["fine_particles", "dirtiest_monitor", "cleanest_monitor", "monitors"]
    rows = [[st, names.get(st, st), y] + [num(v.get(c)) for c in cols] for (st, y), v in sorted(cell.items())]
    return table(id, "Air quality in every US state: fine particles", "How much fine particle pollution the air holds in each US state, from the government's monitors.",
                 "US", "Climate and environment", "US Environmental Protection Agency, Air Quality System", "https://www.epa.gov/aqs", PD, ["state", "year"], "year", "year", dict(col="state", label_col="state_name", label="State"),
                 ["state", "state_name", "year"] + cols, rows, meta, min_rows=30)


def birds():
    k = key("EBIRD_API_KEY")
    h = {"X-eBirdApiToken": k}
    id = "bird-observations-daily"
    _, old = prior(id)
    regions = [("US", "the United States", "us"), ("IN", "India", "india"), ("GB", "the United Kingdom", "uk")]
    cols = [f"{what}_{tag}" for _, _, tag in regions for what in ("checklists", "species")]
    cell = {d: {c: float(r[c]) for c in cols if r.get(c, "") != ""} for d, r in old.items()}
    today, shown = date.today(), False
    for back in range(3, 34 if len(cell) < 20 else 9):       # recent days are still being filled in by observers, so they are re-read for a week
        day = date.fromordinal(today.toordinal() - back)
        d = day.isoformat()
        for code, _, tag in regions:
            try:
                j = J(f"https://api.ebird.org/v2/product/stats/{code}/{day.year}/{day.month}/{day.day}", headers=h, tries=2)
                if not shown:
                    print("  birds sample:", json.dumps(j)[:200])
                    shown = True
                if j.get("numChecklists"):
                    cell.setdefault(d, {})[f"checklists_{tag}"] = j["numChecklists"]
                    cell[d][f"species_{tag}"] = j.get("numSpecies")
            except Exception as e:
                print(f"  birds {code} {d}: {str(e)[:60]}")
            time.sleep(0.3)
    meta = {}
    for _, label, tag in regions:
        meta[f"checklists_{tag}"] = dict(title=f"Bird checklists sent in from {label} that day", unit="checklists", description="eBird, Cornell Lab of Ornithology: lists of birds seen, sent in by birdwatchers. The newest three days are left out because lists are still arriving.")
        meta[f"species_{tag}"] = dict(title=f"Bird species reported in {label} that day", unit="species", description="eBird, Cornell Lab of Ornithology.")
    return series(id, "Birds seen each day: eBird checklists and species", "How many birdwatching lists are sent in each day, and how many kinds of bird they report, for the United States, India and the United Kingdom.",
                  "World", "Climate and environment", "eBird, Cornell Lab of Ornithology", "https://ebird.org", "eBird API terms: free for non-commercial use with the source named", cell, meta, cols, "day", min_rows=5)


def us_courts():
    k = key("COURTLISTENER_API_TOKEN")
    h = {"Authorization": "Token " + k}
    id = "us-court-opinions"
    store = SETS.parent / "cache" / f"{id}.json"            # the service answers only a handful of requests a day, so every answer is kept and the series grows over several days
    got = json.loads(store.read_text()) if store.exists() else {}
    for y in range(THIS_YEAR, 1949, -1):
        if str(y) in got and y < THIS_YEAR - 1:
            continue
        try:
            n = J(f"https://www.courtlistener.com/api/rest/v4/search/?type=o&filed_after={y}-01-01&filed_before={y}-12-31", headers=h, tries=1, timeout=120)["count"]
            assert isinstance(n, int), f"count is {str(n)[:60]}"
            got[str(y)] = n
        except Exception as e:
            print(f"  us_courts stopped at {y}: {str(e)[:60]}; {len(got)} years held so far")
            break                                           # turned away: stop at once and try again on the next run
        time.sleep(8)
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(got, sort_keys=True, indent=0))
    newest = THIS_YEAR if str(THIS_YEAR) in got else THIS_YEAR - 1
    keep = {}
    for y in range(newest, 1949, -1):                       # only the unbroken run of years ending with the newest: a gap would make an old year look like the latest
        if str(y) not in got:
            break
        keep[f"{y}-01-01"] = dict(court_opinions=got[str(y)])
    assert len(keep) >= 8, f"us_courts: {len(keep)} years in a row so far; the series is published once eight are held"
    meta = dict(court_opinions=dict(title="US court opinions published in the year", unit="opinions", description="Written decisions of federal and state courts collected by CourtListener (Free Law Project). Coverage of lower courts is incomplete; the current year is not over. Earlier years are added a few at a time."))
    out = series(id, "US court opinions, year by year", "How many written decisions US courts publish each year.",
                 "US", "Government and finance", "CourtListener, Free Law Project", "https://www.courtlistener.com", "Public domain court documents; CourtListener metadata CC BY-ND", keep, meta, ["court_opinions"], "year", min_rows=8)
    out["partial"] = True
    return out


# ---------- addresses to look at before writing a loader; not part of a normal run ----------
PROBES = ["https://noaadata.apps.nsidc.org/NOAA/G02135/north/daily/data/", "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt",
          "https://services.swpc.noaa.gov/json/solar-cycle/observed-solar-cycle-indices.json", "https://www.nhc.noaa.gov/data/hurdat/",
          "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/volcanoes?page=1&itemsPerPage=3", "https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/tsunamis/events?page=1&itemsPerPage=3",
          "https://api.nobelprize.org/2.1/laureates?limit=1", "https://ssd-api.jpl.nasa.gov/cad.api?dist-max=0.05&date-min=now&date-max=%2B30&fullname=true&diameter=true",
          "https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query=select+top+3+pl_name,hostname,discoverymethod,disc_year,pl_orbper,pl_rade,pl_bmasse,pl_eqt,sy_dist,disc_facility+from+pscomppars&format=csv",
          "https://www.worldbank.org/en/research/commodity-markets"]
PROBES_OLD = ["https://www.fao.org/fileadmin/templates/worldfood/Reports_and_docs/Food_price_indices_data.csv",
          "https://www.fao.org/media/docs/worldfoodsituationlibraries/default-document-library/food_price_indices_data.csv",
          "https://data.baltimorecity.gov/api/search/v1/collections/dataset/items?q=part%201%20crime&limit=4",
          "https://api.us.socrata.com/api/catalog/v1?domains=data.transportation.gov&q=monthly%20ridership&limit=5",
          "https://api.us.socrata.com/api/catalog/v1?domains=data.cdc.gov&q=PLACES%20county%20data&limit=5",
          "https://educationdata.urban.org/api/v1/college-university/ipeds/fall-enrollment/summaries?var=enrollment_fall&stat=sum&by=year",
          "https://data.sec.gov/api/xbrl/frames/us-gaap/Revenues/USD/CY2024.json",
          "https://crashviewer.nhtsa.dot.gov/CrashAPI/analytics/GetInjurySeverityCounts?fromCaseYear=2020&toCaseYear=2022&state=24&format=json",
          "https://data.humdata.org/api/3/action/package_show?id=global-wfp-food-prices",
          "https://data.cms.gov/data-api/v1/dataset?keyword=enrollment&size=3"]


def probe_urls():
    for u in PROBES:
        try:
            raw = fetch(u, headers={"User-Agent": "Open Data Company sahiljangra12@users.noreply.github.com"} if "sec.gov" in u else None, tries=1, timeout=60)
            t = raw[:200000].decode("utf-8", "replace")
            if "api.us.socrata.com" in u:
                t = str([(r["resource"]["name"][:60], r["resource"]["id"], r["resource"].get("columns_field_name", [])[:12]) for r in json.loads(raw)["results"]])
            elif "baltimorecity" in u:
                t = str([(f["properties"].get("title", "")[:50], f["properties"].get("url", "")[:140]) for f in json.loads(raw).get("features", [])])
            elif "humdata" in u:
                t = str([(r.get("name", "")[:50], r.get("size"), r.get("url", "")[:120]) for r in json.loads(raw)["result"]["resources"]])
            print(f"URL ok   {len(raw)} bytes {u[:90]}\n         {' '.join(t.split())[:700]}")
        except Exception as e:
            print(f"URL FAIL {u[:90]}: {str(e)[:80]}")


BUILDERS = [(lambda s=s: wb_set(s[0], s[1], s[2], s[3], s[4], s[5], **s[6])) for s in WB_SETS] + [(lambda s=s: owid_charts(*s)) for s in OWID_SETS] + [
    imf, un_population, undp, who, pwt, us_monthly, us_quarterly, us_daily, us_debt, us_climate, wikipedia, research, gbif, github_activity,
    federal_register, fda, clinical_trials, fema, fdic, flu, chicago, nyc, us_spending, nih, eurostat, world_monthly, usgs_water, cdc_overdose, maryland, uk, climate_trace, hmda, cdc_places, comtrade,
    eia_grid, us_lawmaking, census_states, us_crops, us_elections, us_crime, us_colleges, us_ev_charging, foods, hud_rents, us_air_quality, birds, us_courts,
]
NAMES = [s[0] for s in WB_SETS] + [s[0] for s in OWID_SETS] + ["imf", "un_population", "undp", "who", "pwt", "us_monthly", "us_quarterly", "us_daily", "us_debt", "us_climate", "wikipedia", "research", "gbif",
                                    "github_activity", "federal_register", "fda", "clinical_trials", "fema", "fdic", "flu", "chicago", "nyc", "us_spending", "nih", "eurostat", "world_monthly", "usgs_water", "cdc_overdose", "maryland", "uk", "climate_trace", "hmda", "cdc_places", "comtrade",
                                    "eia_grid", "us_lawmaking", "census_states", "us_crops", "us_elections", "us_crime", "us_colleges", "us_ev_charging", "foods", "hud_rents", "us_air_quality", "birds", "us_courts"]

import sources_world                                        # noqa: E402  (needs everything above)
BUILDERS += sources_world.BUILDERS
NAMES += sources_world.NAMES
