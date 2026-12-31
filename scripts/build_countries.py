"""Write one page for every country, and the page that lists them:

  docs/countries.html          every country, by region, with a search box
  docs/country/<name>.html     key figures, what stands out, six charts and a table per topic for one country

Everything is worked out from the CSV files already in docs/data/sets, so the pages read without JavaScript, search engines can
find them, and they follow the data each day. A page is only rewritten when its figures change. Run after build_datasets.py and
before build_site.py, which lists these pages in the sitemap.
"""
import csv, json, re, sys, unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_site as site

DOCS, e = site.DOCS, site.e
SAME = {"OWID_KOS": "XKX", "OWID_WRL": "WLD"}
NAMES = {"COG": "Republic of the Congo", "COD": "Democratic Republic of the Congo", "FSM": "Micronesia", "TLS": "Timor-Leste", "XKX": "Kosovo", "MAF": "Saint Martin (French part)", "PRI": "Puerto Rico",
         "VIR": "US Virgin Islands", "SXM": "Sint Maarten", "CIV": "Côte d'Ivoire", "CPV": "Cape Verde"}
THE = {"USA", "GBR", "NLD", "PHL", "BHS", "GMB", "MDV", "COG", "COD", "CAF", "DOM", "ARE", "COM", "MHL", "SLB", "SYC", "CYM", "FRO", "VIR", "VGB", "TCA", "MNP", "CHI", "CZE", "IMN"} - {"CZE"}
EXTRA = {"TWN": dict(name="Taiwan", region="East Asia & Pacific", income="")}          # not in the World Bank's list, but in most of the data
REGION = {"Middle East, North Africa, Afghanistan & Pakistan": "Middle East and North Africa, with Afghanistan and Pakistan"}

