---
name: mt5-strategy-tester
description: Run MetaTrader 5 Strategy Tester backtests for expert advisors on this workstation, from the command line where possible and through the terminal window otherwise, then read and verify the results. Use this whenever the user asks to test, backtest or re-run an EA, expert advisor, robot or bot "in the strategy tester", names an MT5 advisor (EmaCross, SmaCross, MacdCross, RsiReversion, ExpertMACD, ExpertMAMA, ExpertMAPSAR, MACD Sample, Moving Average, any of the Free Robots), asks for tester settings, inputs, reports or logs, or wants MT5 chart tabs or tester logs tidied up.
---

# MT5 Strategy Tester

Tester runs are simulations: nothing reaches the broker, so they are safe on any
login. What is not safe is the terminal they run in, so read the rules first.

## Ground rules
1. The everyday terminal (`C:\Program Files\Headway MT5 Terminal`) may be logged
   in to a real account and may have advisors running on charts. Never close it,
   never attach or remove advisors there as part of a test, never touch Algo Trading.
2. Never type or copy an account password. If a terminal needs a login, the user
   signs in; a tester-only copy should hold a **demo** login only.
3. Deleting logs or reports needs the user's yes. Disclose anything left changed.

## Route A (preferred): command line
`scripts/mt5_cli_tester.py` writes the tester config, launches a **portable,
tester-only copy** of MT5 with `ShutdownTerminal=1`, waits for it to exit and
parses the report (net profit, profit factor, drawdown, Sharpe, trades, win rate).

```
python scripts/mt5_cli_tester.py --terminal C:/OpenBB/mt5-tester --expert EmaCross \
    --symbol XAUUSD --period Daily --set InpLots=0.1 --out <results dir>
```

- The copy lives at `C:\OpenBB\mt5-tester` (program files, Headway-Demo symbols
  and history for XAUUSD, USDJPY, US500, EURUSD, the advisors; no saved login).
- The copy holds a saved **demo** login (the user signed in on 12 Dec 2026). If
  a run ends with "tester not started because the account is not specified",
  the login is gone: start the copy with `/portable`, let the user sign the demo
  account in with "Save password" ticked, then close it. Check the window title
  shows the demo login before closing; never type the password.
- A run takes about 12 seconds on daily bars. Results with `--out` include
  `trade_list` (every closed trade with profit, swap, commission), which is what
  the trading-research `judge_tester.py` needs.
- Use `--from 2015.01.01` on Headway-Demo symbols. Older gold history is 41%
  quality and a full-history run on it lost the whole deposit; report
  `history_quality` beside results (US500 is about 55%).
- Swap matters: on gold it took about 10,000 USD from an 0.1-lot trend run over
  12 years. Always look at the swap column, not only net profit.
- The script refuses a path under Program Files and refuses to run while the
  copy is already open. It deletes any stale report before a run and fails if no
  new report appears, so an old result can never be read as a new one.
- New or changed advisors must be copied into the copy's `MQL5\Experts`.
- Model 1 (one-minute OHLC) matches the earlier runs; model 4 (real ticks) is
  slower and needs tick history.
- For a batch, loop the script; one run at a time (one copy, one data folder).

## Route B (fallback): the terminal window
When the copy has no login, or the user wants to watch, drive the everyday
terminal's tester panel with computer use. Procedure and known behaviours are in
`references/strategy-tester.md`. Always verify runs from the log with
`scripts/tester_log_summary.py [LOG] [--offset N]`: Start clicks are sometimes
ignored, and a notification over the window can send a click to the wrong place.

## Settings that keep results comparable
10,000 USD deposit, 1:100, one-minute OHLC, entire history, default inputs unless
the symbol's minimum lot forces a change (0.1 on Headway-Real names like
`XAUUSD.`, 0.01 on Headway-Demo names like `XAUUSD`). Re-check the deposit after
any restart. Report rejection counts ("Market closed", "Invalid stops") beside
results; stock advisors lose most of their signals to them on daily bars.

## After the runs
Hand the numbers to the trading-research skill's `gate()` for a verdict: a tester
total without trade count, drawdown and a doubled-cost run is INCONCLUSIVE at best.
Watch log size (an advisor that runs out of money can write tens of GB) and the
100-chart limit; `references/strategy-tester.md` covers both.
