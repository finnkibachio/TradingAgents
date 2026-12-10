// Copyright 2026 Tauric Research
// SPDX-License-Identifier: Apache-2.0
/**
 * A brokerage account (Alpaca, Interactive Brokers), reached through the broker's MCP server: one tool
 * lists what the server offers, the other calls one of them. The server holds the account's
 * credentials; nothing here reads them. Unless orders are on for the account, only the tools that read
 * are listed and called: one that places, changes or cancels anything is refused before it is sent.
 */
import { z } from "zod";
import type { GsQuantTool } from "../data/gsquant/client.js";
import type { McpClient } from "../data/mcp/stdio.js";
import { describeMcpTool } from "./gs-quant.js";
import { defineTool, type Tool, ToolRefusalError } from "./tool.js";
import { oneLine } from "./tool-text.js";

export type Broker = {
  /** The tools' name, such as "alpaca": `alpaca_tools` lists and `alpaca` calls. */
  name: string;
  /** The account as people read it, such as "an Alpaca paper trading account". */
  account: string;
  /** Whether tools that place, change or cancel anything may be called. */
  orders: boolean;
  /** How to turn orders on, said when a call is refused because they are off. */
  ordersSetting: string;
  client: McpClient;
};

/** Whether a broker's tool only reads: anything else may change the account. */
export function readsOnly(tool: string): boolean {
  if (/^ib_/.test(tool)) return !/^ib_(place|cancel|modify|replace|close)_/.test(tool);
  return /^(get|list|search|fetch)_/.test(tool);
}

export function brokerTools(broker: Broker): Tool[] {
  const { name, account, orders, client } = broker;
  const allowed = (tool: GsQuantTool) => orders || readsOnly(tool.name);
  const scope = orders
    ? "Orders are on: a tool that places, changes or cancels an order acts on the account at once, so " +
      "call one only when the person asked for that trade, and say what was sent."
    : "Orders are off: only the tools that read are offered.";
  const list = defineTool({
    name: `${name}_tools`,
    description:
      `List what the connected broker server offers for ${account}: the account and its balances, ` +
      `positions, orders, quotes and market data. ${scope} Each line names a tool and what it takes; ` +
      `call one with ${name}. Read the list once before the first ${name} call.`,
    kind: "data",
    parallelSafe: true,
    input: z.object({
      matching: z
        .string()
        .max(80)
        .optional()
        .describe("Keep only the tools whose name or description holds this text"),
    }),
    output: z.object({ account: z.string(), orders: z.enum(["on", "off"]), tools: z.array(z.string()) }),
    label: ({ matching }) => matching ?? "",
    async run({ matching }, { signal }) {
      const all = (await client.listTools(signal)).filter(allowed);
      const wanted = matching?.toLowerCase();
      const kept = wanted
        ? all.filter((tool) => `${tool.name} ${tool.description}`.toLowerCase().includes(wanted))
        : all;
      return {
        payload: {
          account,
          orders: orders ? ("on" as const) : ("off" as const),
          tools: kept.map(describeMcpTool),
        },
        provenance: { source: client.source },
        summary: `${kept.length} tool${kept.length === 1 ? "" : "s"}`,
      };
    },
  });
  const call = defineTool({
    name,
    description:
      `Call a tool of the connected broker server for ${account} by name, with the arguments ` +
      `${name}_tools lists for it. What it answers is the account as the broker reports it now.`,
    kind: "data",
    // One at a time: an order and the read that follows it must not race.
    parallelSafe: false,
    input: z.object({
      tool: z
        .string()
        .regex(/^[A-Za-z0-9_.-]{1,100}$/)
        .describe(`The tool's name, as ${name}_tools lists it`),
      arguments: z.record(z.string(), z.unknown()).default({}).describe("The tool's arguments, by name"),
    }),
    output: z.record(z.string(), z.unknown()),
    label: ({ tool, arguments: args }) => {
      const first = Object.values(args).find((value) => typeof value === "string" && value.length <= 30);
      return `${tool}${typeof first === "string" ? ` ${first}` : ""}`;
    },
    async run({ tool, arguments: args }, { signal }) {
      if (!orders && !readsOnly(tool))
        throw new ToolRefusalError(
          `${name} ${tool}: orders are off for ${account}, so only tools that read are called. ` +
            `The person turns them on with ${broker.ordersSetting}.`,
        );
      const { data, isError } = await client.callTool(tool, args, signal);
      if (isError) throw new ToolRefusalError(`${name} ${tool}: ${oneLine(String(data))}`);
      const payload: Record<string, unknown> =
        data !== null && typeof data === "object" && !Array.isArray(data)
          ? { tool, ...(data as Record<string, unknown>) }
          : { tool, result: data };
      return { payload, provenance: { source: client.source } };
    },
  });
  return [list as Tool, call as Tool];
}
