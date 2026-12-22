"""Retail profitability (SIMULATED data). Usage: python analyze.py INPUT.csv OUTPUT_DIR
Stops with exit code 2 and writes nothing if the input breaks a documented constraint."""
import json, sys
from datetime import date
from pathlib import Path
import pandas as pd

COLS = ["order_id","date","region","category","quantity","unit_price","unit_cost","returned"]
REGIONS = {"North","South","East","West"}
CATEGORIES = {"Accessories","Electronics","Home","Office"}
# Scenario assumptions (illustrative; change here and re-run)
LOW_MARGIN = 0.30      # an order is "low margin" below this unit margin
COST_CUT = 0.03        # unit-cost reduction on low-margin orders
RETURN_CUT = 0.25      # share of returns avoided
PRICE_UP = 0.02        # price rise on low-margin orders
VOLUME_LOSS = 0.02     # volume lost because of that rise

def fail(msg):
    print(f"INPUT REJECTED: {msg}", file=sys.stderr); sys.exit(2)

def load(path):
    try:
        d = pd.read_csv(path, dtype=str, keep_default_na=False)
    except FileNotFoundError:
        fail(f"file not found: {path}")
    except pd.errors.EmptyDataError:
        fail("file is empty")
    missing = [c for c in COLS if c not in d.columns]
    if missing: fail(f"missing columns: {missing}")
    if d.empty: fail("no data rows")
    return d[COLS]

def valid_date(s):
    try: date.fromisoformat(s); return True
    except ValueError: return False

def clean(raw):
    d = raw.apply(lambda s: s.str.strip())
    d["category"] = d.category.str.title()
    n_raw = len(d)
    d = d.drop_duplicates().copy()
    errors = []
    def check(mask, text):
        if mask.any(): errors.append(f"{text}: {d.order_id[mask].tolist()[:10]}")
    check(d.order_id == "", "blank order_id")
    check(d.order_id.duplicated(keep=False), "same order_id with different values")
    check(~d.region.isin(REGIONS), "unknown region")
    check(~d.category.isin(CATEGORIES), "unknown category")
    q = pd.to_numeric(d.quantity, errors="coerce")
    check(~((q >= 1) & (q % 1 == 0)), "quantity must be a whole number >= 1")
    p = pd.to_numeric(d.unit_price, errors="coerce")
    check((d.unit_price != "") & ~((p > 0) & (p < float("inf"))), "unit_price must be blank or > 0")
    c = pd.to_numeric(d.unit_cost, errors="coerce")
    check(~((c >= 0) & (c < float("inf"))), "unit_cost must be >= 0")
    check(~d.returned.isin(["0","1"]), "returned must be 0 or 1")
    if errors: fail("; ".join(errors))
    d["quantity"], d["unit_price"], d["unit_cost"], d["returned"] = q.astype(int), p, c, d.returned.astype(int)
    d["date_valid"] = d.date.map(valid_date)
    d["included_in_kpis"] = d.unit_price.notna()
    if not d.included_in_kpis.any(): fail("no row has a unit_price")
    audit = dict(raw_rows=n_raw, exact_duplicates_removed=n_raw-len(d), unique_orders=len(d),
                 missing_price_excluded=int((~d.included_in_kpis).sum()),
                 orders_in_kpis=int(d.included_in_kpis.sum()),
                 invalid_dates_kept_and_flagged=int((~d.date_valid).sum()),
                 category_labels_normalised=int((raw.category != raw.category.str.strip().str.title()).sum()))
    return d, audit

