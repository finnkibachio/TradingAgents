# Driving the MT5 Strategy Tester

The tester has no API here, so it is operated through the "Headway MT5" window
with computer use. Screen coordinates change with window size and panels, so take
a screenshot at the start of each session and locate the controls again; the
procedure below is what stays the same.

## Setup once per session
1. `open_application` "Headway MT5"; View → Strategy Tester (Ctrl+R) if the panel
   is hidden. A stray double-click on its title bar collapses it; double-click the
   title again to restore.
2. Settings tab: Expert, Symbol, timeframe, Date = Entire history, Modelling =
   1 minute OHLC. Scroll the settings down to reach Deposit (10,000) and Leverage.
3. After any MT5 restart, re-check Deposit and the timeframe.

## Choosing the expert quickly
The Expert drop-down is a tree: Advisors (4), Examples, then Free Robots (28, in
seven families x CCI, MFI, RSI, Stoch). Click the drop-down, press Home, then Down
N times and Return. Opening the drop-down again starts at the current item, so
Down/Up moves relative to it; zoom on the Expert field to confirm the name before
pressing Start.

## Changing the symbol
Click the Symbol field, End, Backspace until empty, type the exact name for the
logged-in server, Return, then click empty space in the settings area to commit.

## Inputs
Inputs tab → double-click the Value cell → Ctrl+A → type → Return. Restore any
input you changed for a one-off run and say so in the report.

## Running and verifying
- Click Start; the button turns into Stop and a progress bar fills. Daily-bar runs
  take seconds; hourly runs with thousands of trades take minutes.
- A Start click is sometimes a no-op, most often the first one after changing the
  expert. Waiting and clicking a second time is harmless once the first run ended.
- After each batch run `scripts/tester_log_summary.py` and compare the list of
  (symbol, expert) pairs with what you intended. Re-run the gaps one at a time.
- The Backtest tab has profit factor, drawdown, Sharpe and win rate; the log only
  has final balance and deals. Say which source a figure came from.

## Known behaviours
- Each visual run can add a chart tab; at 100 tabs MT5 logs "open charts limit
  reached". Close them in bulk from Window → More Windows (select the first tester
  chart, Shift+End, Close). Leave the user's own charts alone.
- Stock advisors send orders at the 00:00 daily bar open and get "Market closed";
  ExpertMACD's default 50/20-point stops also give "Invalid stops" on gold and
  indices. Report rejection counts beside the results.
- Logs live under `%APPDATA%\MetaQuotes\Tester\<id>\Agent-127.0.0.1-3000\logs\`
  and `%APPDATA%\MetaQuotes\Terminal\<id>\Tester\logs\`, UTF-16LE, one file per day.
- A system notification over the window makes clicks fail with "desktop shell is
  frontmost". Wait for it to go or ask for access to dismiss it, and never click
  through it: the click can land on Start.
