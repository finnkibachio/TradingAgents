"""Research kit: one honest pipeline for a rule-based strategy on daily bars.

Used by run_review.py. numpy only (no pandas).

What it provides
- six rule families (same definitions as ~/.ibkr-mcp/strategies.py) as functions
  of parameters -> target position per bar in {-1, 0, +1};
- a backtest that acts at the NEXT bar's open, charges half the spread per side
  plus swap per night, and can size positions by volatility and pause on drawdown;
- stress test: parameters at 50-150% of baseline, costs at 1x / 1.5x / 2x;
- rolling walk-forward: tune on a train window, trade the next test window,
  with an embargo gap between them;
- regime tagging of the test period (rising / falling / flat);
- Deflated Sharpe Ratio (Bailey & Lopez de Prado) to discount for trials;
- the pre-registered gate -> PASS / FAIL / INCONCLUSIVE.
"""
from __future__ import annotations

import math
from itertools import product

import numpy as np

TRADING_DAYS = 252


# ----------------------------------------------------------------- indicators
def sma(x, n):
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        c = np.cumsum(np.insert(x, 0, 0.0))
        out[n - 1:] = (c[n:] - c[:-n]) / n
    return out


def ema(x, n):
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    k = 2.0 / (n + 1)
    out[n - 1] = x[:n].mean()
    for i in range(n, len(x)):
        out[i] = x[i] * k + out[i - 1] * (1 - k)
    return out


