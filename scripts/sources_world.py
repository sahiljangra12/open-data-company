"""Datasets added on 30 December 2026: prices, power plants, airports, cities, storms, volcanoes, ice, space and prizes.

Same rules as sources.py: each builder returns one spec or a list of them, and a builder that fails keeps the last good copy.
"""
import csv, html, io, re, time
from datetime import date, datetime, timedelta

import sys
src = sys.modules["sources"]
fetch, J, text, slug, num, country_year, series, table = (getattr(src, n) for n in "fetch J text slug num country_year series table".split())
RAW, PD, COUNTRY, THIS_YEAR = src.RAW, src.PD, src.COUNTRY, src.THIS_YEAR
rows_of = lambda url, **kw: list(csv.DictReader(io.StringIO(text(url, **kw))))
M = lambda t, u="", d="": dict(title=t, unit=u, description=d)


# ---------- prices ----------
PINK = [  # (how the World Bank's column starts, our column, our title)
    ("Crude oil, average", "crude_oil", "Crude oil (average of three prices)"), ("Coal, Australian", "coal", "Coal (Australia)"), ("Natural gas, US", "natural_gas_us", "Natural gas in the US"),
    ("Natural gas, Europe", "natural_gas_europe", "Natural gas in Europe"), ("Liquefied natural gas, Japan", "lng_japan", "Liquefied natural gas in Japan"),
    ("Cocoa", "cocoa", "Cocoa"), ("Coffee, Arabica", "coffee_arabica", "Coffee (arabica)"), ("Coffee, Robusta", "coffee_robusta", "Coffee (robusta)"), ("Tea, avg 3 auctions", "tea", "Tea (average of three auctions)"),
    ("Palm oil", "palm_oil", "Palm oil"), ("Soybeans", "soybeans", "Soybeans"), ("Sunflower oil", "sunflower_oil", "Sunflower oil"), ("Maize", "maize", "Maize (corn)"), ("Rice, Thai 5%", "rice", "Rice (Thailand, 5% broken)"),
    ("Wheat, US HRW", "wheat", "Wheat (US hard red winter)"), ("Banana, US", "bananas", "Bananas in the US"), ("Orange", "oranges", "Oranges"), ("Beef", "beef", "Beef"), ("Chicken", "chicken", "Chicken"),
    ("Shrimps, Mexican", "shrimp", "Shrimp"), ("Sugar, world", "sugar", "Sugar (world price)"), ("Cotton, A Index", "cotton", "Cotton"), ("Rubber, RSS3", "rubber", "Rubber"),
    ("Urea", "urea_fertiliser", "Urea fertiliser"), ("DAP", "dap_fertiliser", "DAP fertiliser"), ("Aluminum", "aluminium", "Aluminium"), ("Iron ore", "iron_ore", "Iron ore"), ("Copper", "copper", "Copper"),
    ("Lead", "lead", "Lead"), ("Tin", "tin", "Tin"), ("Nickel", "nickel", "Nickel"), ("Zinc", "zinc", "Zinc"), ("Gold", "gold", "Gold"), ("Platinum", "platinum", "Platinum"), ("Silver", "silver", "Silver")]


def commodities():
    import openpyxl
    page = text("https://www.worldbank.org/en/research/commodity-markets")
    url = re.search(r'https?://[^"\'\s]+CMO-Historical-Data-Monthly\.xlsx', page).group(0)
    ws = openpyxl.load_workbook(io.BytesIO(fetch(url)), read_only=True, data_only=True)["Monthly Prices"]
    grid = [list(r) for r in ws.iter_rows(values_only=True)]
    top = next(i for i, r in enumerate(grid) if any(str(c or "").startswith("Crude oil, average") for c in r))
    head, units = [str(c or "").strip(" *") for c in grid[top]], [str(c or "").strip("() ") for c in grid[top + 1]]
    pick, meta = {}, {}
    for start, col, title in PINK:
        i = next((i for i, h in enumerate(head) if h.startswith(start)), None)
        if i is None:
            print("  commodities: no column", start)
            continue
        u = {"$/bbl": "US$ per barrel", "$/mt": "US$ per tonne", "$/kg": "US$ per kilogram", "$/mmbtu": "US$ per million Btu", "$/troy oz": "US$ per troy ounce", "$/dmtu": "US$ per dry tonne unit"}.get(units[i], units[i])
        pick[i], meta[col] = col, M(f"Price of {title[0].lower() + title[1:] if not title.startswith(('DAP',)) else title}", u, f"World Bank commodity prices: {head[i]}. Monthly average, not adjusted for inflation.")
    cell = {}
    for r in grid[top + 2:]:
        m = re.fullmatch(r"(\d{4})M(\d{2})", str(r[0] or ""))
        if m:
            cell[f"{m.group(1)}-{m.group(2)}-01"] = {c: r[i] for i, c in pick.items() if isinstance(r[i], (int, float))}
    assert len(pick) > 25, f"commodities: {len(pick)} prices"
    return series("commodity-prices-monthly", "Commodity prices: gold, copper, oil, gas, coffee, wheat, fertiliser and more", "What the world pays for raw materials, month by month since 1960: energy, food, farm inputs and metals.",
                  "World", "Economy and development", "World Bank, Commodity Markets (Pink Sheet)", "https://www.worldbank.org/en/research/commodity-markets", "CC BY 4.0", cell, meta, list(pick.values()), "month", 600)


