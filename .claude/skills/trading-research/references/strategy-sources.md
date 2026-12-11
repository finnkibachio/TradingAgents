# Strategy sources, names and status

Look an idea up here before testing it. Status is as of 12 Dec 2026; the files
named are the source of truth. Scripted verdicts are in `research-method.md`.

| Name | What it is | Where | Status |
|---|---|---|---|
| Yangu Trading Strategy Catalogue | 17 strategies from the Yangu team | `trading-research\docs` (xlsx; original in Downloads) | its own headline: nothing has passed out-of-sample |
| Trading Strategy Research Register | 154 ideas in streams (CF Chart Fanatics, QC QuantConnect, TC, SMB, MAC macro, FV, TO, ALG, HP, SA, MM) | `Trading_Strategy_Research_Register.csv`, ranked workbook in `trading-research\backtests\strategy-register-and-alg-paper` | 111 tested; promising: FV-2, ALG-01, ALG-02, MAC-01, SA-05; all 25 intraday rules failed on hourly bars |
| S1-S6, "JJ Simon" | NY-open rules on NQ/MNQ 1-minute bars (S2a displacement reversion, S3a break-of-structure reversion, b/c variants, S4 news, S5 failed-open fade, S6 trend day) | `trading-research\backtests\jj-simon-and-headway`, `ndx-experiments` | failed; do not re-run without real futures data |
| C1-C6 | the JJ rules ported to Binance spot | same | rejected on costs |
| TC001 | SPY pullback: buy after a 7-day-low close above the 200-day average, sell after a 7-day-high close | `trading-research\backtests\tc001`; `%USERPROFILE%\Claude Code\Strategy inventory` | forward test |
| FV-1…FV-6 | the IBKR built-ins: sma_cross, ema_cross, rsi_reversion, bollinger_reversion, donchian_breakout, macd | `~/.ibkr-mcp/strategies.py` | FV-2 (EMA 12/26) passed every register check |
| EmaCross, SmaCross, MacdCross, RsiReversion | MT5 advisors built from the four best built-ins | `C:\OpenBB\TradingAgents\mt5` | running on the Headway demo account, 0.01 lot, daily XAUUSD/USDJPY/US500 (started 11 Dec 2026) |
| MetaQuotes stock experts | 4 Advisors, 2 trading Examples, 28 Free Robots shipped with MT5 | terminal's `MQL5\Experts` | no edge in tester; ExpertMAPSARSizeOptimized and the DarkCloud PiercingLine family are the worst |
| ALG-01 CombinedBinHAndCluc, ALG-02 UniversalMACD | Freqtrade crypto bots, 5-minute | `trading-research\backtests\strategy-register-and-alg-paper`, `paper-trading` | shadow paper test |
| NASOSv5 | Freqtrade bot hosted by Yangu, **live on Binance with real money**, not on this PC | dashboard only | read-only for you; was losing with stuck positions at the 11 Dec review |

## Reading a request
- "the strategies on GitHub" → the fork has only the MT5 advisors; the rule
  definitions are in `~/.ibkr-mcp/strategies.py`.
- "the strategies that passed" → the register's promising list above.
- "the other JJ Simon strategies" → the S-family variants not yet run on that venue.
- "the best four" → the four custom MT5 advisors.
When a name is not in this table, search the register CSV and the
`trading-research\docs` folder before asking the user.