def rsi(c, n=14):
    out = np.full(len(c), np.nan)
    if len(c) <= n:
        return out
    d = np.diff(c)
    g, l = np.maximum(d, 0), np.maximum(-d, 0)
    ag, al = g[:n].mean(), l[:n].mean()
    out[n] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    for i in range(n + 1, len(c)):
        ag = (ag * (n - 1) + g[i - 1]) / n
        al = (al * (n - 1) + l[i - 1]) / n
        out[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    return out


def rolling_std(x, n):
    out = np.full(len(x), np.nan)
    for i in range(n - 1, len(x)):
        out[i] = x[i - n + 1:i + 1].std()
    return out


def atr(h, l, c, n=14):
    tr = np.maximum(h[1:] - l[1:], np.maximum(abs(h[1:] - c[:-1]), abs(l[1:] - c[:-1])))
    tr = np.insert(tr, 0, h[0] - l[0])
    return sma(tr, n)


# ------------------------------------------------------------------ strategies
# Each returns the position wanted AFTER bar i closes (+1 long, 0 flat, -1 short).
def _hold(sig_long, sig_exit, n):
    pos, out = 0, np.zeros(n)
    for i in range(n):
        if pos == 0 and sig_long[i]:
            pos = 1
        elif pos == 1 and sig_exit[i]:
            pos = 0
        out[i] = pos
    return out


def s_sma_cross(b, fast=10, slow=30):
    f, s = sma(b["c"], fast), sma(b["c"], slow)
    return np.where(np.isnan(s), 0, np.where(f > s, 1, 0)).astype(float)


def s_ema_cross(b, fast=12, slow=26):
    f, s = ema(b["c"], fast), ema(b["c"], slow)
    return np.where(np.isnan(s), 0, np.where(f > s, 1, 0)).astype(float)


def s_macd(b, fast=12, slow=26, signal=9):
    m = ema(b["c"], fast) - ema(b["c"], slow)
    ok = ~np.isnan(m)
    sig = np.full(len(m), np.nan)
    if ok.sum() > signal:
        sig[ok] = ema(m[ok], signal)
    return np.where(np.isnan(sig), 0, np.where(m > sig, 1, 0)).astype(float)


def s_rsi_reversion(b, period=14, oversold=30, exit_level=50):
    r = rsi(b["c"], period)
    return _hold(r < oversold, r > exit_level, len(r))


def s_bollinger_reversion(b, period=20, k=2.0):
    m, sd = sma(b["c"], period), rolling_std(b["c"], period)
    return _hold(b["c"] < m - k * sd, b["c"] > m, len(m))


def s_donchian_breakout(b, entry=20, exit_n=10):
    n = len(b["c"])
    hi, lo = np.full(n, np.nan), np.full(n, np.nan)
    for i in range(entry, n):
        hi[i] = b["h"][i - entry:i].max()
    for i in range(exit_n, n):
        lo[i] = b["l"][i - exit_n:i].min()
    return _hold(b["c"] > hi, b["c"] < lo, n)


STRATEGIES = {
    # name: (function, baseline params, which params are lengths to stress/tune)
    "ema_cross": (s_ema_cross, {"fast": 12, "slow": 26}),
    "sma_cross": (s_sma_cross, {"fast": 10, "slow": 30}),
    "macd": (s_macd, {"fast": 12, "slow": 26, "signal": 9}),
    "rsi_reversion": (s_rsi_reversion, {"period": 14, "oversold": 30, "exit_level": 50}),
    "bollinger_reversion": (s_bollinger_reversion, {"period": 20, "k": 2.0}),
    "donchian_breakout": (s_donchian_breakout, {"entry": 20, "exit_n": 10}),
}


def scaled(params, factor):
    """Scale every parameter by `factor`, keeping integers integer and fast < slow."""
    out = {}
    for k, v in params.items():
        nv = v * factor
        out[k] = max(2, int(round(nv))) if isinstance(v, int) else nv
    if "fast" in out and "slow" in out and out["slow"] <= out["fast"]:
        out["slow"] = out["fast"] + 1
    return out


# -------------------------------------------------------------------- backtest
def backtest(b, target, cost_frac, swap_frac=0.0, cost_mult=1.0,
             vol_target=None, dd_stop=None, start=0, end=None):
    """Daily returns of the strategy between bars [start, end).

    target[i] is decided at the close of bar i and held from open[i+1] to open[i+2].
    cost_frac  half-spread as a fraction of price, charged per side.
    swap_frac  overnight financing per night held, as a fraction of price (>=0 cost).
    vol_target annualised volatility to size to (e.g. 0.10); None = always 1 unit.
               Size = min(3, vol_target / realised 20-day vol), known at decision time.
    dd_stop    pause (go flat) once equity is this fraction below its peak, and
               resume when the underlying target next goes flat (a fresh signal).
    Returns dict(ret=array of per-bar returns, pos=array of held size, trades=list of trade returns).
    """
    o, c = b["o"], b["c"]
    n = len(c)
    end = n if end is None else end
    size = np.ones(n)
    if vol_target:
        lr = np.diff(np.log(c), prepend=np.log(c[0]))
        vol = rolling_std(lr, 20) * math.sqrt(TRADING_DAYS)
        size = np.where(np.isnan(vol) | (vol <= 0), 0.0, np.minimum(3.0, vol_target / vol))
    ret = np.zeros(n)
    pos = np.zeros(n)
    trades, open_trade = [], None
    eq = peak = 1.0
    paused = False
    held = 0.0
    for i in range(max(start, 1), min(end, n - 1)):
        want = target[i - 1] * size[i - 1]       # decided at close i-1, executed at open i
        if dd_stop is not None:
            if paused and target[i - 1] == 0:
                paused = False
            if paused:
                want = 0.0
        r = 0.0
        if want != held:                          # trade at open[i]
            r -= abs(want - held) * cost_frac * cost_mult
            if open_trade is not None and (want == 0 or np.sign(want) != np.sign(held)):
                trades.append(open_trade)
                open_trade = None
            held = want
        if held != 0:
            pnl = held * (o[i + 1] / o[i] - 1) - abs(held) * swap_frac * cost_mult
            r += pnl
            open_trade = (open_trade or 0.0) + pnl
        if want != 0 and open_trade is None:
            open_trade = 0.0
        ret[i] = r
        pos[i] = held
        eq *= 1 + r
        peak = max(peak, eq)
        if dd_stop is not None and not paused and eq < peak * (1 - dd_stop):
            paused = True
    if open_trade is not None:
        trades.append(open_trade)
    return {"ret": ret[start:end], "pos": pos[start:end], "trades": trades}


def stats(ret, trades=None):
    ret = np.asarray(ret, float)
    n = len(ret)
    if n == 0:
        return {}
    eq = np.cumprod(1 + ret)
    total = eq[-1] - 1
    years = n / TRADING_DAYS
    sd = ret.std(ddof=1) if n > 1 else 0.0
    sharpe = ret.mean() / sd * math.sqrt(TRADING_DAYS) if sd > 0 else 0.0
    peak = np.maximum.accumulate(eq)
    out = {
        "total_pct": 100 * total,
        "cagr_pct": 100 * (eq[-1] ** (1 / years) - 1) if years > 0 and eq[-1] > 0 else float("nan"),
        "sharpe": sharpe,
        "max_dd_pct": 100 * (1 - eq / peak).max(),
        "exposure_pct": 100 * float((ret != 0).mean()),
        "bars": n,
        "skew": float(_skew(ret)),
        "kurt": float(_kurt(ret)),
    }
    if trades is not None:
        t = np.asarray(trades, float)
        out["trades"] = int(len(t))
        if len(t):
            wins, losses = t[t > 0].sum(), -t[t < 0].sum()
            out["win_pct"] = 100 * float((t > 0).mean())
            out["profit_factor"] = float(wins / losses) if losses > 0 else float("inf")
            out["avg_trade_pct"] = 100 * float(t.mean())
            se = t.std(ddof=1) / math.sqrt(len(t)) if len(t) > 1 else float("nan")
            out["trade_lo2se_pct"] = 100 * float(t.mean() - 2 * se) if len(t) > 1 else float("nan")
    return out


def _skew(x):
    s = x.std()
    return ((x - x.mean()) ** 3).mean() / s ** 3 if s > 0 else 0.0


def _kurt(x):
    s = x.std()
    return ((x - x.mean()) ** 4).mean() / s ** 4 if s > 0 else 3.0


# ------------------------------------------------------------------ regime tag
def regime(c, lo=None, hi=None):
    """Rising / falling / flat by annualised drift of the close over the window."""
    seg = c[lo:hi]
    if len(seg) < 2:
        return "n/a", 0.0
    ann = (seg[-1] / seg[0]) ** (TRADING_DAYS / len(seg)) - 1
    tag = "rising" if ann > 0.05 else "falling" if ann < -0.05 else "flat"
    return tag, 100 * ann


# -------------------------------------------------------------- walk-forward
def param_grid(base):
    """Small grid around the baseline: each parameter at 50/75/100/125/150%."""
    keys = list(base)
    opts = []
    for k in keys:
        vals = sorted({(max(2, int(round(base[k] * f))) if isinstance(base[k], int) else round(base[k] * f, 4))
                       for f in (0.5, 0.75, 1.0, 1.25, 1.5)})
        opts.append(vals)
    grid = []
    for combo in product(*opts):
        p = dict(zip(keys, combo))
        if "fast" in p and "slow" in p and p["slow"] <= p["fast"]:
            continue
        if "exit_level" in p and "oversold" in p and p["exit_level"] <= p["oversold"]:
            continue
        grid.append(p)
    return grid


def walk_forward(b, fn, base, cost_frac, swap_frac, train=756, test=252, embargo=5, **bt):
    """Rolling walk-forward. Tune by Sharpe on `train` bars, skip `embargo` bars,
    trade the next `test` bars with the chosen parameters. Returns stitched
    out-of-sample returns, per-fold rows and the number of parameter sets tried."""
    n = len(b["c"])
    grid = param_grid(base)
    targets = {i: fn(b, **p) for i, p in enumerate(grid)}       # indicators use past data only
    folds, oos_ret, oos_trades = [], [], []
    start = train
    while start + embargo + 20 <= n - 1:
        tr_lo, tr_hi = start - train, start
        te_lo, te_hi = start + embargo, min(start + embargo + test, n - 1)
        best, best_s = None, -1e9
        for i in targets:
            s = stats(backtest(b, targets[i], cost_frac, swap_frac, start=tr_lo, end=tr_hi, **bt)["ret"])["sharpe"]
            if s > best_s:
                best, best_s = i, s
        r = backtest(b, targets[best], cost_frac, swap_frac, start=te_lo, end=te_hi, **bt)
        st = stats(r["ret"], r["trades"])
        tag, drift = regime(b["c"], te_lo, te_hi)
        folds.append({"test_from": int(b["t"][te_lo]), "test_to": int(b["t"][te_hi - 1]), "params": grid[best],
                      "train_sharpe": best_s, "test_sharpe": st["sharpe"], "test_pct": st["total_pct"],
                      "regime": tag, "market_pct": 100 * (b["c"][te_hi - 1] / b["c"][te_lo] - 1)})
        oos_ret.append(r["ret"])
        oos_trades += r["trades"]
        start += test
    ret = np.concatenate(oos_ret) if oos_ret else np.array([])
    return {"ret": ret, "trades": oos_trades, "folds": folds, "grid_size": len(grid)}


# ------------------------------------------------------------- deflated Sharpe
def _norm_cdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def _norm_ppf(p):
    # Acklam's rational approximation, accurate to ~1e-9
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    bb = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
          6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    if p > 1 - pl:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0]*q+c[1])*q+c[2])*q+c[3])*q+c[4])*q+c[5]) / ((((d[0]*q+d[1])*q+d[2])*q+d[3])*q+1)
    q = p - 0.5
    r = q * q
    return (((((a[0]*r+a[1])*r+a[2])*r+a[3])*r+a[4])*r+a[5])*q / (((((bb[0]*r+bb[1])*r+bb[2])*r+bb[3])*r+bb[4])*r+1)