def stocks():
    cols = {"SP500": ("sp500", M("S&P 500 stock index", "index points", "Average of the month's closing prices.")), "Real Price": ("sp500_real", M("S&P 500 stock index, after inflation", "index points in today's dollars")),
            "Dividend": ("sp500_dividend", M("Dividends on the S&P 500, over the past year", "index points")), "Earnings": ("sp500_earnings", M("Company earnings on the S&P 500, over the past year", "index points")),
            "PE10": ("cape_ratio", M("Cyclically adjusted price to earnings ratio (Shiller CAPE)", "ratio", "Price divided by the average of ten years of earnings, after inflation.")),
            "Long Interest Rate": ("us_long_interest_rate", M("US long-term interest rate (10-year government bonds)", "%"))}
    cell = {}
    for r in rows_of(RAW + "datasets/s-and-p-500/main/data/data.csv"):
        cell[r["Date"][:7] + "-01"] = {c: float(r[k]) for k, (c, _) in cols.items() if r.get(k) not in ("", None) and float(r[k]) != 0}
    gold = {}
    for r in rows_of(RAW + "datasets/gold-prices/main/data/annual.csv"):
        gold[r["Date"][:4] + "-01-01"] = dict(gold_price=float(r["Price"]))
    return [series("us-stock-market-monthly", "US stock market since 1871: the S&P 500, dividends, earnings and valuation", "The S&P 500 and the companies that came before it, month by month, with earnings, dividends and the Shiller price to earnings ratio.",
                   "US", "Economy and development", "Robert Shiller, Yale University, via DataHub", "https://datahub.io/core/s-and-p-500", "Compiled by Robert Shiller; shared by DataHub under the PDDL", cell,
                   {c: m for c, m in cols.values()}, [c for c, _ in cols.values()], "month", 1500),
            series("gold-price-yearly", "The price of gold since 1833", "What an ounce of gold cost each year, for almost two centuries.", "World", "Economy and development", "Timothy Green's historical table and the World Bank, via DataHub",
                   "https://datahub.io/core/gold-prices", "PDDL (DataHub); World Bank prices CC BY 4.0", gold, dict(gold_price=M("Gold price, average of the year", "US$ per troy ounce", "Not adjusted for inflation.")), ["gold_price"], "year", 150)]


def big_mac():
    cell, names = {}, {}
    for r in rows_of(RAW + "TheEconomist/big-mac-data/master/output-data/big-mac-full-index.csv"):      # in date order, so the last survey of a year is the one kept
        k = (r["iso_a3"], int(r["date"][:4]))
        if len(k[0]) != 3 or k[0] == "EUZ":
            continue
        names[k[0]] = r["name"]
        cell[k] = dict(big_mac_price=r["dollar_price"], big_mac_local_price=r["local_price"], currency_value_vs_dollar=float(r["USD_raw"]) * 100 if r["USD_raw"] else "",
                       currency_value_vs_dollar_adjusted=float(r["USD_adjusted"]) * 100 if r["USD_adjusted"] else "")
    d = "The Economist's Big Mac index, last survey of the year."
    return country_year("big-mac-index", "The Big Mac index: is a currency cheap or dear?", "What a Big Mac costs in each country, and how far that suggests its currency is from its fair value against the dollar.",
                        "Economy and development", "The Economist", "https://github.com/TheEconomist/big-mac-data", "CC BY 4.0", cell, names,
                        dict(big_mac_price=M("Price of a Big Mac in dollars", "US$", d), big_mac_local_price=M("Price of a Big Mac in local money", "local currency", d),
                             currency_value_vs_dollar=M("How far the currency is above or below its Big Mac value against the dollar", "%", d + " Negative means the currency looks cheap."),
                             currency_value_vs_dollar_adjusted=M("The same, adjusted for income per person", "%", d)),
                        ["big_mac_price", "big_mac_local_price", "currency_value_vs_dollar", "currency_value_vs_dollar_adjusted"])


