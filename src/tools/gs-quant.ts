// Copyright 2026 Tauric Research
// SPDX-License-Identifier: Apache-2.0
/**
 * Goldman Sachs' gs-quant, reached through its MCP server: one tool lists what the server offers (its
 * time-series analytics, and Marquee datasets and the security master when it holds Marquee
 * credentials), the other calls one of them. Offered only when a server's address is set.
 */
import { z } from "zod";
import type { GsQuantClient, GsQuantTool } from "../data/gsquant/client.js";
import { SOURCE } from "../data/gsquant/client.js";
import { referenceTo } from "./references.js";
import { defineTool, ToolRefusalError } from "./tool.js";
import { oneLine, shortened } from "./tool-text.js";

/** A tool's parameters on one line: name, type, and whether it may be left out. */
function parameters(schema: Record<string, unknown>): string {
  const properties = (schema.properties ?? {}) as Record<string, Record<string, unknown>>;
  const required = new Set(Array.isArray(schema.required) ? (schema.required as string[]) : []);
  return Object.entries(properties)
    .map(([name, property]) => {
      const type =
        typeof property.type === "string"
          ? property.type
          : Array.isArray(property.anyOf)
            ? (property.anyOf as Record<string, unknown>[])
                .map((option) => option.type)
                .filter((option) => typeof option === "string" && option !== "null")
                .join("|") || "any"
            : "any";
      const choices = Array.isArray(property.enum) ? ` one of ${property.enum.join(", ")}` : "";
      const format = typeof property.format === "string" ? ` ${property.format}` : choices;
      const note = typeof property.description === "string" ? `: ${oneLine(property.description)}` : "";
      return `${name}${required.has(name) ? "" : "?"} (${type}${format})${note}`;
    })
    .join("; ");
}

/** A server's tool on one line: its name, what it does and what it takes. */
export function describeMcpTool(tool: GsQuantTool): string {
  const takes = parameters(tool.inputSchema);
  return oneLine(
    `${tool.name}: ${shortened(oneLine(tool.description), 600)}${takes ? ` Takes ${takes}` : ""}`,
  );
}

/** Lists the server's tools, so the model knows what `gs_quant` can call. */
export function gsQuantToolsTool(client: GsQuantClient) {
  return defineTool({
    name: "gs_quant_tools",
    description:
      "List what the connected gs-quant server offers: Goldman Sachs' quant library, with time-series " +
      "analytics (volatility, drawdown, Sharpe, beta, correlation, RSI, Bollinger bands, z-scores and " +
      "more) and, when the server holds Marquee credentials, Marquee datasets, the security master and " +
      "Marketview dashboards. Each line names a tool and what it takes; call one with gs_quant. Read the " +
      "list once before the first gs_quant call.",
    kind: "data",
    parallelSafe: true,
    input: z.object({
      matching: z
        .string()
        .max(80)
        .optional()
        .describe("Keep only the tools whose name or description holds this text"),
    }),
    output: z.object({ server: z.string(), tools: z.array(z.string()) }),
    label: ({ matching }) => matching ?? "",
    async run({ matching }, { signal }) {
      const all = await client.listTools(signal);
      const wanted = matching?.toLowerCase();
      const kept = wanted
        ? all.filter((tool) => `${tool.name} ${tool.description}`.toLowerCase().includes(wanted))
        : all;
      return {
        payload: { server: client.url, tools: kept.map(describeMcpTool) },
        provenance: { source: SOURCE },
        summary: `${kept.length} tool${kept.length === 1 ? "" : "s"}`,
      };
    },
  });
}

/**
 * Calls one of the server's tools. Its arguments may hold references to earlier results, so a
 * price_history result's dates and closes go to an analytic without being copied out by the model.
 */
export function gsQuantTool(client: GsQuantClient) {
  return defineTool({
    name: "gs_quant",
    description:
      "Call a tool of the connected gs-quant server by name, with the arguments gs_quant_tools lists for " +
      "it. An argument may be given directly or as a reference to an earlier result, such as " +
      `${referenceTo("e7", "dates")} and ${referenceTo("e7", "closes")} for a price_history result's ` +
      "series. A series it answers with comes back as dates and values, which later calls can reference.",
    // Compute: its arguments may hold references, which are put in place before it runs.
    kind: "compute",
    parallelSafe: true,
    input: z.object({
      tool: z
        .string()
        .regex(/^[A-Za-z0-9_.-]{1,100}$/)
        .describe("The tool's name, as gs_quant_tools lists it"),
      arguments: z.record(z.string(), z.unknown()).default({}).describe("The tool's arguments, by name"),
    }),
    output: z.record(z.string(), z.unknown()),
    table: ["dates", "values", "lower", "upper"],
    label: ({ tool, arguments: args }) => {
      const first = Object.values(args).find((value) => typeof value === "string" && value.length <= 30);
      return `${tool}${typeof first === "string" ? ` ${first}` : ""}`;
    },
    async run({ tool, arguments: args }, { signal }) {
      const { data, isError } = await client.callTool(tool, args, signal);
      if (isError) throw new ToolRefusalError(`gs_quant ${tool}: ${oneLine(String(data))}`);
      const payload: Record<string, unknown> =
        data !== null && typeof data === "object" && !Array.isArray(data)
          ? { tool, ...(data as Record<string, unknown>) }
          : { tool, result: data };
      const dates = payload.dates;
      const last = Array.isArray(dates) ? dates.at(-1) : undefined;
      return {
        payload,
        provenance: {
          source: SOURCE,
          ...(typeof last === "string" && /^\d{4}-\d{2}-\d{2}/.test(last)
            ? { as_of: last.slice(0, 10) }
            : {}),
        },
      };
    },
  });
}