def deflated_sharpe(sharpe_ann, n_obs, n_trials, skew=0.0, kurt=3.0, trial_sharpe_sd_ann=None,
                    periods=TRADING_DAYS):
    """Probability that the true Sharpe is above zero after allowing for `n_trials`
    variants having been tried (Bailey & Lopez de Prado 2014).

    sharpe_ann           annualised Sharpe of the chosen variant
    n_obs                number of return observations behind it
    n_trials             how many variants were tried to find it (>= 1)
    trial_sharpe_sd_ann  spread (std dev) of annualised Sharpe across the trials;
                         if unknown, 0.5 is a common conservative guess.
    Returns (dsr_probability, expected_max_sharpe_under_no_skill_annualised).
    Read: >= 0.95 survives the trial count; below that the result is not
    distinguishable from the best of n_trials lucky draws.
    """
    if n_obs < 3:
        return float("nan"), float("nan")
    sr = sharpe_ann / math.sqrt(periods)                    # per-period
    sd = (trial_sharpe_sd_ann if trial_sharpe_sd_ann is not None else 0.5) / math.sqrt(periods)
    if n_trials > 1:
        g = 0.5772156649
        sr0 = sd * ((1 - g) * _norm_ppf(1 - 1 / n_trials) + g * _norm_ppf(1 - 1 / (n_trials * math.e)))
    else:
        sr0 = 0.0
    denom = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    z = (sr - sr0) * math.sqrt(n_obs - 1) / denom
    return _norm_cdf(z), sr0 * math.sqrt(periods)