# ---------- lists of places ----------
def power_plants():
    rows = []
    for r in rows_of(RAW + "wri/global-power-plant-database/master/output_database/global_power_plant_database.csv"):
        mw = float(r["capacity_mw"] or 0)
        if mw >= 25:
            y = r["commissioning_year"].split(".")[0]
            rows.append([r["gppd_idnr"], r["name"], r["country_long"], r["primary_fuel"], num(mw), y if y.isdigit() else "", r["owner"][:60], num(r["latitude"]), num(r["longitude"]), 2021])
    rows.sort(key=lambda r: -float(r[4]))
    return table("power-plants", "The world's power plants: where they are, their size and fuel", "Every power plant of 25 megawatts or more in an open global list, with its fuel, size, owner and place. The list was last updated in 2021 and is no longer maintained.",
                 "World", "Energy", "World Resources Institute, Global Power Plant Database", "https://datasets.wri.org/dataset/globalpowerplantdatabase", "CC BY 4.0", ["id"], "list_year", "year", None,
                 ["id", "plant", "country", "fuel", "capacity_mw", "opened", "owner", "latitude", "longitude", "list_year"], rows,
                 dict(plant=M("Power plant"), country=M("Country"), fuel=M("Main fuel"), capacity_mw=M("Capacity", "megawatts"), opened=M("Year opened", "year"), owner=M("Owner"),
                      latitude=M("Latitude", "degrees"), longitude=M("Longitude", "degrees")), min_rows=8000)


def airports():
    land = {r["code"]: r["name"] for r in rows_of(RAW + "davidmegginson/ourairports-data/main/countries.csv")}
    rows = [[r["ident"], r["name"], r["iata_code"], r["municipality"], land.get(r["iso_country"], r["iso_country"]), {"large_airport": "Large", "medium_airport": "Medium", "small_airport": "Small"}.get(r["type"], "Other"),
             num(r["elevation_ft"]), num(r["latitude_deg"]), num(r["longitude_deg"]), THIS_YEAR]
            for r in rows_of(RAW + "davidmegginson/ourairports-data/main/airports.csv") if r["scheduled_service"] in ("yes", "1") and r["type"] != "closed"]
    return table("airports", "Airports with scheduled flights", "Every airport in the world with scheduled passenger flights: code, city, country, size, height and position.",
                 "World", "Science and technology", "OurAirports", "https://ourairports.com/data/", "Public domain", ["id"], "list_year", "year", None,
                 ["id", "airport", "iata_code", "city", "country", "size", "elevation_ft", "latitude", "longitude", "list_year"], rows,
                 dict(airport=M("Airport"), iata_code=M("Airport code (IATA)"), city=M("City"), country=M("Country"), size=M("Size"), elevation_ft=M("Height above sea level", "feet"),
                      latitude=M("Latitude", "degrees"), longitude=M("Longitude", "degrees")), min_rows=2500)


