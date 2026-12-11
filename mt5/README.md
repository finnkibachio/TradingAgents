# MT5 expert advisors (Headway terminal)

Written 2026-12-11 from the source files themselves. This describes what the code does; it is not a
recommendation to trade any of it.

## What exists

Four custom expert advisors (EAs), all written in MQL5 for MetaTrader 5.

| EA | Type | Rule in one line | Magic number |
| --- | --- | --- | --- |
| `EmaCross` | Trend following | Long while EMA(12) is above EMA(26) | 26121201 |
| `SmaCross` | Trend following | Long while SMA(10) is above SMA(30) | 26121202 |
| `MacdCross` | Trend following | Long while the MACD line is above its signal line | 26121203 |
| `RsiReversion` | Mean reversion | Buy when RSI(14) closes below 30, exit above 50 | 26121204 |

Where they live:

- **Source of record:** `mt5/` in the repo `https://github.com/finnkibachio/TradingAgents` (branch `main`).
- **Installed copy:** `%APPDATA%\MetaQuotes\Terminal\0A509A325471F5C180C55A7585ABD80D\MQL5\Experts\`,
  which is the data folder of `C:\Program Files\Headway MT5 Terminal`. All four `.mq5` files there are
  byte-identical to the repo, and each has a compiled `.ex5` beside it.

Nothing in the code is specific to Headway. The EAs use only standard MT5 functions and run on any MT5
broker. No other custom EAs are installed in that terminal.

Not included here: the Headway account connector used by the AI assistant (settings in
`%USERPROFILE%\.headway-mcp`). It places and reads orders on request; it is not a strategy and it holds
account credentials, so it is not documented or shared.

## How all four behave

The four files share the same structure; only the signal differs.

- **One decision per bar.** The signal is read from the last closed bar and acted on at the first tick of
  the next bar. The bar size is whatever timeframe the chart is on.
- **One position per EA per symbol.** Each EA only looks at positions carrying its own magic number, so
  several EAs can run on the same account without touching each other's trades.
- **Long-only by default.** With `InpAllowShort = false` the EA is either long or flat.
- **Fixed size.** Every position is `InpLots` (default 0.01), rounded down to the symbol's volume step.
  Size does not scale with balance.
- **No stop loss and no take profit by default.** The only exit is the strategy's own exit signal, unless
  `InpStopLossPoints` is set. There is never a take profit.
- **Close before open.** When the signal flips, the old position is closed first; the new one opens only
  once nothing is left.
- **Retries inside the bar.** If an order is refused for a reason that may pass (market closed, no prices,
  requote, timeout, no connection), it is retried once a minute within the same bar. Other refusals are
  skipped until the next bar.
- **Real-account guard.** On a real-money account the EA refuses to start and shows an alert unless
  `InpAllowRealAccount` is set to `true`. Demo accounts and the Strategy Tester are not restricted.
- **Needs Algo Trading on.** With the terminal's Algo Trading button off, the EA does nothing.

## Inputs common to all four

| Input | Default | Meaning |
| --- | --- | --- |
| `InpAllowShort` | `false` | Also take the short side |
| `InpLots` | `0.01` | Fixed volume per position, in lots |
| `InpStopLossPoints` | `0` | Stop loss distance in points; 0 means none. Never set closer than the broker's minimum |
| `InpMaxSpreadPoints` | `0` | Skip a new entry when the spread is wider than this; 0 means no limit |
| `InpSlippagePoints` | `20` | Largest accepted price deviation, in points |
| `InpMagic` | see table above | Identifier for this EA's positions |
| `InpAllowRealAccount` | `false` | Must be `true` before the EA will trade a real-money account |

## The strategies

### EmaCross

- **Long** when EMA(`InpFastPeriod`) is above EMA(`InpSlowPeriod`) on the last closed bar.
- **Otherwise** flat, or short when `InpAllowShort` is on.
- Inputs: `InpFastPeriod = 12`, `InpSlowPeriod = 26`. The slow period must be longer than the fast one.
- Waits for at least 3 x slow period + 2 bars of history before trading.

### SmaCross

- Same as EmaCross, using simple moving averages.
- Inputs: `InpFastPeriod = 10`, `InpSlowPeriod = 30`.
- Waits for at least slow period + 2 bars of history.

### MacdCross

- MACD line = EMA(fast) - EMA(slow). Signal line = EMA of the MACD line over `InpSignalPeriod`.
- **Long** when the MACD line is above the signal line on the last closed bar; otherwise flat (or short).
- Inputs: `InpFastPeriod = 12`, `InpSlowPeriod = 26`, `InpSignalPeriod = 9`.
- The signal line here is an exponential average. MT5's built-in MACD indicator uses a simple average, so
  the indicator drawn on a chart will not match this EA's signal line exactly.
- Waits for at least 3 x slow period + 10 x signal period + 2 bars of history.

### RsiReversion

- **Buy** when RSI closes below `InpOversold`. **Exit** when RSI closes above `InpExit`.
- With `InpAllowShort`: **sell** when RSI closes above `InpOverbought`, exit below 100 - `InpExit`.
- Inputs: `InpRsiPeriod = 14`, `InpOversold = 30`, `InpOverbought = 70`, `InpExit = 50`.
- Between an entry and its exit signal the position is simply held.
- This one buys into falling prices. With no stop set, a position stays open for as long as RSI remains
  below the exit level, however far price falls.
- Waits for at least 5 x RSI period + 2 bars of history.

## Install on another machine

1. In MT5, open **File > Open Data Folder**.
2. Copy the four `.mq5` files from the repo's `mt5/` folder into `MQL5\Experts\`.
3. Open MetaEditor (F4), open each file and press **F7** to compile. The result should be 0 errors, and a
   matching `.ex5` file appears beside each source file.
4. Back in MT5, right-click **Expert Advisors** in the Navigator and choose **Refresh**.

## Test before running

1. Open the Strategy Tester (**Ctrl+R**) and pick the EA, a symbol and a timeframe.
2. Set **Modelling** to **1 minute OHLC** or **Every tick**. Do not use **Open prices only**: the
   in-bar retries need ticks to run on, and on a daily chart some markets open after the bar does.
3. Set the inputs, run, and read the report and the Journal tab.

## Run on a chart

1. Open a chart of the symbol on the timeframe the EA should decide on.
2. Drag the EA from the Navigator onto the chart.
3. On the **Common** tab, tick **Allow Algo Trading**. On the **Inputs** tab, set the values.
4. Turn on the **Algo Trading** button in the toolbar.
5. Watch the **Experts** tab for the EA's messages. Each message starts with the EA's name.

To stop an EA, remove it from the chart or turn Algo Trading off. Stopping an EA does not close the
position it holds; close that by hand if needed.

Use a demo account first. To run on a real-money account, `InpAllowRealAccount` has to be set to `true`
by the person attaching the EA.

## Relation to the Python backtests

Each EA mirrors a rule of the same name in `%USERPROFILE%\.ibkr-mcp\strategies.py` (`ema_cross`,
`sma_cross`, `macd`, `rsi_reversion`), which is the backtester used with the Interactive Brokers
connector. That file also has `bollinger_reversion` and `donchian_breakout`, which have no MT5 version.

Live results will differ from those backtests because:

- the EA trades a fixed lot, where the backtest invests the whole balance;
- real spread, slippage and overnight swap all apply;
- MT5 seeds its moving averages differently, so the first bars after start can differ slightly.

## Known limits

- No take profit, no trailing stop, no position sizing by risk, no daily loss limit.
- No session or news filter; the only entry filter is the optional maximum spread.
- Two EAs on the same symbol hold separate positions, which only works on a hedging account. On a netting
  account their positions would merge.
- The magic numbers must stay different from each other, and from any other EA on the account.
- No backtest results or live performance are recorded in the repo, so none are quoted here.