def analyse(d):
    v = d[d.included_in_kpis].copy()
    v["revenue"] = v.quantity * v.unit_price
    v["cogs"] = v.quantity * v.unit_cost
    v["gross_profit"] = v.revenue - v.cogs
    v["margin"] = v.gross_profit / v.revenue
    kept, ret = v[v.returned == 0], v[v.returned == 1]
    base_rev, base_gp = kept.revenue.sum(), kept.gross_profit.sum()
    low = kept[kept.margin < LOW_MARGIN]
    lr, lg, lc = low.revenue.sum(), low.gross_profit.sum(), low.cogs.sum()

    def cost(rate): return lc * rate
    def returns(rate, written_off=False):
        # resaleable goods: lose the order's profit; written off: also lose the goods (= full revenue)
        return rate * (ret.revenue.sum() if written_off else ret.gross_profit.sum())
    def price(up, loss): return (lg + lr * up) * (1 - loss) - lg

    scen = [
        ("Reduce unit cost on low-margin orders", cost(COST_CUT), cost(0.01), cost(0.05),
         f"{COST_CUT:.0%} lower unit cost (range 1% to 5%)"),
        ("Avoid a share of returns", returns(RETURN_CUT), returns(0.10), returns(0.40),
         f"{RETURN_CUT:.0%} fewer returns, goods resaleable (range 10% to 40%)"),
        ("Raise price on low-margin orders", price(PRICE_UP, VOLUME_LOSS), price(PRICE_UP, 0.06), price(PRICE_UP, 0.0),
         f"+{PRICE_UP:.0%} price, {VOLUME_LOSS:.0%} volume loss (range 6% to 0%)"),
    ]
    # change in net margin (percentage points): each proposal also moves revenue differently
    drev = {"Reduce unit cost on low-margin orders": 0.0,
            "Avoid a share of returns": RETURN_CUT*ret.revenue.sum(),
            "Raise price on low-margin orders": lr*((1+PRICE_UP)*(1-VOLUME_LOSS)-1)}
    def pp(gain, extra_rev): return ((base_gp+gain)/(base_rev+extra_rev) - base_gp/base_rev)*100
    s = pd.DataFrame(scen, columns=["proposal","base_impact","low_impact","high_impact","assumption"])
    s = s.sort_values("base_impact", ascending=False).reset_index(drop=True)
    s.insert(0, "rank", s.index + 1)
    s["pct_of_net_gp"] = s.base_impact / base_gp * 100

    s["margin_change_pp"] = [pp(g, drev[p]) for p, g in zip(s.proposal, s.base_impact)]

    # all three together: price and cost act on the same orders, so volume loss also shrinks the cost saving
    combined = price(PRICE_UP, VOLUME_LOSS) + cost(COST_CUT) * (1 - VOLUME_LOSS) + returns(RETURN_CUT)

    def group(col):
        g = v.groupby(col).agg(orders=("order_id","size"), revenue=("revenue","sum"),
                               gross_profit=("gross_profit","sum"), returned_orders=("returned","sum"))
        g["margin_pct"] = g.gross_profit / g.revenue * 100
        g["return_rate_pct"] = g.returned_orders / g.orders * 100
        return g.reset_index().rename(columns={col:"group"}).assign(dimension=col)

    combined_pp = pp(combined, sum(drev.values()))
    m = dict(booked_revenue=v.revenue.sum(), booked_gp=v.gross_profit.sum(),
             booked_margin_pct=v.gross_profit.sum()/v.revenue.sum()*100,
             net_revenue=base_rev, net_gp=base_gp, net_margin_pct=base_gp/base_rev*100 if base_rev else 0,
             returned_orders=len(ret), returned_revenue=ret.revenue.sum(), returned_gp=ret.gross_profit.sum(),
             low_margin_orders=len(low), low_margin_revenue=lr, low_margin_gp=lg, low_margin_cogs=lc,
             returns_impact_if_written_off=returns(RETURN_CUT, True), combined_impact=combined, combined_margin_change_pp=combined_pp,
             price_breakeven_volume_loss_pct=(lr*PRICE_UP)/(lg+lr*PRICE_UP)*100 if lr else 0,
             missing_price_units=int(d[~d.included_in_kpis].quantity.sum()),
             missing_price_cost=float((d.quantity*d.unit_cost)[~d.included_in_kpis].sum()))
    dims = pd.concat([group("category"), group("region")])
    return v, s, dims, {k: round(float(x), 2) for k, x in m.items()}

def main():
    if len(sys.argv) != 3: fail("usage: analyze.py INPUT.csv OUTPUT_DIR")
    d, audit = clean(load(sys.argv[1]))
    v, s, dims, m = analyse(d)
    out = Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
    d.to_csv(out/"cleaned_orders.csv", index=False)
    d[~d.included_in_kpis | ~d.date_valid].to_csv(out/"flagged_rows.csv", index=False)
    dims.round(2).to_csv(out/"kpi_by_group.csv", index=False)
    s.round(2).to_csv(out/"ranked_scenarios.csv", index=False)
    (out/"metrics.json").write_text(json.dumps(dict(data="SIMULATED", audit=audit, metrics=m), indent=2))
    print(json.dumps(dict(audit=audit, metrics=m), indent=2)); print(s.round(2).to_string(index=False))

if __name__ == "__main__": main()