def cities():
    best = {}
    for r in rows_of(RAW + "datasets/population-city/main/data/unsd-citypopulation-year-both.csv"):
        if r["Sex"] != "Both Sexes" or not r["Value"] or not r["Year"].isdigit():
            continue
        k = (r["Country or Area"], r["City"], r["City type"])
        if k not in best or int(r["Year"]) > best[k][0]:
            best[k] = (int(r["Year"]), float(r["Value"]), r["Record Type"].split(" - ")[0])
    tidy = lambda n: re.sub(r"[^\W\d_]+", lambda m: m.group(0).capitalize(), n) if n.isupper() else n
    rows = sorted(([c, tidy(n), t, int(v), y, how] for (c, n, t), (y, v, how) in best.items() if v >= 100000), key=lambda r: -r[3])
    rows = [[i + 1] + r for i, r in enumerate(rows)]
    return table("city-populations", "Cities of more than 100,000 people", "The latest population each country has reported to the United Nations for its cities. City proper and wider urban area are separate lines, and the years differ, so compare with care.",
                 "World", "People and society", "United Nations Statistics Division, Demographic Yearbook, via DataHub", "https://data.un.org", "UN data: free to copy and share, citing UN data", ["id"], "year", "year", None,
                 ["id", "country", "city", "measured_as", "population", "year", "kind_of_figure"], rows,
                 dict(country=M("Country"), city=M("City"), measured_as=M("City proper or urban area"), population=M("Population", "people"), kind_of_figure=M("Census or estimate")), min_rows=2000)


# ---------- the planet ----------
def sea_and_ice():
    cell = {}
    for r in rows_of(RAW + "datasets/sea-level-rise/main/data/epa-sea-level.csv"):
        c = cell.setdefault(r["Year"][:4] + "-01-01", {})
        for k, col in (("CSIRO Adjusted Sea Level", "sea_level_tide_gauges"), ("NOAA Adjusted Sea Level", "sea_level_satellites")):
            if r[k]:
                c[col] = float(r[k]) * 2.54
    for r in rows_of(RAW + "datasets/glacier-mass-balance/main/data/glaciers.csv"):
        cell.setdefault(r["Year"][:4] + "-01-01", {})["glacier_mass_change"] = float(r["Mean cumulative mass balance"])
    return series("sea-level-and-glaciers", "Sea level and glaciers since 1880", "How much the sea has risen since 1880, from tide gauges and then satellites, and how much ice the world's reference glaciers have lost.",
                  "World", "Climate and environment", "CSIRO, NOAA and US EPA for sea level; World Glacier Monitoring Service for glaciers, via DataHub", "https://datahub.io/core/sea-level-rise", "Free reuse with the source named (PDDL, DataHub)", cell,
                  dict(sea_level_tide_gauges=M("Sea level rise since 1880, tide gauges", "centimetres"), sea_level_satellites=M("Sea level rise since 1880, satellites", "centimetres"),
                       glacier_mass_change=M("Change in the ice of reference glaciers since 1956", "metres of water equivalent", "Average over about 40 to 60 glaciers. Negative means ice lost.")),
                  ["sea_level_tide_gauges", "sea_level_satellites", "glacier_mass_change"], "year", 100)


def sea_ice():
    days = {}
    for half, col in (("north", "arctic_sea_ice"), ("south", "antarctic_sea_ice")):
        base = f"https://noaadata.apps.nsidc.org/NOAA/G02135/{half}/daily/data/"
        names = re.findall(rf'{half[0].upper()}_seaice_extent_daily_v[\d.]+\.csv', text(base))
        for r in list(csv.reader(io.StringIO(text(base + sorted(names)[-1]))))[2:]:
            if len(r) > 3 and r[0].strip().isdigit() and float(r[3]) > 0:
                days.setdefault(f"{int(r[0])}-{int(r[1]):02d}-01", {}).setdefault(col, []).append(float(r[3]))
    cell = {m: {c: sum(v) / len(v) for c, v in d.items() if len(v) >= 10} for m, d in days.items()}      # every other day before 1987
    return series("sea-ice-monthly", "Sea ice in the Arctic and the Antarctic", "The area of ocean with sea ice, averaged over each month, watched by satellite since 1978.", "World", "Climate and environment",
                  "National Snow and Ice Data Center (NOAA)", "https://nsidc.org/data/seaice_index", "Free use with the source named (NSIDC)", cell,
                  dict(arctic_sea_ice=M("Arctic sea ice extent", "million square kilometres"), antarctic_sea_ice=M("Antarctic sea ice extent", "million square kilometres")), ["arctic_sea_ice", "antarctic_sea_ice"], "month", 400)


