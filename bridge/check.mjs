// Checks the bridge end to end, without a model: TradingAgents' own tools fetch SPY and AAPL bars,
// then gs_quant runs gs-quant analytics on them by reference, through the running MCP server.
//   node bridge/check.mjs [path to the built TradingAgents, default: the folder above]
import path from "node:path";
import { pathToFileURL } from "node:url";

const root = path.resolve(process.argv[2] ?? path.join(import.meta.dirname, ".."));
const load = (file) => import(pathToFileURL(path.join(root, "dist", file)).href);
const url = process.env.GS_QUANT_MCP_URL ?? "http://127.0.0.1:4301/mcp";

const { GsQuantClient } = await load("data/gsquant/client.js");
const { gsQuantTool, gsQuantToolsTool } = await load("tools/gs-quant.js");
const { priceHistoryTool } = await load("tools/price-history.js");
const { ToolRegistry } = await load("tools/registry.js");
const { EvidenceStore } = await load("tools/evidence-store.js");
const { dataProviders } = await load("engine/factory.js");
const { route } = await load("data/router.js");

const clock = () => new Date();
const { capabilities } = route(dataProviders({}, clock), {});
const client = new GsQuantClient({ url });
const tools = [priceHistoryTool(capabilities.priceHistory, clock), gsQuantToolsTool(client), gsQuantTool(client)];
const registry = new ToolRegistry(tools);
const allowed = new Set(tools.map((tool) => tool.name));
const store = new EvidenceStore();
const signal = new AbortController().signal;

let step = 0;
let failures = 0;
async function call(name, args, { expectFailure = false } = {}) {
  step += 1;
  const outcome = await registry.execute(
    { callId: `c${step}`, name, args },
    allowed,
    { signal, clock, evidence: store.scope("t1", "main", step, signal) },
  );
  const ok = Boolean(outcome.failure) === expectFailure;
  if (!ok) failures += 1;
  console.log(`\n=== ${ok ? "ok  " : "FAIL"} ${name} ${JSON.stringify(args).slice(0, 110)}`);
  console.log(outcome.output.split("\n").slice(0, 14).join("\n").slice(0, 1800));
  return outcome;
}

await call("gs_quant_tools", {});


const aapl = await call("price_history", { symbol: "AAPL", period: "1y" });
const spy = await call("price_history", { symbol: "SPY", period: "1y" });
const ref = (outcome, field) => ({ ref: outcome.evidence, path: field });
const series = (outcome) => ({ dates: ref(outcome, "dates"), values: ref(outcome, "closes") });

await call("gs_quant", { tool: "timeseries", arguments: { function: "volatility", ...series(aapl), params: { w: 22 } } });
await call("gs_quant", { tool: "timeseries", arguments: { function: "max_drawdown", ...series(aapl) } });
await call("gs_quant", { tool: "timeseries", arguments: { function: "bollinger_bands", ...series(aapl), params: { w: 20, k: 2 } } });
await call("gs_quant", { tool: "timeseries", arguments: { function: "relative_strength_index", ...series(aapl) } });
await call("gs_quant", {
  tool: "timeseries",
  arguments: {
    function: "beta",
    ...series(aapl),
    benchmark_dates: ref(spy, "dates"),
    benchmark_values: ref(spy, "closes"),
    params: { w: 60 },
  },
});
// Failures the model must be able to read and act on.
await call("gs_quant", { tool: "timeseries", arguments: { function: "beta", ...series(aapl) } }, { expectFailure: true });
await call("gs_quant", { tool: "no_such_tool", arguments: {} }, { expectFailure: true });

console.log(failures ? `\n${failures} check(s) failed` : "\nAll checks passed");
process.exit(failures ? 1 : 0);
