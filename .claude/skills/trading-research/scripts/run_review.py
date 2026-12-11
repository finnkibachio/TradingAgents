"""Put the six rule strategies through the full pipeline on Headway daily candles.

    python run_review.py OUT_DIR [--symbols EURUSD,XAUUSD,...] [--bars 6000] [--refresh]

Reads candles through the MetaTrader5 package (read-only; no orders), caches them
in OUT_DIR/data, and writes:
  OUT_DIR/summary.md           strategy-level verdicts and the per-symbol table
  OUT_DIR/results.json         every number
  OUT_DIR/reports/<strategy>__<symbol>.md   one fixed-template page per test

Gate for daily rules (fixed before the results were looked at):
  pooled across symbols, out-of-sample walk-forward trades only;
  R = one day's typical move of that symbol (daily std over the test period);
  PASS needs >= 250 trades, mean >= +0.05R, mean - 2SE > 0, still positive at
  doubled costs, and a deflated Sharpe >= 0.95 after counting every
  strategy x symbol combination as a trial.
"""
import argparse
import datetime as dt
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import research_kit as rk  # noqa: E402

DEFAULT_SYMBOLS = "EURUSD,GBPUSD,USDJPY,XAUUSD,US500,BTCUSD"


def load(symbol, out, bars, refresh):
    path = os.path.join(out, "data", f"{symbol}_D1.npz")
    if os.path.exists(path) and not refresh:
        z = np.load(path)
        return {k: z[k] for k in z.files}
    import MetaTrader5 as mt5
    if not mt5.initialize():
        sys.exit(f"MT5 initialize failed: {mt5.last_error()}")
    mt5.symbol_select(symbol, True)
    # Date-based request: position-based requests for deep history can block for
    # minutes while the terminal downloads; a range request returns what exists.
    now = dt.datetime.now() + dt.timedelta(days=1)
    r = mt5.copy_rates_range(symbol, mt5.TIMEFRAME_D1, now - dt.timedelta(days=int(bars * 365 / 252)), now)
    info = mt5.symbol_info(symbol)
    acct = mt5.account_info()
    if r is None or info is None:
        print(f"  {symbol}: no data ({mt5.last_error()})", flush=True)
        return None
    b = {"t": r["time"].astype(np.int64), "o": r["open"].astype(float), "h": r["high"].astype(float),
         "l": r["low"].astype(float), "c": r["close"].astype(float),
         "spread_pts": np.array(float(info.spread)), "point": np.array(info.point),
         "swap_long": np.array(info.swap_long), "swap_mode": np.array(float(info.swap_mode)),
         "median_bar_spread": np.array(float(np.median(r["spread"]))),
         "server": np.array(acct.server if acct else "?")}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.savez(path, **b)
    return b


def costs(b):
    price = float(np.median(b["c"][-250:]))
    spread = max(float(b["spread_pts"]), float(b["median_bar_spread"])) * float(b["point"])
    cost = spread / price / 2                                   # half spread per side
    swap = 0.0
    if float(b["swap_mode"]) == 1 and float(b["swap_long"]) < 0:   # points per night, long side
        swap = -float(b["swap_long"]) * float(b["point"]) / price * 365 / rk.TRADING_DAYS
    return cost, swap


def d(ts):
    return dt.datetime.utcfromtimestamp(int(ts)).strftime("%Y-%m-%d")


def f(x, nd=2, plus=False):
    if x is None or (isinstance(x, float) and (math.isnan(x) or math.isinf(x))):
        return "n/a"
    return f"{x:+.{nd}f}" if plus else f"{x:.{nd}f}"