# topic -> (dataset, variable, what to call it, how to write it, kind). Kind "size" is a total, where big countries lead: it only stands out when it is near the top.
T = {
    "People": [("un-population", "population", "Population", "people", "size"), ("un-population", "median_age", "Median age", "years", ""), ("un-population", "population_growth_rate", "Population growth", "% a year", ""),
               ("un-population", "population_density", "People per square kilometre", "", ""), ("un-population", "total_fertility_rate", "Births per woman", "", ""), ("un-population", "net_migration_rate", "Net migration per 1,000 people", "", ""),
               ("world-bank-development", "urban_population_share", "People living in towns and cities", "%", ""), ("migrants", "immigrants_share_of_population", "People born abroad", "%", ""),
               ("human-development-index", "human_development_index", "Human Development Index, 0 to 1", "index", ""), ("wellbeing-and-schooling", "life_satisfaction", "Happiness score, 0 to 10", "", ""),
               ("trust", "trust_in_others", "People who say most people can be trusted", "%", "")],
    "Economy": [("world-bank-development", "gdp_current_usd", "Size of the economy (GDP)", "US$", "size"), ("world-bank-development", "gdp_per_capita", "GDP per person", "US$", ""), ("world-bank-development", "gdp_per_capita_ppp", "GDP per person, adjusted for prices", "int. $", ""),
                ("world-bank-development", "gdp_growth", "Economic growth", "% a year", ""), ("world-bank-development", "inflation", "Inflation", "% a year", ""), ("world-bank-development", "unemployment", "Unemployment", "%", ""),
                ("imf-world-economic-outlook", "government_debt", "Government debt, share of GDP (IMF)", "%", ""), ("debt-and-aid", "foreign_debt", "Foreign debt", "US$", "size"), ("world-bank-development", "exports_share_gdp", "Exports, share of GDP", "%", ""),
                ("trade-and-finance", "personal_remittances_received", "Money sent home by people abroad, share of GDP", "%", ""), ("tax-and-public-spending", "tax_share_of_gdp", "Tax collected, share of GDP", "%", ""),
                ("poverty-and-inequality", "poverty_headcount_ratio_at_usd_4_20_a_day_2021_ppp", "People living on less than $4.20 a day", "%", ""), ("world-bank-development", "gini_index", "Inequality (Gini, 0 to 100; some countries measure income, others spending)", "", ""),
                ("tourism", "tourist_arrivals", "Tourists arriving from abroad", "", "size"), ("big-mac-index", "big_mac_price", "Price of a Big Mac", "US$ small", "")],
    "Health": [("un-population", "life_expectancy", "Life expectancy", "years", ""), ("un-population", "under_5_mortality_rate", "Children who die before age five, per 1,000 births", "", ""), ("world-bank-development", "maternal_mortality", "Deaths in childbirth, per 100,000 births", "", ""),
               ("who-health-observatory", "adults_with_obesity", "Adults with obesity", "%", ""), ("who-health-observatory", "adults_using_tobacco", "Adults who use tobacco", "%", ""), ("who-health-observatory", "alcohol_per_adult", "Alcohol per adult", "litres a year", ""),
               ("who-health-observatory", "medical_doctors", "Doctors per 10,000 people", "", ""), ("world-bank-development", "health_spending_share_gdp", "Health spending, share of GDP", "%", ""), ("child-vaccination", "vaccinated_measles_first_dose", "Children vaccinated against measles", "%", ""),
               ("infectious-diseases", "tuberculosis_new_cases_rate", "New tuberculosis cases, per 100,000 people", "", ""), ("world-bank-development", "basic_sanitation_access", "People with basic sanitation", "%", ""), ("hunger", "undernourished_share", "People who are undernourished", "%", ""),
               ("covid-19", "covid_deaths_per_million", None, "", "")],
    "Education and technology": [("human-development-index", "mean_years_of_schooling", "Years of school adults have had", "years", ""), ("world-bank-development", "adult_literacy", "Adults who can read and write", "%", ""), ("world-bank-development", "tertiary_enrollment", "University and college enrolment (gross)", "%", ""),
                                 ("school-test-scores", "pisa_maths_score", "PISA maths score at age 15", "", ""), ("world-bank-development", "internet_users", "People using the internet", "%", ""), ("technology-and-transport", "fixed_broadband_subscriptions", "Fixed broadband lines per 100 people", "", ""),
                                 ("world-bank-development", "research_spending_share_gdp", "Research spending, share of GDP", "%", ""), ("technology-and-transport", "scientific_and_technical_journal_articles", "Scientific papers in the year", "", "size")],
    "Climate and environment": [("co2-and-greenhouse-gases", "co2", "CO₂ emissions", "million tonnes", "size"), ("co2-and-greenhouse-gases", "co2_per_capita", "CO₂ emissions per person", "tonnes", ""), ("co2-and-greenhouse-gases", "ghg_per_capita", "All greenhouse gases per person", "tonnes", ""),
                                ("weather-by-country", "average_temperature", "Average temperature", "°C", ""), ("weather-by-country", "temperature_anomaly", "Temperature against the 1991 to 2020 average", "°C signed", ""), ("weather-by-country", "precipitation", "Rain and snow in the year", "mm", ""),
                                ("world-bank-development", "forest_area_share", "Land covered by forest", "%", ""), ("world-bank-development", "pm25_air_pollution", "Fine particle air pollution (PM2.5)", "µg per m³", ""), ("environment-indicators", "terrestrial_protected_areas", "Land that is protected", "%", ""),
                                ("wildfires", "share_of_land_burnt", "Land burnt by wildfires so far in the latest year", "%", "")],
    "Energy": [("energy", "energy_per_capita", "Energy used per person", "kWh", ""), ("energy", "electricity_demand_per_capita", "Electricity used per person", "kWh", ""), ("energy", "renewables_share_elec", "Electricity from renewables", "%", ""), ("energy", "fossil_share_elec", "Electricity from fossil fuels", "%", ""),
               ("energy", "nuclear_share_elec", "Electricity from nuclear", "%", ""), ("energy", "solar_share_elec", "Electricity from solar", "%", ""), ("renewable-capacity", "solar_capacity", "Solar power installed", "GW", "size"), ("world-bank-development", "electricity_access", "People with electricity", "%", ""),
               ("electric-cars", "electric_share_of_new_cars", "New cars that are electric", "%", "")],
    "Food and farming": [("food-supply", "daily_calorie_supply_per_person", "Calories available per person per day", "", ""), ("food-supply", "meat_supply_per_person", "Meat available per person", "kg a year", ""), ("food-and-agriculture", "cereal_yield", "Cereal harvest per hectare", "kg", ""),
                         ("crops", "wheat_production", "Wheat grown", "tonnes", "size"), ("crops", "rice_production", "Rice grown", "tonnes", "size"), ("crops", "maize_production", "Maize grown", "tonnes", "size"), ("crops", "coffee_production", "Coffee grown", "tonnes", "size"),
                         ("livestock-and-pesticides", "milk_production", "Milk produced", "tonnes", "size"), ("world-bank-development", "agricultural_land_share", "Land used for farming", "%", "")],
    "Government and safety": [("democracy-and-rights", "electoral_democracy_index", "Electoral democracy index, 0 to 1 (V-Dem)", "index", ""), ("democracy-and-rights", "corruption_perceptions_index", "Corruption Perceptions Index, 100 is very clean", "", ""),
                              ("world-bank-development", "women_in_parliament", "Women in parliament", "%", ""), ("world-bank-development", "military_spending_share_gdp", "Military spending, share of GDP", "%", ""), ("conflict-and-security", "homicide_rate", "Homicides per 100,000 people", "", ""),
                              ("conflict-and-security", "refugees_hosted", "Refugees hosted", "", "size"), ("natural-disasters", "people_affected_by_all_natural_disasters", "People affected by natural disasters in the year", "", "size")],
}
HEAD = [("un-population", "population"), ("world-bank-development", "gdp_current_usd"), ("world-bank-development", "gdp_per_capita"), ("un-population", "life_expectancy"), ("co2-and-greenhouse-gases", "co2_per_capita"), ("weather-by-country", "average_temperature")]
CHARTS = [("un-population", "population", 1950), ("world-bank-development", "gdp_per_capita", 1960), ("un-population", "life_expectancy", 1950), ("co2-and-greenhouse-gases", "co2_per_capita", 1950), ("weather-by-country", "average_temperature", 1940), ("energy", "renewables_share_elec", 1985)]
T = {t: [m for m in ms if m[2]] for t, ms in T.items()}
M = {(d, v): (label, unit, kind) for ms in T.values() for d, v, label, unit, kind in ms}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace("'", "")).strip("-")


