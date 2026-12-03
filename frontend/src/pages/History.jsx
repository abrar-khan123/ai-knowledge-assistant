import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { jsonApi } from "../api";
import { EmptyState } from "../components";
import { SourceChips } from "./Chat";
import { useToast } from "../context";

export default function History() {
  const [convos, setConvos] = useState([]);
  const [openId, setOpenId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  useEffect(() => {
    jsonApi("/api/conversations")
      .then(setConvos)
      .catch((err) => toast.error(err.message))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function toggle(id) {
    if (openId === id) {
      setOpenId(null);
      return;
    }
    setOpenId(id);
    setMessages([]);
    try {
      setMessages(await jsonApi(`/api/conversations/${id}/messages`));
    } catch (err) {
      toast.error(err.message);
    }
  }

  async function remove(id) {
    if (!window.confirm("Delete this conversation?")) return;
    try {
      await jsonApi(`/api/conversations/${id}`, { method: "DELETE" });
      setConvos((c) => c.filter((x) => x.id !== id));
      if (openId === id) setOpenId(null);
      toast.success("Deleted");
    } catch (err) {
      toast.error(err.message);
    }
  }

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h1 className="text-2xl font-semibold text-ink-200">Conversation history</h1>
        <p className="mt-1 text-sm text-ink-500">Everything you asked, with the sources used for each answer.</p>
      </div>

      {loading ? (
        <div className="py-8 text-center text-sm text-ink-500">Loading…</div>
      ) : convos.length === 0 ? (
        <EmptyState
          title="No conversations"
          hint="Start chatting to build history."
          action={
            <Link to="/chat" className="btn-gold">
              Open AI Chat
            </Link>
          }
        />
      ) : (
        <div className="space-y-3">
          {convos.map((c) => (
            <div key={c.id} className="card overflow-hidden">
              <div className="flex items-center justify-between px-4 py-3">
                <button onClick={() => toggle(c.id)} className="min-w-0 flex-1 text-left">
                  <p className="truncate text-sm font-medium text-ink-200">{c.title}</p>
                  <p className="text-xs text-ink-500">
                    {c.message_count} messages · updated {new Date(c.updated_at).toLocaleString()}
                  </p>
                </button>
                <button onClick={() => remove(c.id)} className="ml-3 text-xs text-ink-500 hover:text-red-400">
                  Delete
                </button>
              </div>
              {openId === c.id && (
                <div className="space-y-3 border-t border-ink-800 bg-ink-900/50 p-4">
                  {messages.length === 0 ? (
                    <p className="text-xs text-ink-500">Loading messages…</p>
                  ) : (
                    messages.map((m) => (
                      <div key={m.id} className={m.role === "user" ? "flex justify-end" : "flex justify-start"}>
                        <div className="max-w-[85%]">
                          <div
                            className={`rounded-2xl px-4 py-2.5 text-sm ${
                              m.role === "user"
                                ? "rounded-br-sm bg-gold-500/15 text-ink-200"
                                : "rounded-bl-sm border border-ink-700 bg-ink-850 text-ink-300"
                            }`}
                          >
                            <p className="whitespace-pre-wrap">{m.content}</p>
                          </div>
                          {m.role === "assistant" && <SourceChips sources={m.sources} onOpenSource={() => {}} />}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
