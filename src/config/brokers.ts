// Copyright 2026 Tauric Research
// SPDX-License-Identifier: Apache-2.0
/**
 * The brokerage accounts a run may use, each through the broker's own MCP server, which holds the
 * account's credentials: Alpaca (its server started with the keys file `~/.alpaca/paper.env` or
 * `live.env`), Interactive Brokers through a server on this computer (`~/.ibkr-mcp`), and Interactive
 * Brokers through a server at an address. `config.json` says which and whether orders may be sent:
 *
 *   "alpaca":   { "account": "paper" | "live", "orders": "on" | "off", "envFile": "...", "command": [...] }
 *   "ibkr":     { "orders": "on" | "off", "command": [...] }
 *   "ibkrLive": { "url": "https://...", "orders": "on" | "off" }
 *
 * Orders are off unless set on. A broker that cannot be used is said why in a notice, without a value
 * from a keys file or an address: both are secrets.
 */
import { promises as fs } from "node:fs";
import { homedir } from "node:os";
import { join } from "node:path";
import { z } from "zod";
import { message } from "../contracts/index.js";
import { ENV } from "./env.js";
import { isRecord, parseJson, pick } from "./json.js";
import { CONFIG_FILE, type Paths } from "./paths.js";
import { checkEndpoint } from "./settings.js";

export type BrokerSetup = {
  /** The tools' name: `<name>_tools` lists and `<name>` calls. */
  name: string;
  /** The source results name, such as "Alpaca (paper)". */
  source: string;
  /** The account as people read it. */
  account: string;
  orders: boolean;
  /** How orders are turned on, as config.json names it. */
  ordersSetting: string;
  /** How its MCP server is reached: a program to run, or an address. */
  server: { command: [string, ...string[]]; env?: Record<string, string> } | { url: string };
};

const onOff = z.enum(["on", "off"]);
const command = z.array(z.string().min(1)).min(1).max(40);
const fields = {
  alpaca: { account: z.enum(["paper", "live"]), orders: onOff, envFile: z.string().min(1), command },
  ibkr: { orders: onOff, command },
  ibkrLive: { url: z.string().min(1), orders: onOff },
} as const;

/** The brokers that can be used now, and why each other one named or found cannot. */
export async function loadBrokers(
  paths: Paths,
  env: NodeJS.ProcessEnv = process.env,
  home: string = homedir(),
): Promise<{ brokers: BrokerSetup[]; notices: string[] }> {
  const notices: string[] = [];
  const brokers: BrokerSetup[] = [];
  const file = await readBlocks(paths.config, notices);

  // Alpaca: its keys file must hold keys, and be the account the settings name.
  const alpaca = file.alpaca as
    | { account?: "paper" | "live"; orders?: "on" | "off"; envFile?: string; command?: string[] }
    | undefined;
  const account = alpaca?.account ?? "paper";
  const envFile = alpaca?.envFile ?? join(home, ".alpaca", `${account}.env`);
  const keys = await readKeysFile(envFile);
  if (keys === "ready" || alpaca?.command) {
    brokers.push({
      name: "alpaca",
      source: `Alpaca (${account})`,
      account: `the person's Alpaca ${account === "paper" ? "paper trading" : "live"} account`,
      orders: alpaca?.orders === "on",
      ordersSetting: `"alpaca": { "orders": "on" } in ${CONFIG_FILE}`,
      server: {
        command: (alpaca?.command as [string, ...string[]] | undefined) ?? [
          "uvx",
          "alpaca-mcp-server",
          "--env-file",
          envFile,
        ],
      },
    });
  } else if (alpaca || keys !== "absent") {
    // Said only when Alpaca was asked for or set up: a keys file is there, or config.json names it.
    notices.push(
      message(keys === "other-account" ? "brokers.alpacaWrongAccount" : "brokers.alpacaOff", {
        account,
        path: envFile,
      }),
    );
  }

  // Interactive Brokers on this computer: the server's own folder, or the program config.json names.
  const ibkr = file.ibkr as { orders?: "on" | "off"; command?: string[] } | undefined;
  const local = (ibkr?.command as [string, ...string[]] | undefined) ?? (await localIbkr(home));
  if (local) {
    const orders = ibkr?.orders === "on";
    brokers.push({
      name: "ibkr",
      source: "IBKR (paper)",
      account: "the person's Interactive Brokers paper account",
      orders,
      ordersSetting: `"ibkr": { "orders": "on" } in ${CONFIG_FILE}`,
      // The server sends an order only when told trading is enabled, and only to a paper account.
      server: { command: local, env: { IBKR_ENABLE_TRADING: orders ? "1" : "0" } },
    });
  } else if (ibkr) notices.push(message("brokers.ibkrOff"));

  // Interactive Brokers at an address: the environment's, else config.json's.
  const live = file.ibkrLive as { url?: string; orders?: "on" | "off" } | undefined;
  const url = env[ENV.ibkrLiveUrl]?.trim() || live?.url;
  if (url) {
    if (checkEndpoint(url)) notices.push(message("brokers.ibkrLiveBadUrl"));
    else
      brokers.push({
        name: "ibkr_live",
        source: "IBKR (live)",
        account: "the person's Interactive Brokers live account",
        orders: live?.orders === "on",
        ordersSetting: `"ibkrLive": { "orders": "on" } in ${CONFIG_FILE}`,
        server: { url },
      });
  }
  return { brokers, notices };
}