# ------------------------------------------------------------------------ gate
def gate(n_trades, mean_per_trade, se_per_trade, *, min_trades=250, min_edge=0.05,
         doubled_cost_mean=None, years=None, max_dd_pct=None, dsr=None, unit="R"):
    """The pre-registered gate, applied the same way every time.

    PASS          trades >= min_trades, mean >= min_edge, mean - 2*SE > 0,
                  still positive at doubled costs, DSR >= 0.95 when supplied.
    FAIL          mean <= 0, or mean + 2*SE < min_edge (the edge cannot be there),
                  or max drawdown >= 50%.
    INCONCLUSIVE  everything else (too few trades, band spans the threshold,
                  doubled costs not tested, DSR below 0.95).
    Returns (verdict, [reasons]).
    """
    why = []
    lo = mean_per_trade - 2 * se_per_trade if se_per_trade == se_per_trade else float("nan")
    hi = mean_per_trade + 2 * se_per_trade if se_per_trade == se_per_trade else float("nan")
    if max_dd_pct is not None and max_dd_pct >= 50:
        return "FAIL", [f"max drawdown {max_dd_pct:.0f}% is 50% or more"]
    if n_trades >= 30 and mean_per_trade <= 0:
        return "FAIL", [f"mean per trade {mean_per_trade:+.3f}{unit} is not positive over {n_trades} trades"]
    if n_trades >= min_trades and hi == hi and hi < min_edge:
        return "FAIL", [f"even mean + 2 SE ({hi:+.3f}{unit}) is below the {min_edge:+.2f}{unit} bar"]
    if doubled_cost_mean is not None and doubled_cost_mean <= 0 and n_trades >= 30:
        return "FAIL", [f"turns negative at doubled costs ({doubled_cost_mean:+.3f}{unit})"]
    if n_trades < min_trades:
        why.append(f"only {n_trades} trades (need {min_trades})")
    if mean_per_trade < min_edge:
        why.append(f"mean {mean_per_trade:+.3f}{unit} below {min_edge:+.2f}{unit}")
    if not (lo == lo and lo > 0):
        why.append("mean minus 2 SE is not above zero")
    if doubled_cost_mean is None:
        why.append("doubled costs not tested")
    if years is not None and years < 5:
        why.append(f"only {years:.1f} years of data")
    if dsr is not None and dsr < 0.95:
        why.append(f"deflated Sharpe {dsr:.2f} below 0.95 after counting trials")
    return ("PASS", ["meets every condition"]) if not why else ("INCONCLUSIVE", why)
