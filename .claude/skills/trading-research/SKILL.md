---
name: trading-research
description: The house method for judging a trading strategy on this workstation - find the idea, check whether it already has a verdict, test it with the scripted pipeline (stress test, rolling walk-forward, regime tags, trial counting, pass/fail gate), record a fixed-format report and rank. Use this whenever the user asks to test, backtest, optimise, compare, rank, re-judge or "experiment" with strategies or bots; mentions IBKR, Alpaca, Headway candles, OpenBB, TradingAgents, Qlib, gs-quant, the Yangu catalogue, the strategy register, JJ Simon / S1-S6, TC001, ALG-01/02, NASOSv5 or the trading-research repo; or asks what the research has shown so far. For running the MT5 Strategy Tester use mt5-strategy-tester; for demo/paper trading, journals and account status use trading-trials.
---

# Trading research

**idea → existing verdict? → scripted test → fixed report → rank → hand survivors to trading-trials**

The user gives short instructions ("proceed", "both", "test the others"). Pick the
sensible reading, state the assumption, keep going. Lead every report with the
finding, then one table, then what was not verified.

## Ground rules
Several accounts here hold real money. Research itself only reads data, but:
1. Real-money accounts are read-only for you; say which account a tool is on.
2. Secrets are the user's: never type, print or ask for passwords or API keys.
3. No promises and no personal advice; you are not a licensed adviser.
4. Ask before large downloads and deletions; disclose side effects.

## 1. Find the idea and where it stands
Most ideas already have a verdict. Look in `references/strategy-sources.md`
before testing; platform reach and pitfalls are in `references/platforms.md`.

## 2. Test with the pipeline, not by hand
`references/research-method.md` explains each step and why it exists. The scripts
apply it the same way every time:

- `scripts/run_review.py OUT_DIR [--symbols ...]` puts the six rule strategies
  through the whole pipeline on Headway daily candles and writes `summary.md`,
  `results.json` and one page per strategy x symbol in `reports/`.
- `scripts/research_kit.py` is the library behind it: `backtest` (next-open
  fills, spread and swap, optional volatility sizing and drawdown stop),
  `walk_forward` (rolling folds with an embargo gap), `regime`, `deflated_sharpe`
  and `gate`. Import it for any new rule instead of writing a fresh backtest.
- `scripts/judge_tester.py RESULTS_DIR DATA_DIR OUT_MD` applies the gate to
  command-line Strategy Tester results (per-trade, pooled per advisor, with a
  doubled-cost figure that charges swap twice plus one extra spread).
- `scripts/rejudge.py BACKTESTS_DIR OUT_MD` re-applies the gate to recorded trade
  files (JJ Simon, TC001, the Headway sweep, MT5 tester totals).

For a new rule: add a function to `STRATEGIES` in `research_kit.py` and re-run the
review. For results that came from somewhere else (a tester report, a trade CSV),
call `gate()` and `deflated_sharpe()` on them rather than judging by eye.

Order of work, which is also the order of the report:
1. untuned defaults over the full period, beside buy-and-hold;
2. **stress test**: parameters at 50/75/125/150% and costs at 1.5x and 2x. A rule
   that is positive at only one setting stops here;
3. **rolling walk-forward**: tune on 756 bars, skip 5, trade the next 252, roll;
4. **regime tags**: each fold marked rising, falling or flat, with the market's
   own return beside the strategy's;
5. **count the trials**: deflated Sharpe with every strategy x symbol (and every
   variant tried) counted. Below 0.95 the result is not distinguishable from the
   best of that many lucky draws;
6. **gate**: PASS, FAIL or INCONCLUSIVE, printed by `gate()` with its reasons.

## 3. Record
Reports go under `C:\OpenBB\trading-research\backtests\<topic>\` using the page
layout `run_review.py` writes (Verdict, Setup, Results, Stress test, Sizing,
Walk-forward folds, By regime, Not covered). Keep the headings so results from
different sessions line up. Commit and push only when asked.

## 4. Rank
Verdict first (PASS > INCONCLUSIVE > FAIL), then consistency across symbols and
regimes, then out-of-sample Sharpe against buy-and-hold, then drawdown. Say when a
ranking is biased because candidates were chosen on the same data.

## Standing verdicts (12 Dec 2026)
Nothing has passed the gate. Details and numbers are in
`references/research-method.md`; re-open a settled item only with new data.
