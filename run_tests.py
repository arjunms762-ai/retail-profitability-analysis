"""Runs the validation cases. Usage (from the package folder): python scripts/run_tests.py"""
import csv, json, subprocess, sys, tempfile
from pathlib import Path
root = Path(__file__).resolve().parent.parent
syn, logs = root/"tests/synthetic_inputs", root/"tests/logs"
HEAD = "order_id,date,region,category,quantity,unit_price,unit_cost,returned\n"
GOOD = "SYN-1,2026-01-01,North,Home,2,100,60,0\n"
def make(name, text):
    (syn/name).write_text(text); return syn/name
def run(src, log):
    out = Path(tempfile.mkdtemp())/"out"
    p = subprocess.run([sys.executable, str(root/"scripts/analyze.py"), str(Path(src).relative_to(root)), str(out)], capture_output=True, text=True, cwd=root)
    (logs/log).write_text(f"input: {Path(src).name}\nexit code: {p.returncode}\noutput written: {out.exists()}\n--- stdout\n{p.stdout}--- stderr\n{p.stderr}")
    return p, out
rows = []
def record(tid, case, expected, observed, ok, evidence):
    rows.append([tid, case, expected, observed, "PASS" if ok else "FAIL", evidence])

# T01 normal input, reconciled against an independent standard-library calculation
src = root/"input/retail-sales-raw.csv"
p, out = run(src, "T01.log")
seen, rev, gp = set(), 0.0, 0.0
for r in csv.DictReader(open(src)):
    key = tuple(x.strip() for x in r.values())
    if key in seen or not r["unit_price"]: continue
    seen.add(key); q = int(r["quantity"])
    rev += q*float(r["unit_price"]); gp += q*(float(r["unit_price"])-float(r["unit_cost"]))
res = json.loads((out/"metrics.json").read_text())
a, m = res["audit"], res["metrics"]
ok = (p.returncode == 0 and a["orders_in_kpis"] == len(seen) and abs(m["booked_revenue"]-rev) < .01 and abs(m["booked_gp"]-gp) < .01)
record("T01", "Normal input", f"Exit 0; matches independent calc: {len(seen)} orders, revenue {rev:.2f}, gross profit {gp:.2f}",
       f"Exit {p.returncode}; {a['orders_in_kpis']} orders, revenue {m['booked_revenue']:.2f}, gross profit {m['booked_gp']:.2f}", ok, "tests/logs/T01.log")

# T04 scenario figures recomputed without pandas
seen, kept, rr, rg = set(), [], 0.0, 0.0
for r in csv.DictReader(open(src)):
    key = tuple(x.strip() for x in r.values())
    if key in seen or not r["unit_price"]: continue
    seen.add(key); q, pr, co = int(r["quantity"]), float(r["unit_price"]), float(r["unit_cost"])
    if r["returned"].strip() == "1": rr += q*pr; rg += q*(pr-co)
    else: kept.append((q*pr, q*co, (pr-co)/pr))
lr = sum(x[0] for x in kept if x[2] < .30); lc = sum(x[1] for x in kept if x[2] < .30)
want = {"Reduce unit cost on low-margin orders": .03*lc, "Avoid a share of returns": .25*rg,
        "Raise price on low-margin orders": (lr-lc+.02*lr)*.98-(lr-lc)}
got = {r["proposal"]: float(r["base_impact"]) for r in csv.DictReader(open(out/"ranked_scenarios.csv"))}
record("T04", "Scenario impacts reconciled", "; ".join(f"{k}: {v:.2f}" for k,v in want.items()),
       "; ".join(f"{k}: {v:.2f}" for k,v in got.items()),
       got.keys() == want.keys() and all(abs(got[k]-want[k]) < .01 for k in want), "scripts/run_tests.py, output/ranked_scenarios.csv")

# T02 missing or empty input
for tid, name, text, want in [("T02a","empty.csv","","file is empty"),
                             ("T02b","header_only.csv",HEAD,"no data rows"),
                             ("T02c",None,None,"file not found")]:
    f = make(name, text) if name else syn/"does_not_exist.csv"
    p, out = run(f, f"{tid}.log")
    record(tid, f"Missing or empty input ({want})", f"Exit 2, '{want}', no output",
           f"Exit {p.returncode}, '{p.stderr.strip()[:80]}', output written: {out.exists()}",
           p.returncode == 2 and want in p.stderr and not out.exists(), f"tests/logs/{tid}.log")
f = make("blank_price.csv", HEAD+GOOD+"SYN-2,2026-01-02,East,Office,1,,40,0\n")
p, out = run(f, "T02d.log")
a = json.loads((out/"metrics.json").read_text())["audit"] if out.exists() else {}
record("T02d", "Missing value: blank unit_price", "Exit 0; 1 row excluded, 1 row in KPIs",
       f"Exit {p.returncode}; {a.get('missing_price_excluded')} excluded, {a.get('orders_in_kpis')} in KPIs",
       p.returncode == 0 and a.get("missing_price_excluded") == 1 and a.get("orders_in_kpis") == 1, "tests/logs/T02d.log")

# T03 constraint violations
for tid, label, line, want in [("T03a","negative quantity","SYN-2,2026-01-02,East,Office,-1,100,40,0\n","quantity must be"),
                               ("T03b","returned flag = 2","SYN-2,2026-01-02,East,Office,1,100,40,2\n","returned must be"),
                               ("T03c","conflicting duplicate ID","SYN-1,2026-01-01,North,Home,3,100,60,0\n","same order_id")]:
    p, out = run(make(f"{tid}.csv", HEAD+GOOD+line), f"{tid}.log")
    record(tid, f"Constraint violation: {label}", f"Exit 2, '{want}', no output",
           f"Exit {p.returncode}, '{p.stderr.strip()[:80]}', output written: {out.exists()}",
           p.returncode == 2 and want in p.stderr and not out.exists(), f"tests/logs/{tid}.log")

with open(root/"tests/validation-results.csv","w",newline="") as fh:
    w = csv.writer(fh); w.writerow(["test_id","test_case","expected","observed","pass_fail","evidence"]); w.writerows(rows)
for r in rows: print(r[0], r[4], "|", r[3])
sys.exit(any(r[4] != "PASS" for r in rows))