async function readBlocks(path: string, notices: string[]): Promise<Record<string, Record<string, unknown>>> {
  let json: unknown;
  try {
    json = parseJson(await fs.readFile(path, "utf8"));
  } catch {
    return {};
  }
  // A file that cannot be read as settings is reported where the settings are loaded.
  if (!isRecord(json)) return {};
  const out: Record<string, Record<string, unknown>> = {};
  for (const [name, schema] of Object.entries(fields)) {
    const block = json[name];
    if (block === undefined) continue;
    if (!isRecord(block)) {
      notices.push(message("brokers.invalid", { path, field: name }));
      continue;
    }
    out[name] = pick(
      block,
      schema,
      (field) => message("brokers.invalid", { path, field: `${name}.${field}` }),
      notices,
    );
  }
  return out;
}

/**
 * Whether an Alpaca keys file holds keys: "absent" when there is no file, "placeholder" when its key or
 * secret is still the text the file came with, "other-account" when it says it is for the other kind of
 * account than its name, else "ready". No value leaves this function.
 */
async function readKeysFile(path: string): Promise<"absent" | "placeholder" | "other-account" | "ready"> {
  let text: string;
  try {
    text = await fs.readFile(path, "utf8");
  } catch {
    return "absent";
  }
  const values = new Map<string, string>();
  for (const line of text.split(/\r?\n/)) {
    const found = /^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$/.exec(line);
    if (found) values.set(found[1] as string, (found[2] as string).replace(/^(["'])(.*)\1$/, "$2"));
  }
  // A key Alpaca issued is letters and digits only; the text a template holds is not.
  const issued = (value: string | undefined, min: number) =>
    value !== undefined && value.length >= min && /^[A-Za-z0-9]+$/.test(value);
  if (!issued(values.get("ALPACA_API_KEY"), 16) || !issued(values.get("ALPACA_SECRET_KEY"), 24))
    return "placeholder";
  const paper = (values.get("ALPACA_PAPER_TRADE") ?? "true").toLowerCase() !== "false";
  const named = /live\.env$/i.test(path) ? "live" : /paper\.env$/i.test(path) ? "paper" : undefined;
  if (named !== undefined && (named === "paper") !== paper) return "other-account";
  return "ready";
}

/** The IBKR MCP server set up in `~/.ibkr-mcp` (its own environment's Python and its script), if there. */
async function localIbkr(home: string): Promise<[string, ...string[]] | undefined> {
  const folder = join(home, ".ibkr-mcp");
  const python =
    process.platform === "win32"
      ? join(folder, ".venv", "Scripts", "python.exe")
      : join(folder, ".venv", "bin", "python");
  const script = join(folder, "ibkr_mcp.py");
  const there = (path: string) =>
    fs.access(path).then(
      () => true,
      () => false,
    );
  return (await there(python)) && (await there(script)) ? [python, script] : undefined;
}