def load():
    """{(dataset, variable): {code: {year: value}}} for every measure above, and the names other sources use for each code."""
    out, names = {k: {} for k in M}, {}
    for d in sorted({d for d, _ in M}):
        cols = [v for dd, v in M if dd == d]
        path = DOCS / "data" / "sets" / f"{d}.csv"
        if not path.exists():
            print("  countries: no file for", d)
            continue
        with open(path, encoding="utf-8") as f:
            r = csv.reader(f)
            h = next(r)
            at = {v: h.index(v) for v in cols if v in h}
            for v in set(cols) - set(at):
                print("  countries: no column", d, v)
            for row in r:
                code = SAME.get(row[0], row[0])
                if d == "co2-and-greenhouse-gases":
                    names[code] = row[1]
                for v, i in at.items():
                    if row[i] != "":
                        out[(d, v)].setdefault(code, {})[int(row[2])] = float(row[i])
    return out, names


def big(x, dollars=False):
    a = abs(x)
    for n, w in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if a >= n:
            y = a / n
            return f"{y:.2f}".rstrip("0").rstrip(".") + f" {w}" if y < 10 else f"{y:.1f} {w}" if y < 100 else f"{y:.0f} {w}"
    if a >= 1000:
        return f"{a:,.0f}"
    if a >= 100:
        return f"{a:.0f}"
    if a >= 10:
        return f"{a:.1f}" if dollars or round(a, 1) % 1 else f"{a:.0f}"
    if a >= 1 or a == 0:
        return f"{a:.2f}".rstrip("0").rstrip(".") if not dollars else f"{a:.2f}"
    return f"{a:.2g}" if a >= 0.001 else "less than 0.001"


