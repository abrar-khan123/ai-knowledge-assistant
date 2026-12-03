import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { jsonApi, sseChat } from "../api";
import { EmptyState, Modal, Spinner } from "../components";
import { useConfig, useToast } from "../context";

const WELCOME = {
  role: "assistant",
  content: "Chat normally, or enable Document Q&A when you want answers grounded in your uploaded files.",
  sources: [],
};

export default function Chat() {
  const { conversationId } = useParams();
  const navigate = useNavigate();
  const config = useConfig();
  const toast = useToast();

  const [conversations, setConversations] = useState([]);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [streamText, setStreamText] = useState("");
  const [streamSources, setStreamSources] = useState([]);
  const [sourceModal, setSourceModal] = useState(null);
  const [docFilter, setDocFilter] = useState([]);
  const [documentMode, setDocumentMode] = useState(false);
  const [docs, setDocs] = useState([]);
  const abortRef = useRef(null);
  const messageAreaRef = useRef(null);

  const demoMode = config?.demo_mode === true;
  const maxChars = config?.max_message_chars || 8000;

  useEffect(() => {
    loadConversations();
    jsonApi("/api/documents")
      .then(setDocs)
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (conversationId) loadMessages(conversationId);
    else setMessages([]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [conversationId]);

  useEffect(() => {
    const area = messageAreaRef.current;

    if (area) {
      area.scrollTop = area.scrollHeight;
    }
  }, [messages, streamText]);

  async function loadConversations() {
    try {
      setConversations(await jsonApi("/api/conversations"));
    } catch {
      /* sidebar stays empty */
    }
  }

  async function loadMessages(id) {
    try {
      setMessages(await jsonApi(`/api/conversations/${id}/messages`));
    } catch (err) {
      toast.error(err.message);
    }
  }

  function stop() {
    abortRef.current?.abort();
    abortRef.current = null;
  }

  async function send(e) {
    e.preventDefault();
    const text = input.trim();
    if (!text || streaming) return;
    if (demoMode && text.length > maxChars) {
      toast.error(`Demo messages are limited to ${maxChars} characters.`);
      return;
    }
    setInput("");
    setStreaming(true);
    setStreamText("");
    setStreamSources([]);
    setMessages((m) => [...m, { id: "tmp-user", role: "user", content: text, sources: [] }]);

    const controller = new AbortController();
    abortRef.current = controller;

    const handlers = {
      onMeta: (meta) => {
        setStreamSources(meta.sources || []);
        if (!conversationId && meta.conversation_id) {
          navigate(`/chat/${meta.conversation_id}`, { replace: true });
        }
      },
      onToken: (t) => setStreamText((s) => s + t),
      onError: (msg) => {
        toast.error(msg);
        setMessages((m) => (m[m.length - 1]?.id === "tmp-user" ? m.slice(0, -1) : m));
      },
      onStop: () => toast.info("Generation stopped - partial answer kept."),
      onDone: async () => {
        setStreaming(false);
        abortRef.current = null;
        if (conversationId) await loadMessages(conversationId);
        setStreamText("");
        setStreamSources([]);
        loadConversations();
      },
    };

    try {
      await sseChat(
        {
          message: text,
          conversation_id: conversationId || null,
          document_ids: docFilter.length ? docFilter : null,
          document_mode: documentMode,
        },
        handlers,
        controller.signal
      );
    } finally {
      // If the stream ended without a done event (e.g. client abort), refresh.
      if (conversationId) {
        await loadMessages(conversationId).catch(() => {});
      }
      setStreaming(false);
      abortRef.current = null;
      setStreamText("");
      setStreamSources([]);
      loadConversations();
    }
  }

  const charCount = input.length;
  const overLimit = demoMode && charCount > maxChars;

  return (
    <div className="flex h-full min-h-0 w-full gap-0 overflow-hidden">
      {/* Conversation list */}
      <aside className="hidden h-full w-64 shrink-0 flex-col border-r border-ink-800 lg:flex">
        <button onClick={() => navigate("/chat")} className="btn-gold m-3">
          + New conversation
        </button>
        <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
          {conversations.length === 0 && <p className="px-3 py-4 text-xs text-ink-500">No conversations yet.</p>}
          {conversations.map((c) => (
            <div
              key={c.id}
              className={`group flex items-center justify-between rounded-lg px-3 py-2 text-sm ${
                c.id === conversationId ? "bg-gold-500/10 text-gold-400" : "text-ink-300 hover:bg-ink-800"
              }`}
            >
              <button onClick={() => navigate(`/chat/${c.id}`)} className="min-w-0 flex-1 truncate text-left" title={c.title}>
                {c.title}
              </button>
              <button
                onClick={async (e) => {
                  e.stopPropagation();
                  if (!window.confirm("Delete this conversation?")) return;
                  await jsonApi(`/api/conversations/${c.id}`, { method: "DELETE" }).catch(() => {});
                  if (c.id === conversationId) navigate("/chat");
                  loadConversations();
                }}
                className="ml-2 hidden text-ink-500 hover:text-red-400 group-hover:block"
                aria-label={`Delete ${c.title}`}
              >
                ×
              </button>
            </div>
          ))}
        </div>
        {docs.length > 0 && (
          <div className="border-t border-ink-800 p-3">
            <p className="label">Scope retrieval to documents</p>
            <div className="max-h-32 space-y-1 overflow-y-auto">
              {docs.map((d) => (
                <label key={d.id} className="flex items-center gap-2 text-xs text-ink-300">
                  <input
                    type="checkbox"
                    checked={docFilter.includes(d.id)}
                    onChange={(e) =>
                      setDocFilter((f) => (e.target.checked ? [...f, d.id] : f.filter((x) => x !== d.id)))
                    }
                    className="accent-gold-500"
                  />
                  <span className="truncate">{d.original_name}</span>
                </label>
              ))}
            </div>
          </div>
        )}
      </aside>

      {/* Chat area */}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
        <div
          ref={messageAreaRef}
          className="min-h-0 flex-1 overflow-y-auto overscroll-contain p-4 md:p-6"
        >
          <div className="mx-auto max-w-3xl space-y-4">
            {messages.length === 0 && !streaming && (
              <div className="card mx-auto mt-6 max-w-lg p-6 text-center">
                <p className="text-sm text-ink-300">{WELCOME.content}</p>
              </div>
            )}
            {messages.map((m) =>
              m.role === "user" ? (
                <div key={m.id} className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-gold-500/15 px-4 py-2.5 text-sm text-ink-200">
                    {m.content}
                  </div>
                </div>
              ) : (
                <AssistantMessage key={m.id} message={m} onOpenSource={setSourceModal} />
              )
            )}
            {streaming && (
              <div>
                <div className="rounded-2xl rounded-bl-sm border border-ink-700 bg-ink-850 px-4 py-3 text-sm text-ink-200">
                  {streamText ? (
                    <p className="whitespace-pre-wrap">{streamText}</p>
                  ) : (
                    <span className="inline-flex items-center gap-2 text-ink-500">
                      <Spinner size="h-4 w-4" /> retrieving context and thinking…
                    </span>
                  )}
                  {streamSources.length > 0 && (
                    <SourceChips sources={streamSources} onOpenSource={setSourceModal} />
                  )}
                </div>
                <button onClick={stop} className="btn-ghost mt-2">
                  <svg width="12" height="12" viewBox="0 0 12 12"><rect width="12" height="12" rx="2" fill="currentColor" /></svg>
                  Stop
                </button>
              </div>
            )}
            
          </div>
        </div>

        {/* Composer */}
        <form onSubmit={send} className="shrink-0 border-t border-ink-800 bg-ink-900/60 p-3 md:p-4">
        <div className="mx-auto mb-3 flex max-w-3xl items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => setDocumentMode((v) => !v)}
          aria-pressed={documentMode}
          className={`rounded-full border px-3 py-2 text-xs font-medium ${
            documentMode
              ? "border-gold-600 bg-gold-500/10 text-gold-300"
              : "border-ink-700 bg-ink-800 text-ink-300"
          }`}
        >
          {documentMode ? "● Document Q&A ON" : "○ General Chat ON"}
        </button>
        
        <span className="text-xs text-ink-500">
          {documentMode ? "Searching your documents" : "Normal AI conversation"}
        </span>
      </div>
          <div className="mx-auto flex max-w-3xl items-end gap-2">
            <textarea
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) send(e);
              }}
              rows={2}
              placeholder={
                documentMode
                  ? "Ask about your documents…"
                  : "Message the assistant…"
              }
              className="input max-h-40 flex-1 resize-none"
              aria-label="Message"
            />
            <button type="submit" disabled={!input.trim() || streaming || overLimit} className="btn-gold h-10 px-5">
              Send
            </button>
          </div>
          <div className="mx-auto mt-1 flex max-w-3xl justify-between text-[11px] text-ink-500">
            <span>
              {demoMode
                ? `Demo: ${maxChars} chars per message, 10 messages/hour per IP`
                : documentMode
                  ? "Answers grounded in your documents with page citations"
                  : "General conversation mode"}
            </span>
            {demoMode && <span className={overLimit ? "text-red-400" : ""}>{charCount}/{maxChars}</span>}
          </div>
        </form>
      </div>

      <SourceModal source={sourceModal} onClose={() => setSourceModal(null)} />
    </div>
  );
}

