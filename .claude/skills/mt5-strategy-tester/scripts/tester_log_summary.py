"""List the Strategy Tester runs recorded in an MT5 tester agent log.

Usage:
    python tester_log_summary.py [LOG] [--offset BYTES] [--deposit 10000] [--json OUT]

LOG defaults to today's newest agent log under %APPDATA%\\MetaQuotes\\Tester.
--offset skips earlier runs in a large log (the script prints the log size, so
the next call can start where this one ended).

For each run it prints: symbol, timeframe, expert, final balance, net result,
trades (deals // 2) and the number of rejected/failed order lines.
The log is UTF-16LE and can be hundreds of MB, so it is read as a stream.
"""
import argparse
import glob
import json
import os
import re
import sys

RUN = re.compile(r"\t(\S+?),(\w+): testing of Experts\\(.*?)\.ex5")
BAL = re.compile(r"final balance (-?[\d.]+)")


def newest_log():
    root = os.path.join(os.environ.get("APPDATA", ""), "MetaQuotes", "Tester")
    logs = glob.glob(os.path.join(root, "*", "Agent-*", "logs", "*.log"))
    return max(logs, key=os.path.getmtime) if logs else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?")
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--deposit", type=float, default=10000)
    ap.add_argument("--json")
    a = ap.parse_args()
    path = a.log or newest_log()
    if not path:
        sys.exit("no tester log found")

    runs, cur, buf = [], None, b""
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(a.offset & ~1)          # keep UTF-16 alignment
        while True:
            chunk = f.read(8 << 20)
            if not chunk:
                break
            buf += chunk
            cut = buf.rfind(b"\n\x00")
            if cut < 0:
                continue
            text, buf = buf[:cut + 2].decode("utf-16-le", "ignore"), buf[cut + 2:]
            for line in text.splitlines():
                if "testing of Experts" in line:
                    m = RUN.search(line)
                    cur = None
                    if m:
                        cur = {"symbol": m.group(1), "timeframe": m.group(2), "expert": m.group(3),
                               "deals": 0, "balance": None, "rejects": 0}
                        runs.append(cur)
                elif cur:
                    if " deal #" in line:
                        cur["deals"] += 1
                    elif "final balance" in line:
                        m = BAL.search(line)
                        if m:
                            cur["balance"] = float(m.group(1))
                    elif "failed" in line or "not enough money" in line:
                        cur["rejects"] += 1

    print(f"log {path}\nsize {size} bytes, read from {a.offset}")
    for r in runs:
        net = "unfinished" if r["balance"] is None else f"{r['balance'] - a.deposit:+.2f}"
        print(f"{r['symbol']} {r['timeframe']} | {r['expert']} | balance {r['balance']} | net {net} "
              f"| trades {r['deals'] // 2} | rejects {r['rejects']}")
    if a.json:
        with open(a.json, "w", encoding="utf-8") as out:
            json.dump(runs, out, indent=1)


if __name__ == "__main__":
    main()
