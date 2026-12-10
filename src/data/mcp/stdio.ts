// Copyright 2026 Tauric Research
// SPDX-License-Identifier: Apache-2.0
/**
 * A client for an MCP server run as a child process, over the stdio transport: one JSON-RPC message
 * per line each way. It lists the server's tools and calls one. The process is started on first use
 * and started again when it has ended; it ends with this one.
 *
 * The server holds its own credentials (a broker's keys, say): none passes through here. A failure of
 * the server or its transport is a DataError, never a fact about the market or an account.
 */
import { type ChildProcessWithoutNullStreams, spawn } from "node:child_process";
import { USER_AGENT } from "../../contracts/index.js";
import { ANSWER_BYTES } from "../../contracts/limits.js";
import { DataError } from "../errors.js";
import type { GsQuantResult, GsQuantTool } from "../gsquant/client.js";

/** How long the server may take to start and answer `initialize`: a first run may install it. */
const START_MS = 120_000;
/** How long one request may take. */
const REQUEST_MS = 60_000;
const PROTOCOL_VERSION = "2025-06-18";

export type StdioMcpOptions = {
  /** The source results and errors name, such as "Alpaca (paper)". */
  source: string;
  /** The program and its arguments. */
  command: readonly [string, ...string[]];
  /** Variables set for the server, over this process's own. */
  env?: Record<string, string>;
  /** What to do when the server cannot be started, said after the failure. */
  hint?: string;
};

/** What every MCP client here does, whatever its transport. */
export type McpClient = {
  readonly source: string;
  listTools(signal?: AbortSignal): Promise<GsQuantTool[]>;
  callTool(name: string, args: Record<string, unknown>, signal?: AbortSignal): Promise<GsQuantResult>;
};

type Rpc = { jsonrpc: "2.0"; id?: number; result?: unknown; error?: { code: number; message: string } };
type Waiting = { resolve(answer: Rpc): void; reject(error: Error): void };
type Running = { child: ChildProcessWithoutNullStreams; waiting: Map<number, Waiting> };

export class StdioMcpClient implements McpClient {
  readonly source: string;
  private readonly options: StdioMcpOptions;
  private running: Promise<Running> | undefined;
  private nextId = 1;

  constructor(options: StdioMcpOptions) {
    this.source = options.source;
    this.options = options;
  }

  async listTools(signal?: AbortSignal): Promise<GsQuantTool[]> {
    const tools: GsQuantTool[] = [];
    let cursor: string | undefined;
    do {
      const page = (await this.request("tools/list", cursor ? { cursor } : {}, signal)) as {
        tools?: { name: string; description?: string; inputSchema?: Record<string, unknown> }[];
        nextCursor?: string;
      };
      for (const tool of page.tools ?? []) {
        tools.push({
          name: tool.name,
          description: tool.description ?? "",
          inputSchema: tool.inputSchema ?? {},
        });
      }
      cursor = page.nextCursor;
    } while (cursor);
    return tools;
  }

  async callTool(name: string, args: Record<string, unknown>, signal?: AbortSignal): Promise<GsQuantResult> {
    const result = (await this.request("tools/call", { name, arguments: args }, signal)) as {
      content?: { type: string; text?: string }[];
      structuredContent?: unknown;
      isError?: boolean;
    };
    const text = (result.content ?? [])
      .filter((part) => part.type === "text" && typeof part.text === "string")
      .map((part) => part.text)
      .join("\n");
    if (result.isError) return { data: text || "the tool reported an error", isError: true };
    try {
      return { data: JSON.parse(text), isError: false };
    } catch {
      if (!text && result.structuredContent !== undefined)
        return { data: result.structuredContent, isError: false };
      return { data: text, isError: false };
    }
  }

  /** End the server, if it runs. */
  close(): void {
    const running = this.running;
    this.running = undefined;
    running?.then(
      ({ child }) => child.kill(),
      () => {},
    );
  }

