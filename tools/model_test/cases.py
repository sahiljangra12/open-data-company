"""Twelve requests a studio user could type in the Python tab, each with the right answer worked out here.
The table is made up from a fixed seed, so no real person's data is sent to any AI service."""
import numpy as np, pandas as pd, statsmodels.formula.api as smf

def table(seed=41):
    r = np.random.default_rng(seed); n = 480
    d = pd.DataFrame({"order_date": pd.date_range("2025-01-01", periods=n, freq="18h").strftime("%Y-%m-%d"),
        "store": r.choice(["Hampden", "Canton", "Towson", "Fells Point"], n), "category": r.choice(["Food", "Books", "Toys"], n, p=[.5, .3, .2]),
        "units": r.integers(1, 12, n), "price": r.uniform(3, 60, n).round(2), "discount": r.choice([0, 5, 10, 20], n), "returned": r.choice(["yes", "no"], n, p=[.12, .88])})
    d["rating"] = (3.6 - .02 * d.price + .03 * d.discount + r.normal(0, .5, n)).clip(1, 5).round(1)
    d.loc[r.choice(n, 25, replace=False), "rating"] = np.nan
    return d

def cases(d):
    rev = d.units * d.price; net = rev * (1 - d.discount / 100); when = pd.to_datetime(d.order_date); m = net.groupby(when.dt.to_period("M")).sum()
    ols = smf.ols("rating ~ price + discount", d).fit(); hc = smf.ols("rating ~ price + discount", d).fit(cov_type="HC1")
    a, b = d[d.returned == "yes"].price, d[d.returned == "no"].price; big = net.groupby(d.store).sum()
    from scipy import stats
    return [("total", "Total revenue, where revenue is units times price before any discount", rev.sum()),
        ("net", "Total revenue after the discount; discount is a percentage", net.sum()),
        ("missing", "How many rows have no rating?", d.rating.isna().sum()),
        ("best_store", "What is the highest total revenue after discount (a percentage) of any single store? Give the amount only", big.max()),
        ("food_share", "What percent of all units sold are in the Food category? Give it on a 0 to 100 scale", 100 * d[d.category == "Food"].units.sum() / d.units.sum()),
        ("return_rate", "Return rate in percent (0 to 100) for orders at the Canton store", 100 * (d[d.store == "Canton"].returned == "yes").mean()),
        ("month", "Revenue after discount (a percentage) in March 2025", m[pd.Period("2025-03")]),
        ("growth", "Percent change in revenue after discount (a percentage) from February 2025 to March 2025", 100 * (m[pd.Period("2025-03")] / m[pd.Period("2025-02")] - 1)),
        ("ols", "Regress rating on price and discount with a constant, dropping rows with a missing value. Give the coefficient on price", ols.params["price"]),
        ("robust", "Regress rating on price and discount with a constant and HC1 robust standard errors, dropping rows with a missing value. Give the standard error on discount", hc.bse["discount"]),
        ("welch", "Welch t-test (unequal variances) comparing price for returned and not returned orders. Give the two-sided p-value", stats.ttest_ind(a, b, equal_var=False).pvalue),
        ("median", "Median rating of orders with more than 5 units and a discount of at least 10, ignoring missing ratings", d[(d.units > 5) & (d.discount >= 10)].rating.median())]
