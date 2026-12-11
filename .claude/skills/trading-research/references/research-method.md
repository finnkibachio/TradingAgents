# Research method

The point of the method is to stop a lucky backtest from being mistaken for an
edge. Every rule below was added after a result looked better than it was.

## Before running anything: write the test down
State, in the plan or report, before seeing results:
- the exact rule and which variants count (e.g. only S2a/S3a could trigger
  "Proceed" in Experiment 1);
- the split: in-sample and out-of-sample periods fixed by date;
- the pass gate. The gate used for intraday rules: **at least 250 out-of-sample
  trades, at least +0.05R net per trade, and mean minus two standard errors above
  zero**. Results that meet neither pass nor fail are "Inconclusive", not a pass;
- what will be done on a pass (shadow paper test) and on a fail (stop).

## Running it
1. **Defaults first, untuned.** Record that result even if tuning follows.
2. **Tune on the first half, judge on the second.** A filter chosen in-sample is
   tested once out-of-sample, then left alone.
3. **Costs.** Use the real spread or commission for that venue (0.025R per trade
   on MNQ; about 0.10R on the Headway NAS100 CFD; 0.1% per trade for daily
   equity rules; half the quoted spread per side for Headway candles), then
   repeat at doubled costs.
4. **Benchmarks.** Buy-and-hold over the same period beside every result. For
   event studies, placebo dates.
5. **Conservative fills.** A bar that touches both stop and target counts as a stop.
6. **Robustness.** A small grid around the settings; a rule that only works at
   one setting has not passed.
7. **Report the denominator.** Trades, sessions, number of variants tried. With
   144 runs, a few Sharpe ratios above 1 are what chance produces.

## Data order of preference
Broker data for the instrument → a validated proxy → free data (Yahoo,
Dukascopy, Binance). Ask before each large download, say which source each
number came from, and list what the data cannot show (swap, expired futures,
survivorship, history quality in the MT5 tester).

## Recording
A markdown report with the verdict in its first line, plus the trade file and
workbook behind it, under `C:\OpenBB\trading-research\backtests\<topic>\`. Update
the register's status for the item. Correct earlier numbers explicitly when a
later check contradicts them.

## Shadow paper tests
For anything that passes: a script that reads public prices on a schedule, logs
the trades the rule would have taken to a ledger CSV and a running markdown
summary, with fixed notional sizes. Write the review and stop rules at the start
(review after N months or trades, stop at X% drawdown, pass at profit factor Y).
No broker orders are involved. Keep the script and ledger in
`trading-research\paper-trading\`, not in a session scratch folder, and check
that any schedule still points at the permanent copy.

## The gate for daily rules
Trades are pooled across symbols, out-of-sample walk-forward trades only, each
expressed in R = one day's typical move of its symbol. PASS needs at least 250
trades, mean at least +0.05R, mean minus two standard errors above zero, still
positive at doubled costs, and a deflated Sharpe of at least 0.95 with every
strategy x symbol combination counted as a trial. `gate()` prints the verdict
and its reasons; do not soften an INCONCLUSIVE into a pass in prose.

## Standing verdicts (review of 12 Dec 2026)
Source: `C:\OpenBB\trading-research\backtests\review-2026-12-12\` (`summary.md`,
`other-families.md`, 36 per-test pages). Re-open an item only with new data.

| Item | Verdict | Why |
|---|---|---|
| ema_cross, sma_cross (daily, 6 symbols, ~20 yrs) | INCONCLUSIVE | positive out-of-sample trade mean that survives doubled costs, but deflated Sharpe 0.62-0.69 once 36 trials are counted; beat buy-and-hold on 1 of 6 symbols; lost on EURUSD and GBPUSD |
| donchian_breakout | INCONCLUSIVE | positive but the band spans zero |
| rsi_reversion | INCONCLUSIVE | 168 trades, band spans zero |
| macd, bollinger_reversion | FAIL | negative at doubled costs |
| JJ Simon S1-S6 | FAIL | every variant negative or negative at doubled costs; S3b on NDX is the lone INCONCLUSIVE at +0.03R |
| TC001 | INCONCLUSIVE | 332 trades, +0.62% a trade, band above zero and survives doubled costs, but deflated Sharpe is low if all 154 register items count as trials; still the best-supported result |
| Headway 144-run sweep | no edge shown | best Sharpe 1.45 against about 2.0 expected from the best of 144 lucky runs |
| MT5 custom advisors (command-line tester, daily 2015-2026, per-trade; `mt5-tester-cli.md`) | EmaCross, SmaCross, RsiReversion INCONCLUSIVE; MacdCross FAIL | under 250 trades each; MacdCross negative at doubled costs. On gold, overnight swap took about 10,000 USD of a 0.1-lot run and every trend advisor turns negative there when costs are doubled |
| ExpertMAPSAR, ExpertMAMA, MACD Sample, ExpertMAPSARSizeOptimized, Free Robots | FAIL | wiped out or lost on most symbols |

What the review added to the picture:
- **The trend rules are a regime bet.** In rising folds they made about +27% a
  fold against +42% for the market; in falling folds about -5% against -19%; in
  flat folds they lost about 2%. They cut losses in falls and give up a third of
  the gains in rises; on flat currency pairs they bleed.
- **Stress test:** on EURUSD and GBPUSD no setting was positive; on gold, yen,
  US500 and bitcoin every setting was. The split is by market, not by parameter.
- **Sizing:** volatility targeting left Sharpe unchanged; a 15% drawdown stop
  halved drawdown and removed the return.
- **Overall:** nothing has passed the gate.