def el_nino():
    mid = {s: i + 1 for i, s in enumerate("DJF JFM FMA MAM AMJ MJJ JJA JAS ASO SON OND NDJ".split())}
    cell = {}
    for line in text("https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt").splitlines()[1:]:
        p = line.split()
        if len(p) == 4 and p[0] in mid:
            cell[f"{p[1]}-{mid[p[0]]:02d}-01"] = dict(nino_index=float(p[3]), nino_sea_temperature=float(p[2]))
    for r in J("https://services.swpc.noaa.gov/json/solar-cycle/observed-solar-cycle-indices.json"):
        if r.get("ssn") is not None and r["ssn"] >= 0:
            cell.setdefault(r["time-tag"] + "-01", {})["sunspot_number"] = r["ssn"]
    return series("el-nino-and-sunspots-monthly", "El Niño, La Niña and sunspots", "Two natural rhythms, month by month: the warming and cooling of the tropical Pacific, and the activity of the sun.", "World", "Climate and environment",
                  "NOAA Climate Prediction Center and NOAA Space Weather Prediction Center", "https://www.cpc.ncep.noaa.gov/data/indices/", PD, {k: v for k, v in cell.items() if k >= "1850"},
                  dict(nino_index=M("El Niño index (ONI)", "°C from average", "Three-month average centred on the month. At or above 0.5 for five seasons is El Niño, at or below -0.5 is La Niña."),
                       nino_sea_temperature=M("Sea temperature in the central tropical Pacific (Niño 3.4)", "°C"), sunspot_number=M("Sunspot number", "sunspots")), ["nino_index", "nino_sea_temperature", "sunspot_number"], "month", 800)


def hurricanes():
    base = "https://www.nhc.noaa.gov/data/hurdat/"
    names = re.findall(r'hurdat2-1851-(\d{4})-(\w+)\.txt', text(base))
    y, stamp = max(names, key=lambda n: (n[0], n[1][-2:], n[1][:4]))
    storms, now = [], None
    for line in text(f"{base}hurdat2-1851-{y}-{stamp}.txt").splitlines():
        p = [x.strip() for x in line.split(",")]
        if re.fullmatch(r"AL\d{6}", p[0]):
            now = dict(id=p[0], name=p[1].title(), start=None, wind=0, pressure=None, landfall=0, kinds=set())
            storms.append(now)
        elif now and len(p) > 7:
            now["start"] = now["start"] or f"{p[0][:4]}-{p[0][4:6]}-{p[0][6:]}"
            now["wind"] = max(now["wind"], int(p[6]))
            now["kinds"].add(p[3])
            if int(p[7]) > 0:
                now["pressure"] = min(now["pressure"] or 9999, int(p[7]))
            now["landfall"] |= p[2] == "L"
    cat = lambda k: 0 if k < 64 else 1 if k < 83 else 2 if k < 96 else 3 if k < 113 else 4 if k < 137 else 5
    rows, cell = [], {f"{t}-01-01": dict(tropical_storms=0, hurricanes=0, major_hurricanes=0, hurricane_landfalls=0) for t in range(1851, int(y) + 1)}
    for s in storms:
        if not s["start"] or not s["kinds"] & {"TS", "HU", "SS"}:
            continue
        rows.append([s["id"], s["start"], "Unnamed" if s["name"] == "Unnamed" else s["name"], cat(s["wind"]), round(s["wind"] * 1.15078), s["pressure"] or "", "yes" if s["landfall"] else "no"])
        c = cell[f"{s['id'][4:]}-01-01"]
        c["tropical_storms"] += 1
        c["hurricanes"] += s["wind"] >= 64
        c["major_hurricanes"] += s["wind"] >= 96
        c["hurricane_landfalls"] += bool(s["wind"] >= 64 and s["landfall"])
    who = ("NOAA National Hurricane Center, HURDAT2", "https://www.nhc.noaa.gov/data/#hurdat", PD)
    note = "Storms far out at sea were often missed before satellites, so early counts are too low."
    return [series("atlantic-hurricanes-by-year", "Atlantic hurricanes and tropical storms by year", "How many storms formed in the Atlantic each year since 1851, and how many became hurricanes. " + note, "World", "Natural hazards", *who, cell,
                   dict(tropical_storms=M("Atlantic tropical storms and hurricanes", "storms", note), hurricanes=M("Atlantic hurricanes", "hurricanes", note), major_hurricanes=M("Major Atlantic hurricanes (category 3 to 5)", "hurricanes", note),
                        hurricane_landfalls=M("Atlantic hurricanes that reached land", "hurricanes", "Storms that reached hurricane strength at some point and have a landfall recorded in HURDAT2. " + note)),
                   ["tropical_storms", "hurricanes", "major_hurricanes", "hurricane_landfalls"], "year", 150),
            table("atlantic-hurricanes-list", "Every Atlantic hurricane and tropical storm since 1851", "One line for each storm: when it formed, how strong it got and whether a landfall was recorded.", "World", "Natural hazards", *who, ["id"], "formed", "date", None,
                  ["id", "formed", "storm", "category", "top_wind_mph", "lowest_pressure", "landfall"], rows,
                  dict(storm=M("Storm"), category=M("Strongest category (0 is a tropical storm)", "category"), top_wind_mph=M("Strongest wind", "miles per hour"), lowest_pressure=M("Lowest pressure", "millibars"), landfall=M("Landfall recorded")), min_rows=1500)]


