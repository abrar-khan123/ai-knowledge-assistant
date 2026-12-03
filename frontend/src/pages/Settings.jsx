import { useNavigate } from "react-router-dom";
import { jsonApi } from "../api";
import { useAuth, useConfig, useToast } from "../context";

export default function Settings() {
  const { user, logout } = useAuth();
  const config = useConfig();
  const toast = useToast();
  const navigate = useNavigate();

  async function reindex() {
    try {
      const res = await jsonApi("/api/system/reindex", { method: "POST" });
      toast.success(`Re-indexed ${res.reindexed} documents`);
    } catch (err) {
      toast.error(err.message);
    }
  }

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-ink-200">Settings</h1>
        <p className="mt-1 text-sm text-ink-500">Account, application info and maintenance actions.</p>
      </div>

      <section className="card p-5">
        <h2 className="mb-4 font-medium text-ink-200">Account</h2>
        <dl className="grid grid-cols-[1fr_2fr] gap-y-3 text-sm">
          <dt className="text-ink-500">Email</dt>
          <dd className="text-ink-200">{user?.email}</dd>
          <dt className="text-ink-500">Display name</dt>
          <dd className="text-ink-200">{user?.display_name || "—"}</dd>
          <dt className="text-ink-500">Account type</dt>
          <dd className="text-ink-200">{user?.is_demo ? "Public demo" : "Registered local"}</dd>
        </dl>
        <div className="mt-4 flex gap-2">
          <button
            onClick={async () => {
              await logout();
              navigate("/login");
            }}
            className="btn-ghost"
          >
            Sign out
          </button>
        </div>
      </section>

      <section className="card p-5">
        <h2 className="mb-4 font-medium text-ink-200">Application</h2>
        <dl className="grid grid-cols-[1fr_2fr] gap-y-3 text-sm">
          <dt className="text-ink-500">Version</dt>
          <dd className="text-ink-200">{config?.app_version ?? "—"}</dd>
          <dt className="text-ink-500">Edition</dt>
          <dd className="text-ink-200">{config?.demo_mode ? "Public demo (single container)" : "Local edition (fully offline)"}</dd>
          <dt className="text-ink-500">Uploads</dt>
          <dd className="text-ink-200">{config?.uploads_enabled ? "Enabled (pdf, docx, txt)" : "Disabled in demo"}</dd>
          <dt className="text-ink-500">Streaming</dt>
          <dd className="text-ink-200">POST + Server-Sent Events with heartbeats and stop control</dd>
        </dl>
      </section>

      <section className="card p-5">
        <h2 className="mb-2 font-medium text-ink-200">Maintenance</h2>
        <p className="mb-3 text-xs text-ink-500">
          Re-embedding runs after an embedding-model change (the re-index rule). Documents are re-chunked and
          re-vectorized without changing conversations.
        </p>
        {!config?.demo_mode && (
          <button onClick={reindex} className="btn-gold">
            Re-index my documents
          </button>
        )}
      </section>
    </div>
  );
}
