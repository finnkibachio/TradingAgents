"""Judge command-line Strategy Tester results (from mt5_cli_tester.py --out DIR) with the gate.

    python judge_tester.py RESULTS_DIR DATA_DIR OUT_MD

Per-trade profit comes from each report's deal list. Trades are put in R units
(R = one typical day's move of the symbol at the traded size, from the cached
daily candles in DATA_DIR) and pooled per advisor. The doubled-cost figure is
worked out after the fact: each trade is charged its swap a second time plus one
more spread (the broker's current spread, read from the logged-in MT5 terminal).
"""
import glob, json, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import research_kit as rk
import MetaTrader5 as mt5

res_dir, data_dir, out = sys.argv[1:4]
if not mt5.initialize():
    sys.exit(f"MT5 initialize failed: {mt5.last_error()}")
info = {}
runs = [json.load(open(p)) for p in sorted(glob.glob(os.path.join(res_dir, "*.json")))]
runs = [r for r in runs if r.get("ok") and r.get("trade_list")]
for sym in {r["symbol"] for r in runs}:
    si = mt5.symbol_info(sym)
    info[sym] = dict(spread=si.spread * si.point, contract=si.trade_contract_size, usd_quote=si.currency_profit == "USD")
mt5.shutdown()

def sigma(sym):
    z = np.load(os.path.join(data_dir, f"{sym}_D1.npz"))
    c = z[[k for k in z.files if k.lower().startswith("c")][0]].astype(float)[-3100:]
    return float(np.std(np.diff(np.log(c))))

by, rows = {}, []
for r in runs:
    sym, i = r["symbol"], info[r["symbol"]]
    sg = sigma(sym)
    rs, rs2, usd, cost_usd = [], [], [], []
    for t in r["trade_list"]:
        fx = 1.0 if i["usd_quote"] else 1.0 / t["exit"]
        R = sg * t["entry"] * i["contract"] * t["volume"] * fx       # USD value of one typical day
        net = t["profit"] + t["swap"] + t["commission"]
        extra = i["spread"] * i["contract"] * t["volume"] * fx + max(0.0, -t["swap"]) + max(0.0, -t["commission"])
        rs.append(net / R); rs2.append((net - extra) / R); usd.append(net); cost_usd.append(extra)
    n, m, se = len(rs), float(np.mean(rs)), float(np.std(rs, ddof=1) / math.sqrt(len(rs)))
    v, why = rk.gate(n, m, se, doubled_cost_mean=float(np.mean(rs2)), unit="R", max_dd_pct=r.get("equity_dd_max_pct"))
    swaps = sum(t["swap"] for t in r["trade_list"])
    rows.append((r["expert"], sym, n, sum(usd), swaps, r.get("profit_factor"), r.get("equity_dd_max_pct"), r.get("history_quality"), m, m - 2 * se, float(np.mean(rs2)), v, "; ".join(why)))
    b = by.setdefault(r["expert"], ([], []))
    b[0].extend(rs); b[1].extend(rs2)

L = ["# MT5 Strategy Tester, command-line runs, judged with the gate", "",
     "Daily bars, 2015-01-01 to 2026-12-12, one-minute OHLC model, 10,000 USD, 0.1 lot, Headway-Demo symbols, default inputs.",
     "Doubled costs are applied after the run: swap charged twice plus one extra spread per trade. R = one typical daily move at the traded size.", "",
     "## Pooled per advisor", "| Advisor | Trades | Mean per trade | Mean - 2SE | At doubled costs | Verdict | Why |", "| --- | --- | --- | --- | --- | --- | --- |"]
for k, (a, b) in by.items():
    n, m, se = len(a), float(np.mean(a)), float(np.std(a, ddof=1) / math.sqrt(len(a)))
    v, why = rk.gate(n, m, se, doubled_cost_mean=float(np.mean(b)), unit="R")
    L.append(f"| {k} | {n} | {m:+.3f}R | {m - 2 * se:+.3f}R | {np.mean(b):+.3f}R | **{v}** | {'; '.join(why)} |")
L += ["", "## Per advisor and symbol", "| Advisor | Symbol | Trades | Net USD | Of which swap USD | Profit factor | Max equity DD % | History quality | Mean R | Mean - 2SE | Doubled costs | Verdict | Why |",
      "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
for x in rows:
    L.append(f"| {x[0]} | {x[1]} | {x[2]} | {x[3]:+,.0f} | {x[4]:+,.0f} | {x[5]} | {x[6]} | {x[7]} | {x[8]:+.3f} | {x[9]:+.3f} | {x[10]:+.3f} | **{x[11]}** | {x[12]} |")
L += ["", "## Not covered", "- One period only (no out-of-sample split) and default inputs only; trial counting is not applied to these 12 runs.",
      "- Long-only rules over a period when gold, the yen pair and the index all rose.",
      "- US500 history quality is about 55%, so its fills are the least reliable.",
      "- Before 2015 the demo gold history is poor (41% quality); a full-history EmaCross run on it lost the whole deposit and is not used.", ""]
open(out, "w", encoding="utf-8").write("\n".join(L)); print("\n".join(L))
