# Platforms on this workstation

State as of 12 Dec 2026. Verify before relying on it: accounts, keys and installs
change. Never print the contents of key or credential files.

## What reaches what

| Platform | How it is reached | Good for | Config / data | Money |
|---|---|---|---|---|
| IBKR paper | local MCP `ibkr` (`ib_*`) | quotes, history, `ib_backtest`, `ib_optimize` on six built-in rules | `~/.ibkr-mcp` (`strategies.py`, `creds/`, own `.venv`) | paper (`DU…`) |
| IBKR live | remote MCP `ibkr-live`, connectors "Yangu MCP Test/Live", hosted by someone else | read-only checks | entry in `~/.claude.json` | **real** (`U…`) |
| Alpaca | MCPs `alpaca` (paper), `alpaca-live` | account reads, bars | `~/.alpaca/paper.env`, `live.env` | paper works; live has returned 401 (placeholder keys) |
| Headway MT5 | MCP `headway` (`hw_*`) over the `MetaTrader5` Python package and the desktop terminal | candles, account, orders, Strategy Tester (via the window) | `~/.headway-mcp/headway_mcp.py`; terminal in `C:\Program Files\Headway MT5 Terminal` | **real** on Headway-Real; demo on Headway-Demo |
| OpenBB 5 | `C:\OpenBB\venv\Scripts\openbb.exe` | treasury rates, SEC search (keyless) | `C:\OpenBB` | data only |
| TradingAgents (Tauric fork) | global `tradingagents` command → `C:\OpenBB\TradingAgents` (`npm run build` after edits) | LLM research agent with broker tools, MT5 advisors, gs-quant bridge | `~/.tauric/tradingagents/config.json` | paper |
| gs-quant | `C:\OpenBB\TradingAgents\bridge` | volatility, drawdown, beta, RSI, Bollinger | Marquee tools off (no client credentials) | n/a |
| Qlib | `~/.qlib/venv` (Python 3.11) | factor backtests | `qlib_data` (US to 2020; S&P 500 from Yahoo, survivorship-biased) | n/a |
| Free data | Yahoo chart API, Dukascopy 1-minute, Binance public data, Cboe, Fed/BLS calendars | long history and intraday bars IBKR cannot serve | `C:\OpenBB\trading-research\backtests\…` | n/a |

Not available: NinjaTrader (web version only, no export); Glint.trade (no API);
the Yangu tunnel for Headway (no access to the remote host; guide drafted).

## Repos and folders
- `C:\OpenBB\trading-research` - private repo `finnkibachio/trading-research`, the
  single home for results: `backtests/`, `docs/`, `paper-trading/`, `mt5/`, `setup/`.
- `C:\OpenBB\TradingAgents` - public fork `finnkibachio/TradingAgents`: `mt5/`
  advisors, `bridge/`, this skill.
- `%USERPROFILE%\Claude Code\Strategy inventory` - TC001 backtest files.
- Commits use the GitHub noreply identity. Docs go via a branch on the public
  fork and straight to `main` on the private repo.

## Pitfalls

**MT5 / Headway**
- `initialize() failed (-10005, 'IPC timeout')`: terminal not logged in or a
  dialog is open. Login traps: wrong server (Demo vs Real), empty login field.
- Symbol names end with a dot on Headway-Real (`EURUSD.`) and have none on Demo.
- MT5 switches Algo Trading off when the account changes.
- Index spreads read zero while the market is closed; do not cost a test with them.
- One terminal holds one login at a time.

**IBKR**
- The OAuth session drops ("no bridge", `authenticated=false`); only the user can
  sign back in. Call `ib_status` before a batch.
- One session at a time: duplicate MCP instances knock each other out.
- 1,000 bars per request (about 4 years daily, 60 days hourly, 6 days 5-minute),
  no end-date paging, no expired futures, no spot crypto, delayed quotes.
- Daily bars open around 20:00 ET, so open- or gap-based rules need a retest on
  proper session data.

**Config and Windows**
- Back up `~/.claude.json` before editing; new MCP servers appear only in a new
  session. An installer once wrote invalid JSON (single backslashes).
- 260-character paths and OneDrive are why work lives under `C:\OpenBB`.
- Terminals opened before an install have a stale PATH.
- The in-app browser pane and Chrome keep separate sign-ins; ask which one the
  user signed in to.

**Data**
- Dukascopy drops 5-7% of days: run a retry pass. Yahoo leaves the latest close
  blank for hours. NDX cash was validated as an MNQ proxy (0.97 correlation) but
  is still a proxy: say so.

**Sessions**
- Scratch folders vanish with the session. Parallel sessions must not write the
  same workbook or dashboard; agree who owns a file first.