def review(symbol, b, name):
    fn, base = rk.STRATEGIES[name]
    cost, swap = costs(b)
    n = len(b["c"])
    warm = 200
    tgt = fn(b, **base)
    full = rk.backtest(b, tgt, cost, swap, start=warm)
    st_full = rk.stats(full["ret"], full["trades"])
    bh = rk.stats(np.diff(b["o"][warm:]) / b["o"][warm:-1])
    # stress: parameters and costs
    stress = []
    for fac in (0.5, 0.75, 1.25, 1.5):
        r = rk.backtest(b, fn(b, **rk.scaled(base, fac)), cost, swap, start=warm)
        stress.append({"what": f"parameters x{fac}", **{k: rk.stats(r["ret"])[k] for k in ("total_pct", "sharpe", "max_dd_pct")}})
    for cm in (1.5, 2.0):
        r = rk.backtest(b, tgt, cost, swap, cost_mult=cm, start=warm)
        stress.append({"what": f"costs x{cm}", **{k: rk.stats(r["ret"])[k] for k in ("total_pct", "sharpe", "max_dd_pct")}})
    # sizing and drawdown stop on the untuned baseline
    variants = {}
    for label, kw in (("fixed size", {}), ("vol target 10%", {"vol_target": 0.10}),
                      ("drawdown stop 15%", {"dd_stop": 0.15}),
                      ("vol target 10% + stop 15%", {"vol_target": 0.10, "dd_stop": 0.15})):
        r = rk.backtest(b, tgt, cost, swap, start=warm, **kw)
        s = rk.stats(r["ret"], r["trades"])
        variants[label] = {k: s.get(k) for k in ("total_pct", "cagr_pct", "sharpe", "max_dd_pct", "trades")}
    # rolling walk-forward (tuned out-of-sample) and the same at doubled costs
    wf = rk.walk_forward(b, fn, base, cost, swap)
    st_wf = rk.stats(wf["ret"], wf["trades"]) if len(wf["ret"]) else {}
    wf2 = rk.walk_forward(b, fn, base, cost * 2, swap * 2)
    oos_lo = warm
    if wf["folds"]:
        first = wf["folds"][0]["test_from"]
        oos_lo = int(np.searchsorted(b["t"], first))
    bh_oos = rk.stats(np.diff(b["o"][oos_lo:]) / b["o"][oos_lo:-1]) if n - oos_lo > 30 else {}
    sigma = float(np.std(np.diff(np.log(b["c"][oos_lo:])))) if n - oos_lo > 30 else float("nan")
    by_regime = {}
    for fo in wf["folds"]:
        g = by_regime.setdefault(fo["regime"], {"folds": 0, "strategy_pct": 0.0, "market_pct": 0.0})
        g["folds"] += 1
        g["strategy_pct"] += fo["test_pct"]
        g["market_pct"] += fo["market_pct"]
    tag, drift = rk.regime(b["c"], warm, None)
    return {
        "symbol": symbol, "strategy": name, "server": str(b["server"]), "from": d(b["t"][warm]), "to": d(b["t"][-1]),
        "bars": n - warm, "years": (n - warm) / rk.TRADING_DAYS, "cost_bps_side": 1e4 * cost, "swap_bps_night": 1e4 * swap,
        "regime": tag, "market_drift_pct_yr": drift, "baseline": st_full, "buy_hold": bh, "stress": stress,
        "variants": variants, "wf": st_wf, "wf_folds": wf["folds"], "wf_grid": wf["grid_size"],
        "wf_trades_R": [t / sigma for t in wf["trades"]] if sigma == sigma and sigma > 0 else [],
        "wf2_trades_R": [t / sigma for t in wf2["trades"]] if sigma == sigma and sigma > 0 else [],
        "wf_doubled_cost_pct": rk.stats(wf2["ret"])["total_pct"] if len(wf2["ret"]) else None,
        "buy_hold_oos": bh_oos, "by_regime": by_regime,
    }


