"""Re-judge the recorded results of every other strategy family with the same
gate and trial counting used for the rule strategies.

    python rejudge.py REPO_BACKTESTS_DIR OUT_MD

Reads the trade files and result JSON already in trading-research/backtests.
Nothing is re-run here: this applies the verdict script to what was recorded,
and says where the record is too thin for a verdict.
"""
import csv
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import research_kit as rk  # noqa: E402

root, out = sys.argv[1], sys.argv[2]
rows = []   # family, item, data, n, mean, lo2se, doubled, verdict, why


def add(family, item, data, n, mean, se, unit, doubled=None, trials=None, extra="", **kw):
    v, why = rk.gate(n, mean, se, doubled_cost_mean=doubled, unit=unit, **kw)
    lo = mean - 2 * se if se == se else float("nan")
    rows.append([family, item, data, n, f"{mean:+.3f}{unit}", "n/a" if lo != lo else f"{lo:+.3f}{unit}",
                 "not tested" if doubled is None else f"{doubled:+.3f}{unit}", trials or "", v, "; ".join(why) + (f" {extra}" if extra else "")])


def ms(x):
    x = np.asarray(x, float)
    return len(x), float(x.mean()), float(x.std(ddof=1) / math.sqrt(len(x))) if len(x) > 1 else float("nan")


# ---- JJ Simon on NDX cash (out-of-sample) ---------------------------------
p = os.path.join(root, "ndx-experiments", "exp1_ndx_results.json")
if os.path.exists(p):
    d = json.load(open(p))
    for k, v in d.items():
        o = v["oos"]
        # cost was 0.025R per trade, so doubling costs removes another 0.025R
        add("JJ Simon S-family", k, "NDX cash 1-min, out-of-sample", o["n"], o["avgR"], o["se"], "R",
            doubled=o["avgR"] - 0.025, trials=len(d), max_dd_pct=None)

# ---- JJ Simon on the Headway NAS100 CFD -------------------------------------
for fn, label in (("jj_other_trades.csv", "Headway NAS100 CFD, 70 sessions"),):   # this file also holds S2a/S3a
    p = os.path.join(root, "jj-simon-and-headway", fn)
    if not os.path.exists(p):
        continue
    by = {}
    for r in csv.DictReader(open(p, encoding="utf-8-sig")):
        by.setdefault(r["strategy"], []).append((float(r["net_R"]), float(r["gross_R"])))
    for k, t in by.items():
        net = [a for a, _ in t]
        gross = [b for _, b in t]
        n, m, se = ms(net)
        cost = float(np.mean(gross)) - m                       # average cost actually charged
        add("JJ Simon S-family", k, label, n, m, se, "R", doubled=m - cost, trials=len(by))

# ---- TC001 ------------------------------------------------------------------
p = os.path.join(root, "tc001", "TC001_Backtest_Trades.csv")
if os.path.exists(p):
    rs = list(csv.DictReader(open(p, encoding="utf-8-sig")))
    col = [c for c in rs[0] if "Return" in c][0]
    t = np.array([float(r[col]) for r in rs])
    n, m, se = ms(t)
    years = (int(rs[-1]["Exit date"][:4]) - int(rs[0]["Entry date"][:4])) + 1
    sr_ann = m / t.std(ddof=1) * math.sqrt(n / years)
    # trial count: the whole 154-item register was screened to find it
    dsr, sr0 = rk.deflated_sharpe(sr_ann, n, 154, float(rk._skew(t)), float(rk._kurt(t)), 0.5, periods=n / years)
    add("TC001 SPY pullback", "TC001", f"SPY daily {rs[0]['Entry date'][:4]}-{rs[-1]['Exit date'][:4]}", n, m, se, "%",
        doubled=m - 0.10, trials=154, min_edge=0.10, dsr=dsr,
        extra=f"(trade-level Sharpe {sr_ann:.2f} a year; deflated Sharpe {dsr:.2f} against {sr0:.2f} expected from the best of 154 no-skill trials; assumes all 154 register items count as trials with a 0.5 spread of Sharpe, which is the harshest fair reading)")
    half = len(t) // 2
    n2, m2, se2 = ms(t[half:])
    add("TC001 SPY pullback", "TC001 second half only", "later half of the trades", n2, m2, se2, "%", doubled=m2 - 0.10,
        trials=154, min_edge=0.10)

# ---- Headway 144-run sweep of the six rules --------------------------------
p = os.path.join(root, "jj-simon-and-headway", "headway_backtest_results.csv")
sweep = ""
if os.path.exists(p):
    rs = list(csv.DictReader(open(p, encoding="utf-8-sig")))
    sh = np.array([float(r["sharpe"]) for r in rs])
    best = max(rs, key=lambda r: float(r["sharpe"]))
    bars = int(best["bars"])
    periods = 252 if best["tf"].upper().startswith("D") else 252 * 24
    dsr, sr0 = rk.deflated_sharpe(float(best["sharpe"]), bars, len(rs), 0.0, 3.0, float(sh.std(ddof=1)), periods=periods)
    pos = int((np.array([float(r["return_pct"]) for r in rs]) > 0).sum())
    both = sum(1 for r in rs if float(r["first_half_pct"]) > 0 and float(r["second_half_pct"]) > 0)
    sweep = (f"- **Headway sweep ({len(rs)} runs):** {pos} profitable, {both} positive in both halves. Best Sharpe "
             f"{float(best['sharpe']):.2f} ({best['strategy']} {best['symbol']} {best['tf']} {best['mode']}). "
             f"With {len(rs)} trials the best lucky Sharpe expected from no skill is about {sr0:.2f}; "
             f"deflated Sharpe of the best run is **{dsr:.2f}** (0.95 needed).")

