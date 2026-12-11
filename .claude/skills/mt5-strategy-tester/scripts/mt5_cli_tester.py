"""Run one MT5 Strategy Tester backtest from the command line and read its report.

    python mt5_cli_tester.py --terminal C:/OpenBB/mt5-tester --expert EmaCross \
        --symbol XAUUSD --period Daily [--from 2015.01.01 --to 2026.12.11] \
        [--model 1] [--deposit 10000] [--leverage 100] [--set InpLots=0.1 ...] \
        [--out results_dir] [--timeout 900]

Why: no clicking, no dropped Start clicks, and a full report per run (profit
factor, drawdown, Sharpe, win rate, trade count).

Safety design
- --terminal is required and must be a PORTABLE, tester-only copy of MT5. The
  script refuses a path under "Program Files" and refuses to run while that
  copy is already open. It never touches the everyday terminal, so advisors
  running there keep running.
- The run uses ShutdownTerminal=1, so the tester copy closes itself afterwards.
- The Strategy Tester simulates; nothing is sent to a broker. The tester copy
  should hold a DEMO login only (the user signs in once); never a real one.

Model: 0 every tick, 1 one-minute OHLC, 2 open prices, 4 real ticks.
Prints one JSON object with the parsed metrics and the report path.
"""
import argparse
import html
import json
import os
import re
import subprocess
import sys
import time

FIELDS = {  # report label -> key
    "Total Net Profit": "net_profit", "Gross Profit": "gross_profit", "Gross Loss": "gross_loss",
    "Profit Factor": "profit_factor", "Expected Payoff": "expected_payoff", "Recovery Factor": "recovery_factor",
    "Sharpe Ratio": "sharpe", "Balance Drawdown Maximal": "balance_dd_max", "Equity Drawdown Maximal": "equity_dd_max",
    "Balance Drawdown Relative": "balance_dd_rel", "Equity Drawdown Relative": "equity_dd_rel",
    "Total Trades": "trades", "Total Deals": "deals", "Profit Trades (% of total)": "profit_trades",
    "Loss Trades (% of total)": "loss_trades", "Short Trades (won %)": "short_trades", "Long Trades (won %)": "long_trades",
    "Largest profit trade": "largest_win", "Largest loss trade": "largest_loss",
    "Average profit trade": "avg_win", "Average loss trade": "avg_loss", "History Quality": "history_quality",
    "Bars": "bars", "Ticks": "ticks", "Initial Deposit": "deposit", "Period": "period_text", "Symbol": "symbol_text",
}


