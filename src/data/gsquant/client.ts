// Copyright 2026 Tauric Research
// SPDX-License-Identifier: Apache-2.0
/**
 * A client for a gs-quant MCP server (`python -m gs_quant.mcp server`, or the bridge's own launcher),
 * over the streamable-HTTP transport: one JSON-RPC request per POST, answered as JSON or as an event
 * stream. It lists the server's tools and calls one. The session is opened on first use and opened
 * again once when the server has forgotten it (a restart).
 *
 * A failure of the server or its transport is a DataError, never a fact about the market; the bearer
 * token, when one is set, is sent only as a header and appears in no error raised from here.
 */
import { USER_AGENT } from "../../contracts/index.js";
import { ANSWER_BYTES } from "../../contracts/limits.js";
import { bounded } from "../bounded.js";
import { DataError } from "../errors.js";

export const SOURCE = "gs-quant";
/** How long one request may take: a Marquee dataset query behind the server can be slow. */
const REQUEST_MS = 60_000;
const PROTOCOL_VERSION = "2025-06-18";

export type GsQuantOptions = {
  /** The server's MCP endpoint, such as http://127.0.0.1:4301/mcp. */
  url: string;
  /** Sent as `Authorization: Bearer <token>`, for a server run with `--auth passthrough`. */
  token?: string;
  fetch?: typeof globalThis.fetch;
  /** The source results and errors name; gs-quant unless given. */
  source?: string;
  /** How errors name the server, when its address must not be shown (it holds a secret); the address unless given. */
  label?: string;
  /** What to do when nothing answers, said after the failure. */
  hint?: string;
};

/** A tool as the server lists it. */
export type GsQuantTool = {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
};

/** What a tool call answered: its data, and whether the tool itself reported an error. */
export type GsQuantResult = { data: unknown; isError: boolean };

type Rpc = { jsonrpc: "2.0"; id?: number; result?: unknown; error?: { code: number; message: string } };

export class GsQuantClient {
  readonly url: string;
  readonly source: string;
  readonly label: string;
  private readonly hint: string;
  private readonly token: string | undefined;
  private readonly fetch: typeof globalThis.fetch;
  private session: Promise<string | undefined> | undefined;
  private nextId = 1;

  constructor({ url, token, fetch = globalThis.fetch, source, label, hint }: GsQuantOptions) {
    this.url = url;
    this.source = source ?? SOURCE;
    this.label = label ?? url;
    this.hint = hint ?? "start the gs-quant MCP server (python -m gsq_bridge) and ask again";
    this.token = token;
    this.fetch = fetch;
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
    if (result.structuredContent !== undefined) return { data: result.structuredContent, isError: false };
    try {
      return { data: JSON.parse(text), isError: false };
    } catch {
      return { data: text, isError: false };
    }
  }

  /** One request in the session, opening it first; a forgotten session is opened again once. */
  private async request(method: string, params: unknown, signal?: AbortSignal): Promise<unknown> {
    for (let attempt = 0; ; attempt++) {
      this.session ??= this.open(signal);
      let session: string | undefined;
      try {
        session = await this.session;
      } catch (error) {
        this.session = undefined;
        throw error;
      }
      try {
        return await this.send(method, params, session, signal);
      } catch (error) {
        const forgotten =
          error instanceof DataError && (error.details.status === 404 || error.details.status === 400);
        if (!forgotten || attempt > 0 || !session) throw error;
        this.session = undefined;
      }
    }
  }

  private async open(signal?: AbortSignal): Promise<string | undefined> {
    const { session } = await this.post(
      {
        jsonrpc: "2.0",
        id: this.nextId++,
        method: "initialize",
        params: {
          protocolVersion: PROTOCOL_VERSION,
          capabilities: {},
          clientInfo: { name: USER_AGENT.split("/")[0], version: USER_AGENT.split("/")[1] ?? "0" },
        },
      },
      undefined,
      signal,
    );
    await this.post({ jsonrpc: "2.0", method: "notifications/initialized" }, session, signal);
    return session;
  }