  private async request(method: string, params: unknown, signal?: AbortSignal): Promise<unknown> {
    signal?.throwIfAborted();
    this.running ??= this.start();
    let running: Running;
    try {
      running = await this.running;
    } catch (error) {
      this.running = undefined;
      throw error;
    }
    const answer = await this.send(running, method, params, REQUEST_MS, signal);
    if (answer.error) {
      // Arguments the tool does not take are the caller's to change; anything else is the server failing.
      throw new DataError(answer.error.code === -32602 ? "invalid" : "unavailable", answer.error.message, {
        source: this.source,
        code: String(answer.error.code),
      });
    }
    return answer.result;
  }

  private async start(): Promise<Running> {
    const [program, ...args] = this.options.command;
    const waiting = new Map<number, Waiting>();
    const child = spawn(program, args, {
      env: { ...process.env, ...this.options.env },
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true,
    });
    const running: Running = { child, waiting };
    const end = (error: Error) => {
      if (this.running && !child.killed) child.kill();
      for (const one of waiting.values()) one.reject(error);
      waiting.clear();
      this.running = undefined;
    };
    const hint = this.options.hint ? `; ${this.options.hint}` : "";
    child.once("error", () =>
      end(this.unavailable(`the ${this.source} MCP server could not be started${hint}`)),
    );
    child.once("exit", () => end(this.unavailable(`the ${this.source} MCP server stopped${hint}`)));
    // What the server logs is not read; the pipe is drained so the server never waits on it.
    child.stderr.resume();
    child.stdin.on("error", () => {});
    // The server must not keep this process running once its own work is done.
    child.unref();
    for (const stream of [child.stdin, child.stdout, child.stderr])
      (stream as unknown as { unref?(): void }).unref?.();
    process.once("exit", () => child.kill());

    let pending = "";
    child.stdout.setEncoding("utf8");
    child.stdout.on("data", (chunk: string) => {
      pending += chunk;
      if (pending.length > ANSWER_BYTES) {
        pending = "";
        return end(this.unavailable("the answer is too long to read"));
      }
      for (let at = pending.indexOf("\n"); at >= 0; at = pending.indexOf("\n")) {
        const line = pending.slice(0, at).trim();
        pending = pending.slice(at + 1);
        if (!line) continue;
        let parsed: unknown;
        try {
          parsed = JSON.parse(line);
        } catch {
          continue;
        }
        const id = (parsed as Rpc | null)?.id;
        const one = typeof id === "number" ? waiting.get(id) : undefined;
        if (!one || (parsed as { method?: unknown }).method !== undefined) continue;
        waiting.delete(id as number);
        one.resolve(parsed as Rpc);
      }
    });

    const opened = await this.send(
      running,
      "initialize",
      {
        protocolVersion: PROTOCOL_VERSION,
        capabilities: {},
        clientInfo: { name: USER_AGENT.split("/")[0], version: USER_AGENT.split("/")[1] ?? "0" },
      },
      START_MS,
    ).catch((error) => {
      child.kill();
      throw error;
    });
    if (opened.error) {
      child.kill();
      throw this.unavailable(`the ${this.source} MCP server refused to start a session`);
    }
    child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" })}\n`);
    return running;
  }

  private send(
    { child, waiting }: Running,
    method: string,
    params: unknown,
    within: number,
    signal?: AbortSignal,
  ): Promise<Rpc> {
    const id = this.nextId++;
    return new Promise<Rpc>((resolve, reject) => {
      const done = () => {
        clearTimeout(timer);
        signal?.removeEventListener("abort", aborted);
        waiting.delete(id);
      };
      const timer = setTimeout(() => {
        done();
        reject(this.unavailable(`no answer from the ${this.source} MCP server within ${within / 1000}s`));
      }, within);
      const aborted = () => {
        done();
        reject(signal?.reason instanceof Error ? signal.reason : new Error("aborted"));
      };
      signal?.addEventListener("abort", aborted, { once: true });
      waiting.set(id, {
        resolve: (answer) => {
          done();
          resolve(answer);
        },
        reject: (error) => {
          done();
          reject(error);
        },
      });
      child.stdin.write(`${JSON.stringify({ jsonrpc: "2.0", id, method, params })}\n`);
    });
  }

  private unavailable(message: string): DataError {
    return new DataError("unavailable", message, { source: this.source });
  }
}
