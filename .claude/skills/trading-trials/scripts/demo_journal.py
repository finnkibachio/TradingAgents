"""Journal and post-mortem for the advisors running on the MT5 DEMO account.

    python demo_journal.py DEMO_LOGIN OUT_DIR [--since 2026-12-11] [--pause-dd 10]

Read-only: it places, changes and closes nothing. It refuses to report on any
account that is not the named demo login on a demo server.

Writes OUT_DIR/journal-YYYY-MM-DD.md with, per advisor and symbol:
  closed trades, win rate, realised and open profit, days held,
and compares the pace with the backtest (expected trades a year, expected
profit per trade at this lot size), so drift shows up early.
Also checks the account-level rule "pause new trading at --pause-dd % below the
starting balance or the equity peak" and says plainly when it is breached.
The pause itself is the user's action (Algo Trading button).
"""
import argparse
import datetime as dt
import os
import sys

import MetaTrader5 as mt5

# Backtest expectations from the Strategy Tester (daily, 0.1 lot, 10,000 USD):
# (advisor, symbol): (net USD, trades, years covered)
BACKTEST = {
    ("EmaCross", "XAUUSD"): (15630.24, 50, 11.7), ("EmaCross", "USDJPY"): (6487.06, 65, 13.0), ("EmaCross", "US500"): (2818.59, 22, 6.6),
    ("SmaCross", "XAUUSD"): (11042.06, 59, 11.7), ("SmaCross", "USDJPY"): (6363.28, 75, 13.0), ("SmaCross", "US500"): (2653.84, 27, 6.6),
    ("MacdCross", "XAUUSD"): (8138.50, 123, 11.7), ("MacdCross", "USDJPY"): (5805.64, 148, 13.0), ("MacdCross", "US500"): (990.40, 76, 6.6),
    ("RsiReversion", "XAUUSD"): (6186.74, 17, 11.7), ("RsiReversion", "USDJPY"): (140.89, 23, 13.0), ("RsiReversion", "US500"): (1120.90, 8, 6.6),
}
BACKTEST_LOT = 0.1
MAGIC = {26121201: "EmaCross", 26121202: "SmaCross", 26121203: "MacdCross", 26121204: "RsiReversion"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("login", type=int)
    ap.add_argument("out")
    ap.add_argument("--since", default="2026-12-11")
    ap.add_argument("--pause-dd", type=float, default=10.0)
    ap.add_argument("--start-balance", type=float, default=15000.0)
    a = ap.parse_args()
    if not mt5.initialize():
        sys.exit(f"MT5 initialize failed: {mt5.last_error()}")
    acc = mt5.account_info()
    if acc is None or acc.login != a.login or acc.trade_mode != mt5.ACCOUNT_TRADE_MODE_DEMO or "demo" not in acc.server.lower():
        mt5.shutdown()
        sys.exit("not logged in to the named demo account - nothing reported")
    since = dt.datetime.strptime(a.since, "%Y-%m-%d")
    now = dt.datetime.now() + dt.timedelta(days=1)
    deals = mt5.history_deals_get(since, now) or ()
    positions = mt5.positions_get() or ()
    rows = {}

    def row(magic, symbol):
        name = MAGIC.get(magic, f"other ({magic})" if magic else "manual")
        return rows.setdefault((name, symbol), {"closed": 0, "wins": 0, "realised": 0.0, "open": 0, "open_pl": 0.0, "lot": 0.0, "opened": None})
    pos_magic = {}
    for d in deals:
        if d.type not in (mt5.DEAL_TYPE_BUY, mt5.DEAL_TYPE_SELL):
            continue
        if d.entry == mt5.DEAL_ENTRY_IN:
            pos_magic[d.position_id] = d.magic
            r = row(d.magic, d.symbol)
            r["lot"] = d.volume
        elif d.entry == mt5.DEAL_ENTRY_OUT:
            r = row(pos_magic.get(d.position_id, d.magic), d.symbol)
            pl = d.profit + d.swap + d.commission + d.fee
            r["closed"] += 1
            r["wins"] += pl > 0
            r["realised"] += pl
    for p in positions:
        r = row(p.magic, p.symbol)
        r["open"] += 1
        r["open_pl"] += p.profit + p.swap
        r["lot"] = p.volume
        r["opened"] = dt.datetime.fromtimestamp(p.time)
    days = max(1, (dt.datetime.now() - since).days)
    peak = max(a.start_balance, acc.balance)
    dd = 100 * (1 - acc.equity / peak)
    L = [f"# MT5 demo journal, {dt.date.today()}", "",
         f"Account {acc.login} on {acc.server} (demo). Balance {acc.balance:,.2f}, equity {acc.equity:,.2f}, "
         f"margin in use {acc.margin:,.2f}. Running {days} day(s) since {a.since}.", "",
         f"**Drawdown rule:** equity is {max(0.0, dd):.2f}% below the peak balance of {peak:,.2f}; the pause line is {a.pause_dd:.0f}%. "
         + ("**BREACHED - switch Algo Trading off and review before resuming.**" if dd >= a.pause_dd else "Not breached."), "",
         "| Advisor | Symbol | Lot | Closed | Wins | Realised USD | Open | Open USD | Backtest pace: trades/yr | Backtest avg trade at this lot | Note |",
         "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for (name, sym), r in sorted(rows.items()):
        bt = BACKTEST.get((name, sym))
        pace = avg = note = ""
        if bt:
            net, n, yrs = bt
            pace = f"{n / yrs:.1f}"
            scale = (r["lot"] or 0.01) / BACKTEST_LOT
            avg_bt = net / n * scale
            avg = f"{avg_bt:+.2f}"
            if r["closed"] >= 5:
                live_avg = r["realised"] / r["closed"]
                note = "in line with backtest" if live_avg >= 0.5 * avg_bt else "running below half the backtest average: review"
            else:
                note = f"too few closed trades to compare (need 5, about {5 / (n / yrs):.1f} years at backtest pace)"
        L.append(f"| {name} | {sym} | {r['lot']:.2f} | {r['closed']} | {r['wins']} | {r['realised']:+.2f} | {r['open']} | {r['open_pl']:+.2f} | {pace} | {avg} | {note} |")
    attached = {(n, s) for (n, s) in BACKTEST}
    idle = sorted(attached - set(rows))
    if idle:
        L += ["", "No trade yet from: " + ", ".join(f"{n} on {s}" for n, s in idle) + "."]
    L += ["", "## How to read this",
          "- These rules trade a few times a year per symbol, so weeks of results say little. The table is for spotting",
          "  drift (far more trades than the backtest pace, or losses several times the backtest average), not for judging profit.",
          "- Backtest figures are from long-only runs on mostly rising markets and scale linearly with lot size.",
          "- Demo fills are not real fills; spreads and slippage on a real account can be worse.", ""]
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, f"journal-{dt.date.today()}.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(L))
    mt5.shutdown()
    print("\n".join(L))
    print("\nwritten", path)


if __name__ == "__main__":
    main()
