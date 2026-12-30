"""Draws the eight topic pictures from the site's own data (docs/img/topic-*.svg), so each one shows something true.
Runs in the daily refresh after the datasets are built; needs nothing installed. The words that describe each picture
are written to docs/data/topic-art.json, which the home page reads."""
import csv
import json
import math
import pathlib

DOCS = pathlib.Path(__file__).resolve().parents[1] / "docs"
W, H = 720, 480
BG = "#07090d"
ART = {}


def read(name):
    with open(DOCS / "data" / "sets" / f"{name}.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def num(v):
    try:
        x = float(v)
        return x if math.isfinite(x) else None
    except (TypeError, ValueError):
        return None


def save(key, caption, alt, body, defs=""):
    (DOCS / "img" / f"topic-{key}.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}"><defs>{defs}</defs><rect width="{W}" height="{H}" fill="{BG}"/>{body}</svg>\n', encoding="utf-8")
    ART[key] = {"caption": caption, "alt": alt}


def path(pts):
    return "M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in pts)


def scale(lo, hi, a, b):
    return lambda v: a + (v - lo) / ((hi - lo) or 1) * (b - a)


def mix(a, b, t):
    h = lambda c: [int(c[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(h(a), h(b)))


def series(rows, col, codes=None):
    out = {}
    for r in rows:
        v = num(r[col])
        if v is not None and (codes is None or r["code"] in codes):
            out.setdefault(r["code"], []).append((int(r["year"]), v))
    return {c: sorted(p) for c, p in out.items()}


def fade(i, colour, top=.42):
    return f'<linearGradient id="{i}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{colour}" stop-opacity="{top}"/><stop offset="1" stop-color="{colour}" stop-opacity="0"/></linearGradient>'


def bundle(S, colour, hero, y, x, faint=.2):
    lines = "".join(f'<path d="{path([(x(a), y(b)) for a, b in p])}"/>' for c, p in S.items() if c != hero and len(p) > 8)
    big = path([(x(a), y(b)) for a, b in S[hero]])
    ex, ey = x(S[hero][-1][0]), y(S[hero][-1][1])
    return (f'<g fill="none" stroke="{colour}" stroke-opacity="{faint}" stroke-width="1">{lines}</g><path d="{big}" fill="none" stroke="{BG}" stroke-width="9"/>'
            f'<path d="{big}" fill="none" stroke="#fff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/><circle cx="{ex:.1f}" cy="{ey:.1f}" r="6" fill="#fff"/>')


def climate():
    by = {}
    for r in read("global-temperature"):
        v = num(r["nasa_anomaly_c"])
        if v is not None:
            by.setdefault(int(r["month"][:4]), []).append(v)
    yrs = [(y, sum(v) / len(v)) for y, v in sorted(by.items()) if len(v) >= 11]
    cold, warm = ["#0a3a75", "#2f74b8", "#8fbfe0", "#dfe9ef"], ["#f3ddd2", "#ee9a76", "#d6402f", "#7d0a17"]
    lo, hi = min(v for _, v in yrs), max(v for _, v in yrs)

    def colour(v):
        ramp, t = (cold, 1 - v / lo) if v < 0 else (warm, v / hi)
        t = max(0, min(.9999, t)) * 3
        return mix(ramp[int(t)], ramp[int(t) + 1], t % 1)
    w = W / len(yrs)
    save("climate", f"World temperature, {yrs[0][0]} to {yrs[-1][0]}", f"One stripe for each year from {yrs[0][0]} to {yrs[-1][0]}, blue for years cooler than the 1951 to 1980 average and red for warmer: the last decades are all red",
         "".join(f'<rect x="{i * w:.2f}" width="{w + .6:.2f}" height="{H}" fill="{colour(v)}"/>' for i, (_, v) in enumerate(yrs)))


def energy():
    rows = [r for r in read("energy") if r["country"] == "World" and int(r["year"]) >= 1990]
    parts = [("hydro_electricity", "#1f5fae"), ("wind_electricity", "#38a3c9"), ("solar_electricity", "#f2b134")]
    data = [(int(r["year"]), [num(r[c]) or 0 for c, _ in parts]) for r in sorted(rows, key=lambda r: r["year"]) if num(r["solar_electricity"]) is not None]
    x, y = scale(data[0][0], data[-1][0], 0, W), scale(0, max(sum(v) for _, v in data), H, 70)
    base, body = [0] * len(data), ""
    for k, (_, colour) in enumerate(parts):
        top = [b + v[k] for b, (_, v) in zip(base, data)]
        up, down = [(x(a), y(t)) for (a, _), t in zip(data, top)], [(x(a), y(b)) for (a, _), b in zip(data, base)][::-1]
        body += f'<path d="{path(up + down)}Z" fill="{colour}" fill-opacity=".88"/><path d="{path(up)}" fill="none" stroke="{BG}" stroke-width="2"/>'
        base = top
    save("energy", f"Hydro, wind and solar power, {data[0][0]} to {data[-1][0]}", f"World electricity from hydropower, wind and solar stacked from {data[0][0]} to {data[-1][0]}: solar, in yellow, grows fastest at the end", body)


def economy(wb, real):
    S = series(wb, "gdp_per_capita_ppp", real | {"WLD"})
    x, y = scale(1990, max(p[-1][0] for p in S.values()), 0, W - 26), scale(math.log(400), math.log(150000), H + 10, 30)
    S = {c: [(a, math.log(b)) for a, b in p if a >= 1990] for c, p in S.items()}
    save("economy", "Income per person, every country since 1990", "One line for each country's income per person since 1990 on a log scale, with the world average in white rising steadily", bundle(S, "#5b9bff", "WLD", y, x, .26))


def health(wb, real):
    S = series(wb, "life_expectancy", real | {"WLD"})
    x, y = scale(1960, max(p[-1][0] for p in S.values()), 0, W - 26), scale(25, 88, H, 20)
    save("health", "Life expectancy, every country since 1960", "One line for each country's life expectancy since 1960, with the world average in white climbing from about 50 to over 70 years", bundle(S, "#35c98f", "WLD", y, x, .26))


def people():
    pick = lambda rows: sorted((int(r["year"]), num(r["population"])) for r in rows if r["code"] in ("WLD", "OWID_WRL") and num(r["population"]))
    past, later = pick(read("un-population")), pick(read("un-population-projections"))
    if not past:
        raise ValueError("no world row")
    later = [past[-1]] + [p for p in later if p[0] > past[-1][0]]
    x, y = scale(past[0][0], later[-1][0], 0, W), scale(0, max(b for _, b in past + later), H, 80)
    bars, step = "", 3
    for a, b in past + later[1:]:
        if a % step:
            continue
        real_ = a <= past[-1][0]
        bars += f'<rect x="{x(a):.1f}" y="{y(b):.1f}" width="{x(past[0][0] + step) - 4:.1f}" height="{H - y(b):.1f}" rx="2" fill="{"#e58bb4" if real_ else "none"}" {"" if real_ else "stroke=\"#e58bb4\" stroke-opacity=\".55\""}/>'
    save("people", f"World population, {past[0][0]} to {later[-1][0]}", f"Bars for world population from {past[0][0]}; filled bars are counted years and outlined bars are United Nations projections to {later[-1][0]}", bars)


def government():
    last = {}
    for r in read("us-national-debt"):
        v = num(r["total_public_debt"])
        if v:
            last[r["date"][:7]] = v
    P = [(int(k[:4]) + (int(k[5:]) - 1) / 12, v) for k, v in sorted(last.items())]
    x, y = scale(P[0][0], P[-1][0], 0, W - 26), scale(0, P[-1][1], H, 80)
    line = [(x(a), y(b)) for a, b in P]
    save("government", f"US national debt since {int(P[0][0])}", f"The US national debt month by month since {int(P[0][0])}, reaching {P[-1][1] / 1e12:.0f} trillion dollars",
         f'<path d="{path(line)}L{line[-1][0]:.1f} {H}L0 {H}Z" fill="url(#g)"/><path d="{path(line)}" fill="none" stroke="#ff9a62" stroke-width="3.2" stroke-linejoin="round"/><circle cx="{line[-1][0]:.1f}" cy="{line[-1][1]:.1f}" r="6" fill="#fff"/>', fade("g", "#ff7a3a", .55))


def science():
    P = [(int(r["date"][:4]), num(r["works"])) for r in read("research-papers-by-year") if num(r["works"])]
    x, y = scale(P[0][0], P[-1][0] + 1, 0, W), scale(0, max(b for _, b in P), H, 80)
    w, body = W / (P[-1][0] + 1 - P[0][0]), ""
    for a, b in P:
        n = int((H - y(b)) // w)
        body += "".join(f'<rect x="{x(a) + 1:.1f}" y="{H - (k + 1) * w + 1:.1f}" width="{w - 2:.1f}" height="{w - 2:.1f}" rx="1.5" fill="{mix("#3b2f8f", "#b9adff", k / 44 if k < 44 else 1)}"/>' for k in range(max(1, n)))
    save("science", f"Research published each year, {P[0][0]} to {P[-1][0]}", f"Columns of small squares for the research works published each year from {P[0][0]} to {P[-1][0]}, rising steeply after 2000", body)


def hazards():
    land = json.loads((DOCS / "data" / "land.json").read_text())
    x, y = scale(-180, 180, 0, W), scale(84, -62, 24, H - 24)
    dots = "".join(f"M{x(land[i]):.1f} {y(land[i + 1]):.1f}h.01" for i in range(0, len(land), 2) if land[i + 1] > -60)
    marks = ""
    for r in sorted(read("earthquakes-past-30-days"), key=lambda r: num(r["magnitude"]) or 0):
        m, lo, la = num(r["magnitude"]), num(r["longitude"]), num(r["latitude"])
        if m and m >= 4 and lo is not None and -60 < la < 82:
            marks += f'<circle cx="{x(lo):.1f}" cy="{y(la):.1f}" r="{1.4 + (m - 4) ** 1.5 * 2.6:.1f}"/>'
    save("hazards", "Earthquakes of magnitude 4 and up, past 30 days", "A world map of dots with a red circle for each earthquake of magnitude 4 or more in the past 30 days, tracing the edges of the tectonic plates",
         f'<path d="{dots}" stroke="#7d8798" stroke-opacity=".5" stroke-width="2.3" stroke-linecap="round" fill="none"/><g fill="#ff5a4d" fill-opacity=".6" stroke="#ffb3a8" stroke-opacity=".7" stroke-width=".6">{marks}</g>')


def main():
    wb = read("world-bank-development")
    real = set(json.loads((DOCS / "data" / "countries.json").read_text())["countries"])
    out = DOCS / "data" / "topic-art.json"
    if out.exists():
        ART.update(json.loads(out.read_text()))
    for name, job in {"climate": climate, "energy": energy, "economy": lambda: economy(wb, real), "health": lambda: health(wb, real), "people": people,
                      "government": government, "science": science, "hazards": hazards}.items():
        try:
            job()
        except Exception as err:   # the last good picture stays in place
            print(f"topic art: {name} kept as it was ({type(err).__name__}: {err})")
    out.write_text(json.dumps(ART, indent=1) + "\n", encoding="utf-8")
    print("topic art:", ", ".join(ART))


if __name__ == "__main__":
    main()