def hazel(kind):
    out, page, pages = [], 1, 1
    while page <= pages:
        j = J(f"https://www.ngdc.noaa.gov/hazel/hazard-service/api/v1/{kind}?page={page}&itemsPerPage=200")
        pages = int(j["totalPages"])
        out += j["items"]
        page += 1
        time.sleep(0.3)
    return out


def volcanoes_and_tsunamis():
    land = lambda n: {"USA": "United States", "UK": "United Kingdom", "UK TERRITORY": "United Kingdom territory"}.get(n, n.title())
    got = lambda r, *ks: next((r[k] for k in ks if r.get(k) is not None), "")
    who = ("NOAA National Centers for Environmental Information, Hazard Service", "https://www.ngdc.noaa.gov/hazard/", PD)
    v = [[r["id"], r["year"], got(r, "name"), land(got(r, "country")), got(r, "vei"), got(r, "deathsTotal", "deaths"), num(got(r, "latitude")), num(got(r, "longitude")), got(r, "elevation"), got(r, "morphology")] for r in hazel("volcanoes") if r.get("year") is not None and r["year"] >= 1500]
    t = [[r["id"], r["year"], land(got(r, "country")), got(r, "locationName").title()[:80], num(got(r, "maxWaterHeight")), num(got(r, "eqMagnitude")), got(r, "deathsTotal", "deaths"), num(got(r, "latitude")), num(got(r, "longitude"))]
         for r in hazel("tsunamis/events") if r.get("year") is not None and r["year"] >= 1500 and (r.get("eventValidity") or 0) >= 3]
    pos = dict(latitude=M("Latitude", "degrees"), longitude=M("Longitude", "degrees"))
    return [table("volcanic-eruptions-list", "Significant volcanic eruptions since 1500", "Eruptions that killed people, did serious damage, were very large or caused a tsunami.", "World", "Natural hazards", *who, ["id"], "year", "year", None,
                  ["id", "year", "volcano", "country", "explosivity", "deaths", "latitude", "longitude", "elevation_m", "kind_of_volcano"], v,
                  dict(volcano=M("Volcano"), country=M("Country"), explosivity=M("Volcanic explosivity index", "0 to 8"), deaths=M("Deaths, including from tsunamis it caused", "people"), elevation_m=M("Height of the volcano", "metres"), kind_of_volcano=M("Kind of volcano"), **pos), min_rows=300),
            table("tsunamis-list", "Tsunamis since 1500", "Tsunamis that NOAA rates as probable or certain: where they started, how high the water reached and how many people died.", "World", "Natural hazards", *who, ["id"], "year", "year", None,
                  ["id", "year", "country", "place", "highest_water_m", "earthquake_magnitude", "deaths", "latitude", "longitude"], t,
                  dict(country=M("Country"), place=M("Where it started"), highest_water_m=M("Highest water", "metres"), earthquake_magnitude=M("Size of the earthquake that caused it", "magnitude"), deaths=M("Deaths, including from the earthquake", "people"), **pos), min_rows=600)]