  private async send(
    method: string,
    params: unknown,
    session: string | undefined,
    signal?: AbortSignal,
  ): Promise<unknown> {
    const id = this.nextId++;
    const { answer } = await this.post({ jsonrpc: "2.0", id, method, params }, session, signal);
    if (!answer) throw this.unavailable(`the server gave no answer to ${method}`);
    if (answer.error) {
      // Arguments the tool does not take are the caller's to change; anything else is the server failing.
      throw new DataError(answer.error.code === -32602 ? "invalid" : "unavailable", answer.error.message, {
        source: this.source,
        code: String(answer.error.code),
      });
    }
    return answer.result;
  }

  /** POST one message; the answer is the response with the message's id, read from JSON or an event stream. */
  private async post(
    body: { jsonrpc: "2.0"; id?: number; method: string; params?: unknown },
    session: string | undefined,
    signal?: AbortSignal,
  ): Promise<{ answer?: Rpc; session?: string }> {
    const limit = AbortSignal.timeout(REQUEST_MS);
    let response: Response;
    try {
      response = await this.fetch(this.url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Accept: "application/json, text/event-stream",
          "User-Agent": USER_AGENT,
          ...(session ? { "Mcp-Session-Id": session, "MCP-Protocol-Version": PROTOCOL_VERSION } : {}),
          ...(this.token ? { Authorization: `Bearer ${this.token}` } : {}),
        },
        body: JSON.stringify(body),
        signal: signal ? AbortSignal.any([signal, limit]) : limit,
      });
    } catch (error) {
      if (signal?.aborted) throw error;
      throw this.unavailable(
        limit.aborted
          ? `no answer from ${this.label} within ${REQUEST_MS / 1000}s`
          : `nothing is answering at ${this.label}; ${this.hint}`,
      );
    }
    if (response.status === 401 || response.status === 403) {
      throw new DataError("rejected", `the ${this.source} MCP server refused the credentials`, {
        source: this.source,
        status: response.status,
      });
    }
    if (!response.ok) {
      await response.body?.cancel().catch(() => {});
      throw new DataError("unavailable", `the ${this.source} MCP server answered ${response.status}`, {
        source: this.source,
        status: response.status,
      });
    }
    const opened = response.headers.get("mcp-session-id") ?? session;
    const found = { ...(opened ? { session: opened } : {}) };
    // A notification is accepted without a body.
    if (body.id === undefined || response.status === 202) {
      await response.body?.cancel().catch(() => {});
      return found;
    }
    let text: string;
    try {
      text = await bounded(response, ANSWER_BYTES, () =>
        this.unavailable("the answer is too long to read"),
      ).text();
    } catch (error) {
      if (signal?.aborted || error instanceof DataError) throw error;
      throw this.unavailable(`the answer from ${this.label} broke off`);
    }
    const stream = (response.headers.get("content-type") ?? "").includes("text/event-stream");
    for (const message of stream ? eventData(text) : [text]) {
      let parsed: unknown;
      try {
        parsed = JSON.parse(message);
      } catch {
        continue;
      }
      for (const item of Array.isArray(parsed) ? parsed : [parsed]) {
        if (item && typeof item === "object" && (item as Rpc).id === body.id) {
          return { ...found, answer: item as Rpc };
        }
      }
    }
    throw this.unavailable("the server's answer is not in a form this client reads");
  }

  private unavailable(message: string): DataError {
    return new DataError("unavailable", message, { source: this.source });
  }
}

/** The data of each event in a server-sent event stream, its lines joined. */
function eventData(text: string): string[] {
  return text
    .split(/\r?\n\r?\n/)
    .map((event) =>
      event
        .split(/\r?\n/)
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice(5).replace(/^ /, ""))
        .join("\n"),
    )
    .filter(Boolean);
}
