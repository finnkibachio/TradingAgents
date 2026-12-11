---
name: trading-trials
description: Run and watch trials of strategies that survived research - MT5 demo-account trades and advisors, shadow paper tests, the demo journal and post-mortem, position sizing and drawdown-pause rules, and account status checks on Headway, IBKR or Alpaca. Use this whenever the user asks for the status of an account or bot, wants a sample or demo trade, wants advisors or a watcher run "in the background", asks how the demo or paper test is doing, wants a journal, digest or post-mortem, or asks about lot size, risk per trade or when to stop a trial.
---

# Trading trials

A trial answers one question: does the strategy behave live the way its backtest
said? It is practice, never proof, and never on real money.

## Ground rules
1. **Know the account before any action that could trade**, in the same turn:
   `hw_status`, `ib_status` or the Alpaca account call. Paper/real tells: MT5
   server name and `account_type`; IBKR ids `DU…` paper, `U…` live; Alpaca keys
   `PK…` paper, `AK…` live. The user switches accounts between turns.
2. **Real-money accounts are read-only for you.** No orders, closes, changes,
   advisor attaches or transfers, even when asked. Explain how the user does it.
3. **Demo and paper orders need the user's explicit request each time**, at the
   smallest size.
4. **Passwords and trading switches are the user's** (login dialogs, the Algo
   Trading button, enable-trading flags). If a call for one is denied, do not
   route around it; give the clicks and carry on.
5. **No promises, no personal advice.** A "profitable trade" cannot be promised.

## Status check
Call status, account and positions together and answer in one line first: which
account, equity against balance, what is open. Say when quotes are stale (weekend)
and when a bot is hosted elsewhere and only its dashboard can be read.

## MT5 demo
- **Sample trade:** preview with `hw_place_order` (no `confirm`) to see margin,
  then place. If Algo Trading is off the API cannot send; use the terminal's New
  Order window (F9) rather than changing the setting.
- **Exit rule in the background:** `scripts/exit_watch.py LOGIN TICKET LOG` closes
  one named demo ticket once profit + swap + commission is above zero, then
  exits. It does nothing on any other account.
- **Advisors in parallel:** one chart per advisor per symbol on the tested
  timeframe, default inputs. Check each attach dialog's title (advisor, symbol,
  timeframe) before OK; confirm from the Experts log and `hw_positions`. The
  advisors refuse real accounts (`InpAllowRealAccount = false`). They run inside
  MT5: they outlive the chat but stop when MT5 closes or the PC sleeps.

## Sizing and when to pause
The 12 Dec 2026 review measured both ideas on 20 years of daily data:
- **Volatility sizing** (size = target volatility / recent volatility) did not
  raise risk-adjusted return; it mostly scaled the result down. Use it to make
  symbols comparable (gold, yen and an index at "0.01 lot" are very different
  bets), not as an edge.
- **A drawdown stop on the strategy** cut maximum drawdown from about 37% to
  about 16% but removed the return as well: trend rules earn their profit in the
  recovery. Do not add one to the advisors.
- **So the pause rule sits at account level**, as a trial rule rather than a
  strategy rule: if equity falls 10% below the starting balance or the peak, the
  trial is paused and reviewed. `demo_journal.py` checks it; pausing is the
  user's click on Algo Trading.
- Write the review and stop rules at the start of a trial (review after N months
  or trades, stop at X% drawdown, pass at profit factor Y) so they cannot be
  argued with later.

## Journal and post-mortem
`scripts/demo_journal.py DEMO_LOGIN OUT_DIR` (read-only, demo-only) writes a dated
page to `C:\OpenBB\trading-research\paper-trading\mt5-demo\`: per advisor and
symbol, closed trades, wins, realised and open profit, set against the backtest's
pace and average trade at the same lot size, plus the drawdown rule. Run it
weekly, or whenever the user asks how the demo is doing. These rules trade a few
times a year per symbol, so the journal is for spotting drift (many more trades
than the backtest pace, losses several times its average), not for judging profit.

## Shadow paper tests
For anything research passed without a broker in the loop: a script that logs the
trades the rule would have taken from public prices to a ledger, with fixed
notional sizes and the written review rules above. Keep script, ledger and any
schedule target in `C:\OpenBB\trading-research\paper-trading\`, never in a session
scratch folder (those are deleted with the session).