# ---------- space ----------
def exoplanets():
    q = "select+pl_name,hostname,discoverymethod,disc_year,disc_facility,pl_orbper,pl_rade,pl_bmasse,pl_eqt,sy_dist+from+pscomppars"
    rows, cell = [], {}
    for r in rows_of(f"https://exoplanetarchive.ipac.caltech.edu/TAP/sync?query={q}&format=csv"):
        rows.append([r["pl_name"], int(r["disc_year"]), r["hostname"], r["discoverymethod"], r["disc_facility"], num(r["pl_orbper"]), num(r["pl_rade"]), num(r["pl_bmasse"]), num(r["pl_eqt"]), num(float(r["sy_dist"]) * 3.26156) if r["sy_dist"] else ""])
        c = cell.setdefault(f"{r['disc_year']}-01-01", dict(planets_found=0, planets_found_by_transit=0))
        c["planets_found"] += 1
        c["planets_found_by_transit"] += r["discoverymethod"] == "Transit"
    for y in range(int(min(cell)[:4]), THIS_YEAR + 1):
        cell.setdefault(f"{y}-01-01", dict(planets_found=0, planets_found_by_transit=0))
    rows.sort(key=lambda r: (-r[1], r[0]))
    who = ("NASA Exoplanet Archive, Caltech/IPAC", "https://exoplanetarchive.ipac.caltech.edu", PD)
    by = series("exoplanets-by-year", "Planets found around other stars, by year", "How many planets beyond our solar system were confirmed from discoveries in each year.", "World", "Science and technology", *who, cell,
                dict(planets_found=M("Planets found around other stars", "planets"), planets_found_by_transit=M("Planets found by watching a star dim (transits)", "planets")), ["planets_found", "planets_found_by_transit"], "year", 25)
    by["partial"] = True
    return [by, table("exoplanets-list", "Every confirmed planet around another star", "One line for each planet: its star, how and when it was found, its size, year length, temperature and distance from us.", "World", "Science and technology", *who, ["planet"], "found", "year", None,
                      ["planet", "found", "star", "how_found", "found_by", "days_in_its_year", "radius_earths", "mass_earths", "temperature_k", "distance_light_years"], rows,
                      dict(star=M("Star"), how_found=M("How it was found"), found_by=M("Found by"), days_in_its_year=M("Length of its year", "days"), radius_earths=M("Radius", "times Earth"), mass_earths=M("Mass (some are lower limits or estimates)", "times Earth"),
                           temperature_k=M("Estimated temperature", "kelvin"), distance_light_years=M("Distance from us", "light years")), min_rows=4000)]


def asteroids():
    today = date.today()
    j = J(f"https://ssd-api.jpl.nasa.gov/cad.api?dist-max=0.05&date-min={today - timedelta(60)}&date-max={today + timedelta(120)}&fullname=true&diameter=true")
    f = {n: i for i, n in enumerate(j["fields"])}
    rows = []
    for r in j["data"]:
        h, d = r[f["h"]], r[f["diameter"]]
        size = float(d) * 1000 if d else 1329 / 0.14 ** 0.5 * 10 ** (-float(h) / 5) * 1000 if h else None          # the usual assumption when size is not measured: it reflects 14% of sunlight
        when = datetime.strptime(r[f["cd"]], "%Y-%b-%d %H:%M").strftime("%Y-%m-%d")
        rows.append([f"{r[f['des']]} {when}", when, r[f["fullname"]].strip(), num(float(r[f["dist"]]) * 389.17, 4), num(float(r[f["dist"]]) * 149597870.7, 4), num(float(r[f["v_rel"]]) * 3600, 4), num(size, 2) if size else ""])
    return table("asteroids-passing-earth", "Asteroids passing Earth: the last 60 days and the next 120", "Known asteroids and comets coming within 7.5 million kilometres of Earth, with how close, how fast and roughly how big.", "World", "Science and technology",
                 "NASA Jet Propulsion Laboratory, Center for Near Earth Object Studies", "https://cneos.jpl.nasa.gov/ca/", PD, ["id"], "date", "date", None,
                 ["id", "date", "asteroid", "distance_moons", "distance_km", "speed_km_per_hour", "size_m"], rows,
                 dict(asteroid=M("Asteroid"), distance_moons=M("Closest distance", "times the distance to the Moon"), distance_km=M("Closest distance", "kilometres"), speed_km_per_hour=M("Speed", "kilometres per hour"),
                      size_m=M("Rough size across", "metres", "Measured where known, otherwise worked out from brightness, which can be off by a factor of two.")), min_rows=20)


