# Workstation setup: OpenBB and TradingAgents

State of the machine as of 2026-12-11. Everything below was read from the machine, not from memory.
No passwords, tokens or API keys are in this document.

## Summary

| Item | Value |
| --- | --- |
| OS | Windows 11 Pro 10.0.26300 |
| Root folder | `C:\OpenBB` (kept outside OneDrive on purpose) |
| Python | 3.13.17 |
| pip | 26.3 |
| Node.js | v26.15.0 |
| npm | 11.21.3 |
| Git | 2.56.1.windows.2 |
| GitHub CLI (`gh`) | not installed |
| GitHub account | `finnkibachio` |

## Folder layout

```
C:\OpenBB
├── OpenBB-develop\      OpenBB source, develop branch (zip download, not a Git clone)
├── TradingAgents\       Git clone of the fork finnkibachio/TradingAgents
├── venv\                Python 3.13 virtual environment with OpenBB installed
├── requirements-lock.txt  exact versions of the 215 packages in venv
└── SETUP.md             this file
```

## Git

Global configuration (`git config --global --list`):

```
user.name=finnkibachio
user.email=362206855+finnkibachio@users.noreply.github.com
```

- The email is the GitHub noreply address, so commits link to the account without exposing a real address.
- Credential helper: `manager` (Git Credential Manager, system level). A GitHub credential is already stored
  from a browser sign-in; pushes over HTTPS work without a prompt.
- Git was installed with `winget install --id Git.Git -e --source winget`.

## TradingAgents

| Item | Value |
| --- | --- |
| Path | `C:\OpenBB\TradingAgents` |
| Fork (`origin`) | `https://github.com/finnkibachio/TradingAgents.git` |
| Original (`upstream`) | `https://github.com/TauricResearch/TradingAgents.git` |
| Branch | `main`, tracking `origin/main` |
| HEAD when written | `71895eb` (2026-12-11) "Add SmaCross, MacdCross and RsiReversion MT5 advisors" |
| Package version | 1.0.2 (`package.json`) |
| Runtime | Node.js >= 22, TypeScript, ES modules |

Note: the fork was created with GitHub's "copy the main branch only" option, so `origin` has only `main`.
Other branches (for example `0.7.x`) exist only on `upstream`.

Reproduce on another machine:

```powershell
git clone https://github.com/finnkibachio/TradingAgents.git
cd TradingAgents
git remote add upstream https://github.com/TauricResearch/TradingAgents.git
npm ci --ignore-scripts
npm run build
node dist\cli\main.js --version
```

- `--ignore-scripts` matches the project's own `ci:install` script. It skips the Bun download, which is only
  needed for `npm run compile` (standalone executable). To get Bun afterwards: `node node_modules/bun/install.js`.
- Other scripts: `npm run typecheck`, `npm run lint`, `npm run format`.

Run:

```powershell
node C:\OpenBB\TradingAgents\dist\cli\main.js
```

Pull updates from the original project:

```powershell
git fetch upstream
git merge upstream/main
```

Model provider keys are not configured in this document. Each person sets their own with
`tradingagents key <name>` (prompted, hidden). Supported providers and settings are described in
`TradingAgents\docs\models.md` and `TradingAgents\docs\configuration.md`.

## OpenBB

| Item | Value |
| --- | --- |
| Virtual environment | `C:\OpenBB\venv` |
| Installed from | PyPI (`pip install openbb`), not from the source folder |
| `openbb` version | 5.0.0 |
| Source copy | `C:\OpenBB\OpenBB-develop` (develop branch zip from `OpenBB-finance/OpenBB`) |
| Settings folder | `%USERPROFILE%\.openbb_platform\` (`user_settings.json`, `system_settings.json`) |

`user_settings.json` is where provider API keys live. It is not reproduced here and should not be shared
or committed.

Installed OpenBB packages:

```
openbb==5.0.0
openbb-bls==2.0.0
openbb-cboe==2.0.0
openbb-cftc==2.0.0
openbb-charting==4.0.0
openbb-cli==2.0.1
openbb-core==2.0.1
openbb-deribit==2.0.0
openbb-devtools==2.0.1
openbb-ecb==2.0.0
openbb-famafrench==2.0.0
openbb-federal-reserve==2.0.0
openbb-finra==2.0.0
openbb-fred==2.0.0
openbb-government-us==2.0.0
openbb-imf==3.0.0
openbb-jodi==2.0.0
openbb-mcp-server==2.0.1
openbb-nasdaq==2.0.0
openbb-news==2.0.0
openbb-oecd==2.0.0
openbb-platform-api==2.0.1
openbb-sec==2.0.0
openbb-tmx==2.0.0
openbb-us-eia==2.0.0
```

Command-line entry points in `C:\OpenBB\venv\Scripts`: `openbb.exe` (CLI), `openbb-api.exe` (REST API),
`openbb-mcp.exe` (MCP server), `openbb-build.exe`, `openbb-sec.exe`.

Reproduce on another machine (Python 3.13):

```powershell
py -3.13 -m venv venv
venv\Scripts\python.exe -m pip install --upgrade pip
venv\Scripts\python.exe -m pip install -r requirements-lock.txt
venv\Scripts\python.exe -c "from openbb import obb; print(obb)"
```

For the latest release instead of the exact pinned set, replace the third line with
`venv\Scripts\python.exe -m pip install openbb`.

Run:

```powershell
C:\OpenBB\venv\Scripts\openbb.exe
```

## Known constraints

- **Path length.** Windows long paths are disabled on this machine (`LongPathsEnabled = 0`). OpenBB's nested
  files exceed 260 characters under deep folders, so keep the root short (`C:\OpenBB`).
- **OneDrive.** The Documents folder is redirected into OneDrive. Do not put virtual environments or
  `node_modules` there.
- **PATH.** Git and Node.js are on the machine PATH; terminals opened before the install need reopening.
  Full paths if needed: `C:\Program Files\Git\cmd\git.exe`, `C:\Program Files\nodejs\node.exe`.

## Not verified

- No live OpenBB data request has been made; only import and build were checked.
- TradingAgents has only been run for `--version` and `--help`; no question has been answered, because no
  model key was set at the time of setup.
- Broker and trading connectors used alongside this setup are not documented here.
