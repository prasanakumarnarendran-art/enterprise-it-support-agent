type Entry = {
  at: string;
  mode: string;
  status: number;
  ms: number;
  route: string;
  model: string;
  calls: number;
  input_tokens: number | null;
  output_tokens: number | null;
  estimated_usd: number | null;
  tools: { name: string; ms: number }[];
};

export type UsageRows = Entry[];

const dollars = (value: number | null) =>
  value === null
    ? "Unavailable"
    : value === 0
      ? "$0"
      : value < 0.000001
        ? "<$0.000001"
        : "$" + value.toFixed(6);
const names: Record<string, string> = {
  direct: "Direct chat",
  langchain: "LangChain",
  langgraph: "LangGraph",
};

export function Usage({ rows }: { rows: UsageRows }) {
  if (!rows.length)
    return <p>No activity yet. Send a message to see your usage here.</p>;
  const sum = (
    key: "input_tokens" | "output_tokens" | "estimated_usd" | "ms",
  ) => rows.reduce((total, row) => total + (row[key] ?? 0), 0);
  const partial = rows.some(
    (row) => row.estimated_usd === null || row.input_tokens === null,
  );
  const known = rows.some((row) => row.estimated_usd !== null);
  const stats = [
    ["Requests", rows.length],
    [
      "Success rate",
      Math.round(
        (100 * rows.filter((row) => row.status < 400).length) / rows.length,
      ) + "%",
    ],
    ["Avg. latency", Math.round(sum("ms") / rows.length) + " ms"],
    ["Est. cost", dollars(known ? sum("estimated_usd") : null)],
  ];
  return (
    <>
      <p className="text-sm text-slate-600">
        Your latest {rows.length} chat requests · Last 30 days
      </p>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 my-5">
        {stats.map(([label, value]) => (
          <div
            key={label}
            className="rounded-xl border border-emerald-900/15 p-3 bg-white"
          >
            <small>{label}</small>
            <div className="text-lg font-semibold break-words">{value}</div>
          </div>
        ))}
      </div>
      <div className="rounded-xl bg-emerald-950 text-white p-5">
        <div className="font-semibold mb-3">Reported tokens</div>
        <div className="flex justify-between text-sm gap-2">
          <span>Input · {sum("input_tokens").toLocaleString()}</span>
          <span>Output · {sum("output_tokens").toLocaleString()}</span>
        </div>
        <div className="flex h-2 rounded-full mt-3 overflow-hidden bg-white/15">
          <div
            className="bg-emerald-300"
            style={{ flex: sum("input_tokens") }}
          />
          <div
            className="bg-amber-200"
            style={{ flex: sum("output_tokens") }}
          />
        </div>
      </div>
      <p className="my-4 text-sm text-slate-600">
        Costs are estimates in USD.{" "}
        {partial ? "Totals exclude unavailable measurements. " : ""}Local
        diagnostics use no model tokens.
      </p>
      <h3>Recent requests</h3>
      {rows.map((row, i) => (
        <article key={row.at + i}>
          <div className="flex items-center justify-between gap-2">
            <strong>{names[row.mode] || row.mode}</strong>
            <span className={row.status < 400 ? "tag" : "text-red-700 text-sm"}>
              {row.status < 400 ? "Success" : "Error " + row.status}
            </span>
          </div>
          <small>
            {new Date(row.at).toLocaleString()} · {row.ms} ms ·{" "}
            {dollars(row.estimated_usd)}
          </small>
          <p className="text-sm">
            {row.model || "No model call"} · {row.input_tokens ?? "—"} in /{" "}
            {row.output_tokens ?? "—"} out
          </p>
          {row.tools.map((tool, j) => (
            <small key={j}>
              {tool.name} · {tool.ms} ms
            </small>
          ))}
        </article>
      ))}
    </>
  );
}
