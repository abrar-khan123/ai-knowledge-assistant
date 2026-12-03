import { useEffect, useState } from "react";
import { jsonApi } from "../api";
import { Badge, formatUptime } from "../components";
import { useToast } from "../context";

export default function Status() {
  const [status, setStatus] = useState(null);
  const [health, setHealth] = useState(null);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  async function load() {
    try {
      const [s, h] = await Promise.all([jsonApi("/api/system/status"), jsonApi("/health")]);
      setStatus(s);
      setHealth(h);
    } catch (err) {
      toast.error(err.message);
    }
  }

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function reindex() {
    setBusy(true);
    try {
      const res = await jsonApi("/api/system/reindex", { method: "POST" });
      toast.success(`Re-indexed ${res.reindexed} documents (${res.failed} failed)`);
      load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (!status) {
    return (
      <div className="mx-auto max-w-4xl space-y-4">
        <h1 className="text-2xl font-semibold text-ink-200">System status</h1>
        <div className="card p-6 text-sm text-ink-500">Loading…</div>
      </div>
    );
  }

  const rows = [
    ["LLM backend", `${status.llm_backend} - ${status.llm_model}`, status.llm_ok, status.llm_detail],
    [
      "Embeddings",
      `${status.embedding_backend} - ${status.embedding_model} (${status.embedding_dim}d)`,
      true,
      "cached under data/models; offline after setup",
    ],
    [
      "Database (SQLite)",
      `${status.db_size_mb} MB, WAL mode`,
      status.migrations_current,
      status.migrations_current ? "migrations at head" : "migrations out of date",
    ],
    ["Vector store", `${status.vector_count} chunks (ChromaDB, cosine)`, true, "per-user metadata filter enforced server-side"],
    ["Storage", `${status.storage_free_gb} GB free`, status.storage_free_gb > 0.5, "data/ directory"],
    ["Uptime", formatUptime(status.uptime_s), true, `version ${status.app_version}`],
  ];

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-ink-200">System status</h1>
          <p className="mt-1 text-sm text-ink-500">Live health of every component. Auto-refreshes every 15 s.</p>
        </div>
        <div className="flex gap-2">
          <button onClick={load} className="btn-ghost">
            Refresh
          </button>
          {!status.demo_mode && (
            <button onClick={reindex} disabled={busy} className="btn-gold">
              {busy ? "Re-indexing…" : "Re-index my documents"}
            </button>
          )}
        </div>
      </div>

      {health && (
        <div className="rounded-lg border border-ink-700 bg-ink-900 px-4 py-2 font-mono text-xs text-ink-500">
          GET /health → {JSON.stringify(health)}
        </div>
      )}

      <div className="card divide-y divide-ink-800">
        {rows.map(([label, value, ok, detail]) => (
          <div key={label} className="flex flex-wrap items-center justify-between gap-2 px-5 py-4">
            <div className="min-w-0">
              <p className="text-sm font-medium text-ink-200">{label}</p>
              <p className="text-xs text-ink-500">{value}</p>
            </div>
            <div className="flex items-center gap-3">
              <span className="hidden max-w-64 truncate text-xs text-ink-500 sm:block" title={detail}>
                {detail}
              </span>
              <Badge status={ok ? "ok" : "error"} />
            </div>
          </div>
        ))}
      </div>

      {status.demo_mode && (
        <p className="text-xs text-ink-500">
          Demo edition: sample data re-seeds on every container boot and a daily reset job clears conversations.
        </p>
      )}
    </div>
  );
}
