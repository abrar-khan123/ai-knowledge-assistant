import { useEffect, useRef, useState } from "react";
import { jsonApi } from "../api";
import { Badge, EmptyState, formatBytes } from "../components";
import { useConfig, useToast } from "../context";

export default function Documents() {
  const [docs, setDocs] = useState([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef(null);
  const config = useConfig();
  const toast = useToast();
  const uploadsEnabled = config?.uploads_enabled !== false;

  async function load() {
    try {
      setDocs(await jsonApi("/api/documents"));
    } catch (err) {
      toast.error(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function upload(files) {
    if (!files?.length) return;
    setUploading(true);
    try {
      for (const file of files) {
        const form = new FormData();
        form.append("file", file);
        const res = await jsonApi("/api/documents", { method: "POST", body: form });
        if (res.status === "ready") toast.success(`Indexed ${file.name} (${res.chunks} chunks)`);
        else toast.error(`${file.name}: ${res.error || res.status}`);
      }
      await load();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function remove(id, name) {
    if (!window.confirm(`Delete "${name}"? Vectors, file and metadata are removed.`)) return;
    try {
      await jsonApi(`/api/documents/${id}`, { method: "DELETE" });
      toast.success("Deleted");
      await load();
    } catch (err) {
      toast.error(err.message);
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-ink-200">Documents</h1>
          <p className="mt-1 text-sm text-ink-500">PDF, DOCX and TXT - validated, chunked and indexed locally.</p>
        </div>
      </div>

      {!uploadsEnabled ? (
        <div className="rounded-xl border border-gold-600/40 bg-gold-500/5 p-4 text-sm text-ink-300">
          Uploads are disabled in the public demo. The local edition accepts PDF, DOCX and TXT (up to 25 MB).
        </div>
      ) : (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            upload(e.dataTransfer.files);
          }}
          onClick={() => fileRef.current?.click()}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-10 text-center transition ${
            dragOver ? "border-gold-500 bg-gold-500/5" : "border-ink-700 hover:border-ink-600"
          }`}
          role="button"
          tabIndex={0}
          onKeyDown={(e) => e.key === "Enter" && fileRef.current?.click()}
        >
          <input
            ref={fileRef}
            type="file"
            className="hidden"
            accept=".pdf,.docx,.txt"
            multiple
            onChange={(e) => upload(e.target.files)}
          />
          {uploading ? (
            <div className="flex items-center justify-center gap-3 text-sm text-gold-400">
              <div className="h-5 w-5 animate-spin rounded-full border-2 border-ink-600 border-t-gold-500" />
              Parsing and indexing…
            </div>
          ) : (
            <>
              <p className="text-sm font-medium text-ink-300">Drop files here or click to upload</p>
              <p className="mt-1 text-xs text-ink-500">pdf, docx, txt - max 25 MB - magic-byte validated</p>
            </>
          )}
        </div>
      )}

      {loading ? (
        <div className="py-8 text-center text-sm text-ink-500">Loading…</div>
      ) : docs.length === 0 ? (
        <EmptyState title="No documents" hint="Upload your first document to start asking questions." />
      ) : (
        <div className="card overflow-hidden">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-ink-700 bg-ink-900 text-xs uppercase tracking-wider text-ink-500">
              <tr>
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Pages</th>
                <th className="px-4 py-3">Chunks</th>
                <th className="px-4 py-3">Size</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3" />
              </tr>
            </thead>
            <tbody className="divide-y divide-ink-800">
              {docs.map((d) => (
                <tr key={d.id} className="hover:bg-ink-900/60">
                  <td className="max-w-56 truncate px-4 py-3 text-ink-200" title={d.original_name}>
                    {d.original_name}
                  </td>
                  <td className="px-4 py-3 text-ink-500">{d.pages > 0 ? d.pages : "—"}</td>
                  <td className="px-4 py-3 text-ink-500">{d.chunk_count}</td>
                  <td className="px-4 py-3 text-ink-500">{formatBytes(d.size_bytes)}</td>
                  <td className="px-4 py-3">
                    <Badge status={d.status} />
                    {d.status === "failed" && d.error && (
                      <p className="mt-1 max-w-56 truncate text-xs text-red-400" title={d.error}>
                        {d.error}
                      </p>
                    )}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => remove(d.id, d.original_name)}
                      className="text-xs font-medium text-ink-500 transition hover:text-red-400"
                    >
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