function AssistantMessage({ message, onOpenSource }) {
  return (
    <div className="flex justify-start">
      <div className="max-w-[85%]">
        <div className="rounded-2xl rounded-bl-sm border border-ink-700 bg-ink-850 px-4 py-3 text-sm text-ink-200">
          <p className="whitespace-pre-wrap">{message.content}</p>
        </div>
        <SourceChips sources={message.sources || []} onOpenSource={onOpenSource} />
      </div>
    </div>
  );
}

export function SourceChips({ sources, onOpenSource }) {
  if (!sources?.length) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {sources.map((s) => (
        <button
          key={s.index}
          onClick={() => onOpenSource(s)}
          className="rounded-full border border-gold-600/50 bg-gold-500/10 px-2.5 py-1 text-[11px] font-medium text-gold-300 transition hover:bg-gold-500/20"
          title={`Score ${s.score?.toFixed?.(2) || s.score}`}
        >
          [{s.index}] {s.filename}
          {s.page > 0 ? ` · p.${s.page}` : ""}
        </button>
      ))}
    </div>
  );
}

function SourceModal({ source, onClose }) {
  return (
    <Modal open={!!source} onClose={onClose} title={source ? `Source [${source.index}]: ${source.filename}` : ""}>
      {source && (
        <div className="space-y-3 text-sm">
          <div className="flex gap-4 text-xs text-ink-500">
            <span>Page: {source.page > 0 ? source.page : "—"}</span>
            <span>Chunk: {source.chunk_index}</span>
            <span>Similarity: {typeof source.score === "number" ? source.score.toFixed(3) : source.score}</span>
          </div>
          <blockquote className="whitespace-pre-wrap rounded-lg border border-ink-700 bg-ink-900 p-4 text-ink-300">
            {source.snippet}
          </blockquote>
        </div>
      )}
    </Modal>
  );
}