# ---- MT5 Strategy Tester runs (recorded totals only) ------------------------
MT5 = [  # advisor, symbol, net USD on 10,000, trades
    ("EmaCross", "XAUUSD", 15630.24, 50), ("EmaCross", "USDJPY", 6487.06, 65), ("EmaCross", "US500", 2818.59, 22),
    ("SmaCross", "XAUUSD", 11042.06, 59), ("SmaCross", "USDJPY", 6363.28, 75), ("SmaCross", "US500", 2653.84, 27),
    ("MacdCross", "XAUUSD", 8138.50, 123), ("MacdCross", "USDJPY", 5805.64, 148), ("MacdCross", "US500", 990.40, 76),
    ("RsiReversion", "XAUUSD", 6186.74, 17), ("RsiReversion", "USDJPY", 140.89, 23), ("RsiReversion", "US500", 1120.90, 8),
    ("ExpertMAPSAR", "XAUUSD", 20453.06, 6), ("ExpertMAPSAR", "USDJPY", -9985.36, 1), ("ExpertMAPSAR", "US500", 3729.40, 36),
    ("ExpertMAMA", "XAUUSD", -9973.38, 4), ("ExpertMAMA", "USDJPY", -9985.36, 1), ("ExpertMAMA", "US500", -4936.94, 4),
    ("MACD Sample", "XAUUSD", -10022.20, 446), ("MACD Sample", "USDJPY", -2670.97, 162), ("MACD Sample", "US500", -2517.63, 705),
    ("Moving Average", "XAUUSD", 43634.48, 11), ("Moving Average", "USDJPY", -720.21, 4), ("Moving Average", "US500", -1734.03, 44),
    ("ExpertMAPSARSizeOptimized", "XAUUSD", -11111.66, 1), ("ExpertMAPSARSizeOptimized", "USDJPY", -10308.51, 1),
    ("ExpertMAPSARSizeOptimized", "US500", -10005.90, 43),
]
mt5_lines = ["| Advisor | Trades (3 symbols) | Net USD (3 symbols) | Symbols up | Verdict | Why |", "| --- | --- | --- | --- | --- | --- |"]
for adv in dict.fromkeys(a for a, *_ in MT5):
    r = [x for x in MT5 if x[0] == adv]
    n, net, up = sum(x[3] for x in r), sum(x[2] for x in r), sum(1 for x in r if x[2] > 0)
    wiped = any(x[2] <= -9900 for x in r)
    if wiped:
        v, why = "FAIL", "lost the whole deposit on at least one symbol"
    elif net <= 0 and n >= 30:
        v, why = "FAIL", "net loss across the three symbols"
    else:
        need = []
        if n < 250:
            need.append(f"only {n} trades (need 250)")
        need += ["no per-trade record, so no standard error", "doubled costs not tested", "one period, no out-of-sample split"]
        v, why = "INCONCLUSIVE", "; ".join(need)
    mt5_lines.append(f"| {adv} | {n} | {net:+,.0f} | {up} of 3 | **{v}** | {why} |")

L = ["# Other strategy families, re-judged with the scripted gate", "",
     "Nothing was re-run. The verdict script was applied to the trade files and result summaries already recorded.",
     "Gate: at least 250 trades, mean at least the edge bar, mean minus 2 standard errors above zero, still positive at doubled costs,",
     "deflated Sharpe at least 0.95 where a Sharpe and a trial count exist. FAIL means the edge cannot be there; INCONCLUSIVE means not shown.", "",
     "| Family | Item | Data | Trades | Mean per trade | Mean - 2SE | At doubled costs | Trials | Verdict | Why |",
     "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
L += ["| " + " | ".join(str(c) if i != 8 else f"**{c}**" for i, c in enumerate(r)) + " |" for r in rows]
L += ["", "## Trial counting", sweep, "",
      "## MT5 Strategy Tester runs (daily, 10,000 USD, recorded totals only)"] + mt5_lines
L += ["", "The 28 Free Robots are not listed one by one: 61 of 84 daily runs and all 28 hourly runs lost, the rest were",
      "near zero on a handful of trades, and most orders were rejected at the daily bar open. Verdict for the set: **FAIL**.",
      "", "## Not re-judged here",
      "- **ALG-01 / ALG-02:** the shadow paper ledger has no closed trades yet; backtest trade files are not in the repo.",
      "- **Register items other than TC001:** only summary text is recorded per item, not trades.",
      "- **NASOSv5:** hosted elsewhere; only its dashboard figures exist (profit factor 0.74 on 247 trades at the 11 Dec review).", ""]
open(out, "w", encoding="utf-8").write("\n".join(L))
print("\n".join(L))