def say(x, unit):
    """A figure the way a person would write it."""
    sign = "−" if x < 0 and big(x) not in ("0",) else ""
    if unit in ("US$", "US$ small", "int. $"):
        return f"{sign}${big(x, True)}"
    if unit == "%":
        return f"{sign}{x and abs(x):.1f}%".replace(".0%", "%") if abs(x) >= 0.05 or x == 0 else f"{sign}{abs(x):.2g}%" if abs(x) >= 0.001 else "under 0.001%"
    if unit == "% a year":
        return f"{sign}{abs(x):.1f}% a year"
    if unit == "°C":
        return f"{sign}{abs(x):.1f} °C"
    if unit == "°C signed":
        return f"{'+' if x > 0 else sign}{abs(x):.1f} °C"
    if unit == "years":
        return f"{x:.1f} years"
    if unit == "index":
        return f"{x:.3f}"
    return f"{sign}{big(x)}" + (f" {unit}" if unit and unit != "people" else "")


def nth(n):
    return f"{n:,}" + ("th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def ranks(data, codes):
    """{measure: (newest year, {code: (value, year, rank from the top, rank from the bottom, how many share it)}, how many countries)}. Figures more than six years older than the newest are left out."""
    out = {}
    for k, by in data.items():
        last = {c: max(ys) for c, ys in by.items() if c in codes}
        if not last:
            continue
        top = max(last.values())
        now = {c: (by[c][y], y) for c, y in last.items() if y >= top - 6}
        vals = sorted(v for v, _ in now.values())
        from bisect import bisect_left, bisect_right
        n = len(vals)
        out[k] = (top, {c: (v, y, n - bisect_right(vals, v) + 1, bisect_left(vals, v) + 1, bisect_right(vals, v) - bisect_left(vals, v)) for c, (v, y) in now.items()}, n)
    return out


def spark(ys):
    pts = sorted(ys.items())[-30:]
    if len(pts) < 5:
        return ""
    lo, hi = min(v for _, v in pts), max(v for _, v in pts)
    a, b = pts[0][0], pts[-1][0]
    d = "".join(f"{'M' if i == 0 else 'L'}{(y - a) / (b - a) * 96 + 2:.0f} {26 - (v - lo) / ((hi - lo) or 1) * 22:.0f}" for i, (y, v) in enumerate(pts))
    return f'<svg class="cp-sp" viewBox="0 0 100 30" preserveAspectRatio="none" aria-hidden="true"><path d="{d}"/></svg>'


def ticks(lo, hi):
    from math import floor, log10
    span = (hi - lo) or 1
    step = 10 ** floor(log10(span / 3))
    step = next(step * m for m in (1, 2, 5, 10) if span / (step * m) <= 4)
    t = floor(lo / step) * step
    out = []
    while t <= hi + step * 1e-6:
        if t >= lo - step * 1e-6:
            out.append(round(t, 10))
        t += step
    return out


def chart(k, start, name, code, data):
    label, unit, _ = M[k]
    own = {y: v for y, v in data[k].get(code, {}).items() if y >= start}
    if len(own) < 8:
        return ""
    world = {y: v for y, v in data[k].get("WLD", {}).items() if y >= min(own)} if k[1] != "population" else {}
    a, b = min(own), max(own)
    vals = list(own.values()) + list(world.values())
    lo, hi = min(vals), max(vals)
    if unit != "°C" and k[1] != "life_expectancy":
        lo = min(0, lo)
    pad = (hi - lo) * .06 or 1
    hi += pad
    lo = lo - pad if lo else 0
    W, H, L, R, TOP, B = 520, 270, 6, 6, 12, 26
    X = lambda y: L + (y - a) / ((b - a) or 1) * (W - L - R)
    Y = lambda v: TOP + (hi - v) / (hi - lo) * (H - TOP - B)
    line = lambda s: "".join(f"{'M' if i == 0 else 'L'}{X(y):.0f} {Y(v):.1f}" for i, (y, v) in enumerate(sorted(s.items())))
    short = lambda v: "0" if v == 0 else say(v, {"years": "", "tonnes": "", "people": ""}.get(unit, unit)).replace(" billion", "bn").replace(" million", "m").replace(" trillion", "tn")
    marks = [t for t in ticks(lo, hi) if Y(t) > 22]
    grid = "".join(f'<path class="g" d="M{L} {Y(t):.1f}H{W - R}"/>' for t in marks)
    words = "".join(f'<text class="t" x="{L}" y="{Y(t) - 5:.1f}">{short(t)}</text>' for t in marks)
    y0, y1 = own[a], own[b]
    alt = f"{label} in {name}: {say(y0, unit)} in {a}, {say(y1, unit)} in {b}." + (f" World average in {max(world)}: {say(world[max(world)], unit)}." if world else "")
    key = f'<span class="cp-key"><i></i>{e(name)}' + ('<i class="w"></i>World' if world else "") + "</span>"
    return (f'<figure class="cp-fig"><figcaption><b>{e(label)}</b><span>{say(y0, unit)} in {a}, <strong>{say(y1, unit)}</strong> in {b}</span>{key}</figcaption>'
            f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="{e(alt)}">{grid}' + (f'<path class="w" d="{line(world)}"/>' if len(world) > 1 else "") +
            f'<path class="c" d="{line(own)}"/><circle cx="{X(b):.0f}" cy="{Y(y1):.1f}" r="4.5"/>{words}<text class="t" x="{L}" y="{H - 6}">{a}</text><text class="t e" x="{W - R}" y="{H - 6}">{b}</text></svg>'
            f'<a href="explore.html#d={k[0]}&amp;v={k[1]}&amp;e={code}{",WLD" if world else ""}">Open in the Explorer</a></figure>')


def shape(wm, code):
    """The country with its neighbours, cut from the site's own world map."""
    own = next((c for c in wm["countries"] if c["code"] == code), None)
    if not own:
        return ""
    rings = [[tuple(map(float, p)) for p in re.findall(r"(-?[\d.]+),(-?[\d.]+)", r)] for r in own["d"].split("Z") if r.strip()]
    box = lambda r: (min(x for x, _ in r), min(y for _, y in r), max(x for x, _ in r), max(y for _, y in r))
    area = lambda r: abs(sum(r[i][0] * r[i - 1][1] - r[i - 1][0] * r[i][1] for i in range(len(r)))) / 2
    rings.sort(key=area, reverse=True)
    x0, y0, x1, y1 = box(rings[0])
    for r in rings[1:]:                                     # nearby islands join the frame; far-off ones (French Guiana, Alaska's tail across the date line) do not
        a, b, c, d = box(r)
        near = max(x1 - x0, y1 - y0, 6)
        if area(r) > area(rings[0]) * .02 and a > x0 - near * .8 and c < x1 + near * .8 and b > y0 - near * .8 and d < y1 + near * .8:
            x0, y0, x1, y1 = min(x0, a), min(y0, b), max(x1, c), max(y1, d)
    w, h = x1 - x0, y1 - y0
    side = max(w / 1.25, h, 7) * 1.55
    W, H = side * 1.25, side
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    vx, vy = cx - W / 2, cy - H / 2
    k = 500 / W
    seen = []
    for c in wm["countries"]:
        parts = []
        for r in c["d"].split("Z"):
            p = [tuple(map(float, q)) for q in re.findall(r"(-?[\d.]+),(-?[\d.]+)", r)]
            if len(p) < 3:
                continue
            a, b, cc, d = box(p)
            if cc < vx or a > vx + W or d < vy or b > vy + H or cc - a > 700:
                continue
            parts.append("M" + "L".join(f"{(x - vx) * k:.0f} {(y - vy) * k:.0f}" for x, y in p) + "Z")
        if parts:
            seen.append(f'<path{" class=on" if c["code"] == code else ""} d="{"".join(parts)}"/>')
    seen.sort(key=lambda s: "class=on" in s)
    return f'<svg class="cp-map" viewBox="0 0 500 400" aria-hidden="true">{"".join(seen)}</svg>'


PLAIN = {"Average temperature": "average temperature"}


def standout(code, R):
    """Where this country is near the top or the bottom of the world. Shared places (100% with electricity) do not count."""
    got = []
    for t, ms in T.items():
        for d, v, label, unit, kind in ms:
            r = R.get((d, v))
            if not r or code not in r[1] or r[2] < 50:
                continue
            x, y, up, down, ties = r[1][code]
            if ties > 1 or v in ("temperature_anomaly", "population_growth_rate", "share_of_land_burnt", "gdp_per_capita_ppp", "co2", "gini_index", "agricultural_land_share", "poverty_headcount_ratio_at_usd_4_20_a_day_2021_ppp") or (kind == "size" and up > 5):
                continue
            place, end = (up, "highest") if kind == "size" or up <= down else (down, "lowest")
            got.append((place, 0 if kind != "size" else .5, t, label, say(x, unit), y, end, r[2], d, v))
    got.sort(key=lambda g: (g[0] + g[1], -g[7]))
    out, per = [], {}
    for g in got:
        if per.get(g[2], 0) < 2 and (g[0] <= 25 or len(out) < 3):
            per[g[2]] = per.get(g[2], 0) + 1
            out.append(g)
        if len(out) == 6:
            break
    return out


def link(code, d, v):
    return f"explore.html#d={d}&amp;v={v}&amp;e={code},WLD"


def country(code, c, data, R, wm, near, S):
    name, the = c["name"], ("the " if code in THE else "") + c["name"]
    The = the[0].upper() + the[1:]
    val = lambda k: R.get(k, (0, {}, 0))[1].get(code)
    pop, gdp, life = val(("un-population", "population")), val(("world-bank-development", "gdp_per_capita")), val(("un-population", "life_expectancy"))
    bits = []
    if pop:
        bits.append(f"{The} has {big(pop[0])} people ({pop[1]}, UN projection), the {'smallest' if pop[3] == 1 else (nth(pop[2]) + ' ' if pop[2] > 1 else '') + 'largest'} population of {R[('un-population', 'population')][2]} countries and territories.")
    if life:
        bits.append(f"People live {life[0]:.1f} years on average")
        if gdp:
            bits[-1] += f", and the economy produces {say(gdp[0], 'US$')} per person a year ({gdp[1]})"
        bits[-1] += "."
    intro = " ".join(bits) or f"Open figures for {the}, with their sources."
    head = ""
    for k in HEAD:
        x = val(k)
        if x:
            label, unit, _ = M[k]
            head += f'<a class="cp-k" href="{link(code, *k)}"><span>{e(label)}</span><strong>{say(x[0], unit)}</strong><small>{x[1]}, {nth(x[2]) + " " if x[2] > 1 else ""}highest of {R[k][2]}</small>{spark(data[k][code])}</a>'
    st = "".join(f'<li><a href="{link(code, g[8], g[9])}"><strong>{(nth(g[0]) + " ") if g[0] > 1 else ""}{g[6]}</strong><span>{e(g[3])}: {g[4]}</span><small>{g[5]}, of {g[7]} countries with figures</small></a></li>' for g in standout(code, R))
    charts = "".join(chart((d, v), s, name, code, data) for d, v, s in CHARTS)
    tables = ""
    for t, ms in T.items():
        rows = ""
        for d, v, label, unit, kind in ms:
            x = val((d, v))
            if not x:
                continue
            w = data[(d, v)].get("WLD", {})
            wv = say(w[max(w)], unit) if w and kind != "size" and max(w) >= x[1] - 6 else ""
            rows += (f'<tr><th scope="row"><a href="{link(code, d, v)}">{e(label)}</a></th><td class="num"><b>{say(x[0], unit)}</b><small>{x[1]}</small></td><td class="num w">{wv or "–"}</td>'
                     f'<td class="num r">{nth(x[2])}<small>of {R[(d, v)][2]}</small></td><td class="s">{spark(data[(d, v)][code])}</td></tr>')
        if rows:
            tables += (f'<section class="cp-t" id="{slug(t)}"><h3>{t}</h3><div class="tablewrap"><table><thead><tr><th>Measure</th><th class="num">{e(name)}</th><th class="num w">World</th>'
                       f'<th class="num r">Place, highest first</th><th class="s">Trend</th></tr></thead><tbody>{rows}</tbody></table></div></section>')
    others = "".join(f'<a href="country/{s}.html">{e(n)}</a>' for n, s in near)
    inc = f'<span>{e(c["income"])}</span>' if c.get("income") and c["income"] != "Not classified" else ""
    region = REGION.get(c["region"], c["region"].replace("&", "and"))
    q = lambda s: "ask.html?q=" + e(s.replace(" ", "%20").replace("&", "%26"))
    body = f'''<div class="wrap cp" data-code="{code}" data-name="{e(name)}" data-slug="{c["slug"]}">
<div class="cp-top"><div><p class="cp-eye"><a href="countries.html">Countries</a><span>{e(region)}</span>{inc}</p><h1>{e(name)}</h1><p class="lead">{e(intro)}</p>
<div class="cp-acts"><a class="btn solid" href="{q("Tell me about " + the + ": population, economy, health and climate")}">Ask about {e(the)}</a><button class="btn" id="cp-get" type="button">Download every figure (CSV)</button><button class="btn" id="cp-share" type="button">Share</button></div></div>{shape(wm, code)}</div>
<div class="cp-ks">{head}</div>
''' + (f'<section><h2>What stands out</h2><ul class="cp-st">{st}</ul></section>\n' if st else "") + (f'<section><h2>How it has changed</h2><div class="cp-figs">{charts}</div></section>\n' if charts else "") + f'''<section class="cp-tabs"><h2>The figures</h2>{tables}
<p class="note">The newest figure for each measure. Places count countries and territories with a figure from the last six years or so, with the highest value first; first is not always best. "World" is the source's own world figure, where it gives one.</p></section>
<section class="cp-all"><h2>Every figure we hold</h2><p>The newest value of every variable on the site for {e(the)}, with its year and source.</p><button class="btn" id="cp-more" type="button">Show them all</button><div id="cp-list" hidden></div></section>
<section><h2>Others in the region</h2><div class="cp-near">{others}</div></section>
<section><h2>Sources</h2><p class="note">Each figure links to its dataset in the <a href="explore.html">Explorer</a>, where its source and licence are named. UN population figures after 2023 are projections. Main sources: UN World Population Prospects, World Bank, IMF, WHO, UNDP, Our World in Data and Copernicus. Region and income group: World Bank. Map outlines: Natural Earth. Names and borders are those the sources use, not a position on any dispute.</p></section>
</div>'''
    title = f"{name}: population, economy, health, climate and more in figures | Open Data Company"
    desc = (intro[:240].rsplit(".", 1)[0] + ".") if "." in intro[:240] else intro[:200]
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "WebPage", "@id": f"{site.SITE}country/{c['slug']}.html", "name": title, "about": {"@type": "Country" if code not in ("HKG", "MAC") else "Place", "name": name}, "isPartOf": {"@type": "WebSite", "name": "Open Data Company", "url": site.SITE}},
        {"@type": "BreadcrumbList", "itemListElement": [{"@type": "ListItem", "position": 1, "name": "Countries", "item": site.SITE + "countries.html"}, {"@type": "ListItem", "position": 2, "name": name}]}]}
    s = site.page("", title, desc, "countries", body, ("assets/core.js", "assets/country.js"), f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>')
    s = s.replace('<meta charset="utf-8">', '<meta charset="utf-8"><base href="../">', 1)      # the page sits one folder down; everything it links to does not
    return site.stamp(s, f"country/{c['slug']}.html")


def index(C, R, data):
    pop, gdp = R[("un-population", "population")][1], R[("world-bank-development", "gdp_per_capita")][1]
    blocks = ""
    for reg in sorted({c["region"] for c in C.values()}):
        cards = ""
        for code, c in sorted(((k, c) for k, c in C.items() if c["region"] == reg), key=lambda x: x[1]["key"]):
            a, b = pop.get(code), gdp.get(code)
            cards += (f'<a href="country/{c["slug"]}.html" data-q="{e((c["name"] + " " + c.get("wb", "") + " " + code).lower())}"><b>{e(c["name"])}</b><span>{big(a[0]) + " people" if a else ""}</span>'
                      f'<span>{say(b[0], "US$") + " per person" if b else ""}</span></a>')
        blocks += f'<section class="cl"><h2>{e(REGION.get(reg, reg.replace("&", "and")))}</h2><div class="cl-g">{cards}</div></section>'
    body = f'''<div class="wrap cp-index"><div class="xhead"><h1>Countries</h1><p>One page for each of {len(C)} countries and territories: key figures, where it stands in the world, how it has changed and every number we hold, with sources.</p></div>
<div class="dtools" role="search"><input type="search" id="cq" placeholder="Find a country" aria-label="Find a country" autocomplete="off"></div><p class="count" id="cn" aria-live="polite">{len(C)} countries and territories</p>
{blocks}<p class="empty" id="c0" hidden>No country matches. Try fewer letters.</p>
<p class="note">Countries, territories and regions follow the World Bank's list, plus Taiwan. Population is from the UN; GDP per person is from the World Bank, in current US dollars. Names and borders are those used by the sources and are not a position on any dispute.</p></div>'''
    return site.stamp(site.page("countries.html", f"Countries: {len(C)} country profiles in open data | Open Data Company",
                                f"Population, economy, health, climate, energy, food and government figures for {len(C)} countries and territories, with world rankings, charts and sources.", "countries", body, ("assets/core.js", "assets/country.js")), "countries.html")


def main():
    data, names = load()
    C = {k: dict(v, wb=v["name"]) for k, v in json.loads((DOCS / "data" / "countries.json").read_text())["countries"].items() if len(k) == 3}
    C.update({k: dict(v) for k, v in EXTRA.items() if k not in C})
    for k, c in C.items():
        c["name"] = NAMES.get(k) or names.get(k) or c["name"]
        c["slug"], c["key"] = slug(c["name"]), unicodedata.normalize("NFKD", c["name"]).encode("ascii", "ignore").decode()
    assert len({c["slug"] for c in C.values()}) == len(C)
    R = ranks(data, set(C))
    wm = json.loads((DOCS / "data" / "worldmap.json").read_text())
    out = DOCS / "country"
    out.mkdir(exist_ok=True)
    kept = set()
    for code, c in C.items():
        near = sorted(((n["name"], n["slug"]) for k, n in C.items() if n["region"] == c["region"] and k != code), key=lambda x: slug(x[0]))
        page, path = country(code, c, data, R, wm, near, None), out / f"{c['slug']}.html"
        kept.add(path.name)
        strip = lambda s: re.sub(r"\?v=[0-9a-f]+", "", s)              # the version tags are added afterwards by stamp_assets.py
        if not path.exists() or strip(path.read_text(encoding="utf-8")) != page:
            path.write_text(page, encoding="utf-8")
    for f in out.glob("*.html"):
        if f.name not in kept:
            f.unlink()
    (DOCS / "countries.html").write_text(index(C, R, data), encoding="utf-8")
    (DOCS / "data" / "country-pages.json").write_text(json.dumps({k: [c["name"], c["slug"], c.get("wb", "")] for k, c in sorted(C.items())}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(C)} country pages, {sum(f.stat().st_size for f in out.glob('*.html')) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