# ---------- people ----------
def nobel():
    rows, at, total = [], 0, 1
    while at < total:
        j = J(f"https://api.nobelprize.org/2.1/laureates?limit=200&offset={at}")
        total = int(j["meta"]["count"])
        for p in j["laureates"]:
            en = lambda x: html.unescape((x or {}).get("en", ""))
            place = (p.get("birth") or {}).get("place") or {}
            for n, z in enumerate(p["nobelPrizes"]):
                name = en(p.get("knownName")) or en(p.get("orgName"))
                rows.append([f"{p['id']}-{n + 1}", int(z["awardYear"]), en(z["category"]), name, {"male": "man", "female": "woman"}.get(p.get("gender"), "organisation"), en(place.get("countryNow")) or en(place.get("country")),
                             "; ".join(en(a.get("name")) for a in z.get("affiliations", []) if en(a.get("name")))[:120], z.get("portion", ""), en(z.get("motivation"))[:260]])
        at += 200
        time.sleep(0.4)
    rows.sort(key=lambda r: (-r[1], r[2], r[3]))
    return table("nobel-prizes", "Every Nobel Prize winner since 1901", "One line for each winner: the prize, the year, where they were born, where they worked and what they won it for.", "World", "Science and technology",
                 "Nobel Prize Outreach, Nobel Prize API", "https://www.nobelprize.org/about/developer-zone-2/", "CC0", ["id"], "year", "year", None,
                 ["id", "year", "prize", "winner", "winner_is", "born_in", "worked_at", "share_of_prize", "for_what"], rows,
                 dict(prize=M("Prize"), winner=M("Winner"), winner_is=M("Man, woman or organisation"), born_in=M("Country of birth (today's borders)"), worked_at=M("Where they worked"), share_of_prize=M("Share of the prize"), for_what=M("What it was given for")), min_rows=900)


def covid():
    want = {"new_cases": "covid_cases", "new_deaths": "covid_deaths"}
    cell, names, pop = {}, {}, {}
    for r in csv.DictReader(io.StringIO(text(RAW + "owid/covid-19-data/master/public/data/owid-covid-data.csv", timeout=400))):
        code = {"OWID_WRL": "WLD", "OWID_KOS": "XKX"}.get(r["iso_code"], r["iso_code"])
        if code.startswith("OWID"):
            continue
        k = (code, int(r["date"][:4]))
        c = cell.setdefault(k, {})
        names[code] = r["location"]
        for a, b in want.items():
            if r[a]:
                c[b] = c.get(b, 0) + float(r[a])
        if r["population"]:
            pop[code] = float(r["population"])
        if r["people_fully_vaccinated_per_hundred"]:
            c["covid_fully_vaccinated"] = max(c.get("covid_fully_vaccinated", 0), float(r["people_fully_vaccinated_per_hundred"]))
    for (code, _), c in cell.items():
        for a, b in (("covid_cases", "covid_cases_per_million"), ("covid_deaths", "covid_deaths_per_million")):
            if a in c and pop.get(code):
                c[b] = c[a] / pop[code] * 1e6
    d = "Confirmed and reported only; the real number is higher. The file ends in August 2024."
    return country_year("covid-19", "COVID-19: cases, deaths and vaccination by country, 2020 to 2024", "Reported cases and deaths in each year of the pandemic and the share of people vaccinated. Our World in Data stopped updating this file in August 2024.",
                        "Health", "World Health Organization and national health ministries, via Our World in Data", "https://github.com/owid/covid-19-data", "CC BY 4.0 (Our World in Data)", cell, names,
                        dict(covid_cases=M("COVID-19 cases reported in the year", "cases", d), covid_deaths=M("COVID-19 deaths reported in the year", "deaths", d), covid_cases_per_million=M("COVID-19 cases per million people", "cases per million people", d),
                             covid_deaths_per_million=M("COVID-19 deaths per million people", "deaths per million people", d), covid_fully_vaccinated=M("People fully vaccinated against COVID-19", "% of population", "By the end of the year. " + d)),
                        ["covid_cases", "covid_deaths", "covid_cases_per_million", "covid_deaths_per_million", "covid_fully_vaccinated"])


BUILDERS = [commodities, stocks, big_mac, power_plants, airports, cities, sea_and_ice, sea_ice, el_nino, hurricanes, volcanoes_and_tsunamis, exoplanets, asteroids, nobel, covid]
NAMES = ["commodities", "stocks", "big_mac", "power_plants", "airports", "cities", "sea_and_ice", "sea_ice", "el_nino", "hurricanes", "volcanoes", "exoplanets", "asteroids", "nobel", "covid"]