def page(r, dsr, verdict, why):
    b, w, h, ho = r["baseline"], r["wf"], r["buy_hold"], r["buy_hold_oos"]
    L = [f"# {r['strategy']} on {r['symbol']} (daily)", "",
         f"**Verdict for this symbol: {verdict}** - " + "; ".join(why), "",
         "## Setup",
         f"- Data: {r['server']} daily candles, {r['from']} to {r['to']} ({r['bars']} bars, {r['years']:.1f} years)",
         f"- Costs: {r['cost_bps_side']:.2f} bps per side (half spread), swap {r['swap_bps_night']:.2f} bps per night held",
         "- Long-only, signal on the closed bar, filled at the next open, default parameters unless stated",
         f"- Market over the period: **{r['regime']}** ({r['market_drift_pct_yr']:+.1f}% a year)", "",
         "## Results",
         "| Measure | Untuned, full period | Walk-forward (out-of-sample) | Buy and hold (full / OOS) |",
         "| --- | --- | --- | --- |",
         f"| Total return % | {f(b.get('total_pct'),1,True)} | {f(w.get('total_pct'),1,True)} | {f(h.get('total_pct'),1,True)} / {f(ho.get('total_pct'),1,True)} |",
         f"| Sharpe | {f(b.get('sharpe'))} | {f(w.get('sharpe'))} | {f(h.get('sharpe'))} / {f(ho.get('sharpe'))} |",
         f"| Max drawdown % | {f(b.get('max_dd_pct'),1)} | {f(w.get('max_dd_pct'),1)} | {f(h.get('max_dd_pct'),1)} / {f(ho.get('max_dd_pct'),1)} |",
         f"| Trades | {b.get('trades','n/a')} | {w.get('trades','n/a')} | |",
         f"| Win % / profit factor | {f(b.get('win_pct'),0)} / {f(b.get('profit_factor'))} | {f(w.get('win_pct'),0)} / {f(w.get('profit_factor'))} | |",
         f"| Deflated Sharpe (OOS, all trials counted) | | {f(dsr)} | |", "",
         "## Stress test (untuned rule, full period)",
         "| Change | Total % | Sharpe | Max DD % |", "| --- | --- | --- | --- |"]
    L += [f"| {s['what']} | {f(s['total_pct'],1,True)} | {f(s['sharpe'])} | {f(s['max_dd_pct'],1)} |" for s in r["stress"]]
    L += ["", "## Sizing and drawdown stop (untuned rule, full period)",
          "| Variant | Total % | CAGR % | Sharpe | Max DD % |", "| --- | --- | --- | --- | --- |"]
    L += [f"| {k} | {f(v['total_pct'],1,True)} | {f(v['cagr_pct'],1,True)} | {f(v['sharpe'])} | {f(v['max_dd_pct'],1)} |"
          for k, v in r["variants"].items()]
    L += ["", f"## Walk-forward folds (train 756 bars, 5-bar gap, test 252 bars; {r['wf_grid']} parameter sets per fold)",
          "| Test period | Market | Market % | Strategy % | Train Sharpe | Test Sharpe | Parameters |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    L += [f"| {d(x['test_from'])} to {d(x['test_to'])} | {x['regime']} | {f(x['market_pct'],1,True)} | {f(x['test_pct'],1,True)} | "
          f"{f(x['train_sharpe'])} | {f(x['test_sharpe'])} | {x['params']} |" for x in r["wf_folds"]]
    L += ["", "## By market regime (walk-forward folds)", "| Regime | Folds | Strategy % (sum) | Market % (sum) |", "| --- | --- | --- | --- |"]
    L += [f"| {k} | {v['folds']} | {f(v['strategy_pct'],1,True)} | {f(v['market_pct'],1,True)} |" for k, v in r["by_regime"].items()]
    L += ["", "## Not covered", "- Weekend gaps and triple-swap days are averaged, not modelled bar by bar.",
          "- Today's spread is applied to the whole history; older spreads were often wider.",
          "- No slippage beyond the spread; no margin or stop-out modelling.", ""]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--symbols", default=DEFAULT_SYMBOLS)
    ap.add_argument("--bars", type=int, default=6000)
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "reports"), exist_ok=True)
    rows = []
    for sym in a.symbols.split(","):
        b = load(sym, a.out, a.bars, a.refresh)
        if b is None or len(b["c"]) < 1300:
            print(f"  {sym}: skipped, {0 if b is None else len(b['c'])} bars is too few for walk-forward", flush=True)
            continue
        for name in rk.STRATEGIES:
            rows.append(review(sym, b, name))
            print(f"  done {name} {sym}", flush=True)
    try:
        import MetaTrader5 as mt5
        mt5.shutdown()
    except Exception:
        pass
    # trial accounting: every strategy x symbol out-of-sample result is one trial
    sharpes = [r["wf"].get("sharpe", 0.0) for r in rows if r["wf"]]
    n_trials = len(sharpes)
    sd_trials = float(np.std(sharpes, ddof=1)) if n_trials > 1 else 0.5
    for r in rows:
        w = r["wf"]
        r["dsr"], r["sr0"] = (rk.deflated_sharpe(w["sharpe"], w["bars"], n_trials, w["skew"], w["kurt"], sd_trials)
                              if w else (float("nan"), float("nan")))
        t = np.array(r["wf_trades_R"])
        t2 = np.array(r["wf2_trades_R"])
        se = t.std(ddof=1) / math.sqrt(len(t)) if len(t) > 1 else float("nan")
        r["verdict"], r["why"] = rk.gate(len(t), float(t.mean()) if len(t) else 0.0, se,
                                         doubled_cost_mean=float(t2.mean()) if len(t2) else None,
                                         years=r["years"], max_dd_pct=w.get("max_dd_pct"), dsr=r["dsr"])
        with open(os.path.join(a.out, "reports", f"{r['strategy']}__{r['symbol']}.md"), "w", encoding="utf-8") as fh:
            fh.write(page(r, r["dsr"], r["verdict"], r["why"]))
    # strategy-level: pool out-of-sample trades across symbols
    S = ["# Rule strategies on Headway daily candles: full review", "",
         f"Generated {dt.datetime.now():%Y-%m-%d %H:%M}. {n_trials} strategy x symbol trials; "
         f"spread of out-of-sample Sharpe across them {sd_trials:.2f}. Simulation on candles; no orders.", "",
         "## Strategy verdicts (out-of-sample trades pooled across symbols)",
         "| Strategy | Verdict | OOS trades | Mean per trade (R) | Mean - 2SE | At doubled costs | Symbols OOS-positive | Beat buy-and-hold Sharpe | Best DSR | Why |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    pooled = {}
    for name in rk.STRATEGIES:
        rs = [r for r in rows if r["strategy"] == name]
        if not rs:
            continue
        t = np.array([x for r in rs for x in r["wf_trades_R"]])
        t2 = np.array([x for r in rs for x in r["wf2_trades_R"]])
        se = t.std(ddof=1) / math.sqrt(len(t)) if len(t) > 1 else float("nan")
        best_dsr = max((r["dsr"] for r in rs if r["dsr"] == r["dsr"]), default=float("nan"))
        v, why = rk.gate(len(t), float(t.mean()) if len(t) else 0.0, se,
                         doubled_cost_mean=float(t2.mean()) if len(t2) else None, dsr=best_dsr)
        pos = sum(1 for r in rs if r["wf"].get("total_pct", 0) > 0)
        beat = sum(1 for r in rs if r["wf"].get("sharpe", -9) > r["buy_hold_oos"].get("sharpe", 9))
        pooled[name] = {"verdict": v, "why": why, "trades": int(len(t)), "mean_R": float(t.mean()) if len(t) else None,
                        "lo2se_R": float(t.mean() - 2 * se) if len(t) > 1 else None,
                        "doubled_R": float(t2.mean()) if len(t2) else None, "best_dsr": best_dsr,
                        "oos_positive": pos, "beat_bh": beat, "symbols": len(rs)}
        p = pooled[name]
        S.append(f"| {name} | **{v}** | {p['trades']} | {f(p['mean_R'],3,True)} | {f(p['lo2se_R'],3,True)} | {f(p['doubled_R'],3,True)} | "
                 f"{pos} of {len(rs)} | {beat} of {len(rs)} | {f(best_dsr)} | {'; '.join(why)} |")
    S += ["", "## Per symbol (walk-forward, out-of-sample)",
          "| Strategy | Symbol | Years | Market | OOS total % | OOS Sharpe | Buy-hold OOS Sharpe | OOS max DD % | OOS trades | DSR | Stress runs positive | Verdict |",
          "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        w = r["wf"]
        ok = sum(1 for s in r["stress"] if s["total_pct"] > 0)
        S.append(f"| {r['strategy']} | {r['symbol']} | {r['years']:.1f} | {r['regime']} | {f(w.get('total_pct'),1,True)} | {f(w.get('sharpe'))} | "
                 f"{f(r['buy_hold_oos'].get('sharpe'))} | {f(w.get('max_dd_pct'),1)} | {w.get('trades','n/a')} | {f(r['dsr'])} | {ok} of {len(r['stress'])} | {r['verdict']} |")
    S += ["", "## Sizing and drawdown stop (untuned rule, full period, averaged over symbols)",
          "| Strategy | Variant | Avg Sharpe | Avg max DD % | Avg CAGR % |", "| --- | --- | --- | --- | --- |"]
    for name in rk.STRATEGIES:
        rs = [r for r in rows if r["strategy"] == name]
        for var in (rs[0]["variants"] if rs else {}):
            S.append(f"| {name} | {var} | {f(np.mean([r['variants'][var]['sharpe'] for r in rs]))} | "
                     f"{f(np.mean([r['variants'][var]['max_dd_pct'] for r in rs]),1)} | {f(np.nanmean([r['variants'][var]['cagr_pct'] for r in rs]),1,True)} |")
    S += ["", "## Returns by market regime (walk-forward folds, all symbols)",
          "| Strategy | Rising folds: strategy % / market % | Falling folds | Flat folds |", "| --- | --- | --- | --- |"]
    for name in rk.STRATEGIES:
        agg = {}
        for r in rows:
            if r["strategy"] != name:
                continue
            for k, v in r["by_regime"].items():
                g = agg.setdefault(k, [0, 0.0, 0.0])
                g[0] += v["folds"]; g[1] += v["strategy_pct"]; g[2] += v["market_pct"]
        cell = lambda k: (f"{agg[k][1] / agg[k][0]:+.1f} / {agg[k][2] / agg[k][0]:+.1f} avg over {agg[k][0]}" if k in agg else "none")
        S.append(f"| {name} | {cell('rising')} | {cell('falling')} | {cell('flat')} |")
    with open(os.path.join(a.out, "summary.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(S) + "\n")
    slim = [{k: v for k, v in r.items() if k not in ("wf_trades_R", "wf2_trades_R")} for r in rows]
    with open(os.path.join(a.out, "results.json"), "w", encoding="utf-8") as fh:
        json.dump({"n_trials": n_trials, "sd_trials": sd_trials, "pooled": pooled, "rows": slim}, fh, indent=1, default=float)
    print("\n".join(S[:14]))


if __name__ == "__main__":
    main()
