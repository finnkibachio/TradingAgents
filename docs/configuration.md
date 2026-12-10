# Configuration

Settings and data live in `~/.tauric/tradingagents/`, the configuration directory:

| Where                | What                                                                          |
| -------------------- | ----------------------------------------------------------------------------- |
| `config.json`        | the model, reasoning, provider settings, limits and sync                      |
| `credentials.json`   | stored keys, readable only by you                                             |
| `chatgpt-auth.json`  | a ChatGPT sign-in, readable only by you                                       |
| `history.jsonl`      | the last questions asked in the terminal                                      |
| `agents/`, `skills/` | your own agents and skills (see [usage](usage.md#your-own-agents-and-skills)) |
| `sessions/`          | sessions                                                                      |
| `memory/`            | notes and recorded decisions                                                  |

The update check's state is kept there too. `TRADINGAGENTS_HOME`, an absolute path, moves the whole directory. Skills shared between agent clients, in `~/.agents/skills/`, are read from there wherever the directory is.

A complete `config.json`:

```json
{
  "model": "anthropic/claude-sonnet-5-5",
  "reasoning": "high",
  "providers": {
    "openai-compatible": {
      "baseURL": "https://your-server/v1",
      "contextWindow": 131072
    }
  },
  "limits": { "question": { "time": "20m" } },
  "sync": "on"
}
```

| Environment variable                                                                              | Sets                                                                               |
| ------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| `TRADINGAGENTS_MODEL`                                                                             | the model, as `provider/id` (or the server's model, with `TRADINGAGENTS_BASE_URL`) |
| `TRADINGAGENTS_BASE_URL`                                                                          | an OpenAI-compatible server's address                                              |
| `TRADINGAGENTS_MODEL_API_KEY`                                                                     | that server's key                                                                  |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY` | a provider's key (see [models](models.md))                                         |
| `TAURIC_API_KEY`                                                                                  | the Tauric API key                                                                 |
| `TRADINGAGENTS_SYNC`                                                                              | `on` or `off`, over the setting in `config.json`                                   |
| `TRADINGAGENTS_HOME`                                                                              | one directory for configuration and data                                           |
| `TRADINGAGENTS_NO_UPDATE_CHECK`                                                                   | any non-empty value turns off the check for a newer release                        |
| `GS_QUANT_MCP_URL`                                                                                 | a gs-quant MCP server's endpoint (`http://127.0.0.1:4301/mcp`); adds the `gs_quant_tools` and `gs_quant` tools |
| `IBKR_LIVE_MCP_URL`                                                                                 | an Interactive Brokers MCP server's endpoint, over `ibkrLive.url` in `config.json`  |
| `GS_QUANT_MCP_TOKEN`                                                                               | a bearer token for that server, when it authenticates each caller                  |

Settings come from the command line first, then the environment, then `config.json`.

## Brokerage accounts

A brokerage account is reached through the broker's own MCP server, which holds the account's
credentials; TradingAgents reads none of them. Each account adds two tools: one lists what the server
offers, the other calls one of them.

| `config.json`                                                        | Tools                         | Used when                                                                                                   |
| -------------------------------------------------------------------- | ----------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `"alpaca": { "account": "paper", "orders": "off" }`                  | `alpaca_tools`, `alpaca`       | `~/.alpaca/paper.env` (`live.env` for `"account": "live"`) holds `ALPACA_API_KEY` and `ALPACA_SECRET_KEY`; the server is run with `uvx alpaca-mcp-server` |
| `"ibkr": { "orders": "off" }`                                        | `ibkr_tools`, `ibkr`           | an IBKR MCP server is set up in `~/.ibkr-mcp` (its `.venv` and `ibkr_mcp.py`), or `"command"` names one      |
| `"ibkrLive": { "url": "https://…/mcp", "orders": "off" }`            | `ibkr_live_tools`, `ibkr_live` | `url` (or `IBKR_LIVE_MCP_URL`) is set                                                                       |

`"orders"` is `"off"` unless set `"on"`: off, only the tools that read (balances, positions, orders,
quotes) are listed and called. On, the model can place, change and cancel orders on that account
without asking first. `"alpaca"` and `"ibkr"` also take `"command"`, the program and arguments that
start the server, and `"alpaca"` takes `"envFile"`. A keys file that still holds its placeholder text
leaves Alpaca off, and the start says so.
