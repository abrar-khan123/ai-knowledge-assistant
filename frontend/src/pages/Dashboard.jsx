import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { jsonApi } from "../api";
import { Badge, EmptyState, formatBytes, formatUptime } from "../components";
import { useAuth } from "../context";

export default function Dashboard() {
  const { user } = useAuth();
  const [docs, setDocs] = useState([]);
  const [convos, setConvos] = useState([]);
  const [status, setStatus] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const [d, c, s] = await Promise.all([
          jsonApi("/api/documents"),
          jsonApi("/api/conversations"),
          jsonApi("/api/system/status"),
        ]);
        setDocs(d);
        setConvos(c);
        setStatus(s);
      } catch {
        /* page still renders */
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const readyDocs = docs.filter((d) => d.status === "ready").length;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-ink-200">Welcome back, {user?.display_name || "user"}</h1>
        <p className="mt-1 text-sm text-ink-500">Your private knowledge base, running entirely on this machine.</p>
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat documents={docs.length} readyDocs={readyDocs} convos={convos.length} vectors={status?.vector_count} status={status} />
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-medium text-ink-200">Recent documents</h2>
            <Link to="/documents" className="text-xs font-medium text-gold-400 hover:text-gold-300">
              Manage
            </Link>
          </div>
          {loading ? (
            <div className="py-8 text-center text-sm text-ink-500">Loading…</div>
          ) : docs.length === 0 ? (
            <EmptyState
              title="No documents yet"
              hint="Upload a PDF, DOCX or TXT file, then ask questions about it in AI Chat."
            />
          ) : (
            <ul className="divide-y divide-ink-800">
              {docs.slice(0, 5).map((d) => (
                <li key={d.id} className="flex items-center justify-between py-2.5">
                  <div className="min-w-0">
                    <p className="truncate text-sm text-ink-200">{d.original_name}</p>
                    <p className="text-xs text-ink-500">
                      {d.chunk_count} chunks {d.pages > 0 ? `· ${d.pages} pages` : ""} · {formatBytes(d.size_bytes)}
                    </p>
                  </div>
                  <Badge status={d.status} />
                </li>
              ))}
            </ul>
          )}
        </section>

        <section className="card p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-medium text-ink-200">Recent conversations</h2>
            <Link to="/chat" className="text-xs font-medium text-gold-400 hover:text-gold-300">
              Open chat
            </Link>
          </div>
          {loading ? (
            <div className="py-8 text-center text-sm text-ink-500">Loading…</div>
          ) : convos.length === 0 ? (
            <EmptyState title="No conversations yet" hint="Ask your first question in the AI Chat page." />
          ) : (
            <ul className="divide-y divide-ink-800">
              {convos.slice(0, 5).map((c) => (
                <li key={c.id} className="py-2.5">
                  <p className="truncate text-sm text-ink-200">{c.title}</p>
                  <p className="text-xs text-ink-500">{c.message_count} messages</p>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>

      {status && (
        <section className="card p-5">
          <h2 className="mb-3 font-medium text-ink-200">System</h2>
          <div className="grid grid-cols-2 gap-4 text-sm text-ink-500 sm:grid-cols-4">
            <p>
              LLM: <span className="text-ink-200">{status.llm_backend}</span> {status.llm_ok ? "(ok)" : "(down)"}
            </p>
            <p>
              Embeddings: <span className="text-ink-200">{status.embedding_backend}</span>
            </p>
            <p>
              Uptime: <span className="text-ink-200">{formatUptime(status.uptime_s)}</span>
            </p>
            <p>
              Version: <span className="text-ink-200">{status.app_version}</span>
            </p>
          </div>
        </section>
      )}
    </div>
  );
}

function Stat({ documents, readyDocs, convos, vectors, status }) {
  return (
    <>
      <div className="card p-5">
        <p className="text-xs font-medium uppercase tracking-wider text-ink-500">Documents</p>
        <p className="mt-2 text-2xl font-semibold text-gold-400">{documents}</p>
        <p className="mt-1 text-xs text-ink-500">{readyDocs} indexed and ready</p>
      </div>
      <div className="card p-5">
        <p className="text-xs font-medium uppercase tracking-wider text-ink-500">Conversations</p>
        <p className="mt-2 text-2xl font-semibold text-gold-400">{convos}</p>
        <p className="mt-1 text-xs text-ink-500">with memory and citations</p>
      </div>
      <div className="card p-5">
        <p className="text-xs font-medium uppercase tracking-wider text-ink-500">Vector chunks</p>
        <p className="mt-2 text-2xl font-semibold text-gold-400">{vectors ?? "—"}</p>
        <p className="mt-1 text-xs text-ink-500">ChromaDB, isolated per user</p>
      </div>
      <div className="card p-5">
        <p className="text-xs font-medium uppercase tracking-wider text-ink-500">LLM backend</p>
        <p className="mt-2 text-2xl font-semibold text-gold-400">{status?.llm_backend ?? "—"}</p>
        <p className="mt-1 text-xs text-ink-500">{status?.llm_ok ? "healthy" : "unavailable"}</p>
      </div>
    </>
  );
}