def read_report(path):
    raw = open(path, "rb").read()
    text = raw.decode("utf-16", "ignore") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-8", "ignore")
    cells = [html.unescape(re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<td[^>]*>(.*?)</td>", text, flags=re.S | re.I)]
    out = {}
    for i, c in enumerate(cells[:-1]):
        key = FIELDS.get(c.rstrip(":"))
        if key and key not in out:
            out[key] = cells[i + 1]

    def num(s):
        m = re.search(r"-?[\d ]+(?:\.\d+)?", s.replace("\xa0", " "))
        return float(m.group(0).replace(" ", "")) if m else None
    for k in ("net_profit", "gross_profit", "gross_loss", "profit_factor", "expected_payoff", "recovery_factor", "sharpe",
              "trades", "deals", "largest_win", "largest_loss", "avg_win", "avg_loss", "deposit", "bars", "ticks"):
        if k in out:
            out[k] = num(out[k])
    for k in ("balance_dd_max", "equity_dd_max", "balance_dd_rel", "equity_dd_rel", "profit_trades", "loss_trades"):
        if k in out:
            m = re.search(r"\(([\d.]+)%\)", out[k])
            p = re.search(r"([\d.]+)%", out[k])
            out[k + "_pct"] = float((m or p).group(1)) if (m or p) else None
    out["trade_list"] = read_trades(text)
    return out


def read_trades(text):
    """Closed trades from the report's Deals table: one dict per exit deal."""
    def f(x):
        x = x.replace("\xa0", "").replace(" ", "")
        try:
            return float(x)
        except ValueError:
            return 0.0
    trades, entry = [], {}
    for r in re.findall(r"<tr[^>]*>(.*?)</tr>", text, flags=re.S | re.I):
        c = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<td[^>]*>(.*?)</td>", r, flags=re.S | re.I)]
        if len(c) < 12 or not re.match(r"\d{4}\.\d\d\.\d\d", c[0]) or c[4] not in ("in", "out"):
            continue
        if c[4] == "in":
            entry = {"t": c[0], "price": f(c[6])}
        else:
            trades.append({"entry_time": entry.get("t"), "exit_time": c[0], "side": "long" if c[3] == "sell" else "short",
                           "volume": f(c[5]), "entry": entry.get("price"), "exit": f(c[6]),
                           "commission": f(c[8]), "swap": f(c[9]), "profit": f(c[10])})
    return trades


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--terminal", required=True, help="folder of the portable tester-only MT5 copy")
    ap.add_argument("--expert", required=True, help=r"path under MQL5\Experts without .ex5, e.g. EmaCross or 'Free Robots\X'")
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--period", default="Daily")
    ap.add_argument("--from", dest="date_from", default="1971.01.01")
    ap.add_argument("--to", dest="date_to", default=time.strftime("%Y.%m.%d"))
    ap.add_argument("--model", type=int, default=1)
    ap.add_argument("--deposit", type=int, default=10000)
    ap.add_argument("--leverage", type=int, default=100)
    ap.add_argument("--set", nargs="*", default=[], help="inputs as Name=value")
    ap.add_argument("--out", default=None)
    ap.add_argument("--timeout", type=int, default=900)
    ap.add_argument("--tag", default="", help="suffix for the report and result file names")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    term = os.path.abspath(a.terminal)
    exe = os.path.join(term, "terminal64.exe")
    if "program files" in term.lower():
        sys.exit("refusing: point --terminal at the portable tester-only copy, not the installed terminal")
    if not os.path.exists(exe):
        sys.exit(f"no terminal64.exe in {term}")
    listing = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-Process terminal64 -ErrorAction SilentlyContinue).Path"],
                             capture_output=True, text=True).stdout.lower()
    if term.lower().replace("/", "\\") in listing:
        sys.exit("refusing: the tester copy is already running; close it first")

    name = re.sub(r"[^A-Za-z0-9]+", "_", f"{a.expert}_{a.symbol}_{a.period}" + (f"_{a.tag}" if a.tag else "")).strip("_")
    report_rel = f"reports\\{name}"
    os.makedirs(os.path.join(term, "reports"), exist_ok=True)
    for ext in (".htm", ".html", ".xml"):
        old = os.path.join(term, "reports", name + ext)
        if os.path.exists(old):
            os.remove(old)                      # a stale report must never be read as this run's
    ini = os.path.join(term, f"tester_{name}.ini")
    lines = ["[Tester]", f"Expert={a.expert}", f"Symbol={a.symbol}", f"Period={a.period}", "Optimization=0",
             f"Model={a.model}", f"FromDate={a.date_from}", f"ToDate={a.date_to}", "ForwardMode=0",
             f"Deposit={a.deposit}", "Currency=USD", f"Leverage={a.leverage}", "ExecutionMode=0",
             f"Report={report_rel}", "ReplaceReport=1", "ShutdownTerminal=1", "Visual=0"]
    if a.set:
        lines += ["[TesterInputs]"] + a.set
    with open(ini, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    cmd = [exe, "/portable", f"/config:{ini}"]
    if a.dry_run:
        print(json.dumps({"cmd": cmd, "ini": lines}, indent=1))
        return
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=term)
    try:
        proc.wait(timeout=a.timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        print(json.dumps({"ok": False, "error": f"no exit within {a.timeout}s; tester copy was stopped", "ini": ini}))
        sys.exit(2)
    rep = next((os.path.join(term, "reports", name + e) for e in (".htm", ".html") if os.path.exists(os.path.join(term, "reports", name + e))), None)
    if not rep:
        logs = sorted((os.path.join(term, "logs", f) for f in os.listdir(os.path.join(term, "logs"))), key=os.path.getmtime) \
            if os.path.isdir(os.path.join(term, "logs")) else []
        tail = ""
        if logs:
            raw = open(logs[-1], "rb").read()
            tail = raw.decode("utf-16", "ignore")[-1500:]
        print(json.dumps({"ok": False, "error": "terminal exited without writing a report", "seconds": round(time.time() - t0, 1),
                          "log_tail": tail}, indent=1))
        sys.exit(3)
    res = {"ok": True, "expert": a.expert, "symbol": a.symbol, "period": a.period, "model": a.model,
           "seconds": round(time.time() - t0, 1), "report": rep, **read_report(rep)}
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, name + ".json"), "w", encoding="utf-8") as fh:
            json.dump(res, fh, indent=1)
    shown = {k: v for k, v in res.items() if k != "trade_list"}
    shown["trade_list_len"] = len(res.get("trade_list", []))
    print(json.dumps(shown, indent=1))


if __name__ == "__main__":
    main()
