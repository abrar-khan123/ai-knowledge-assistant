// API layer: token storage, auto-refresh, cold-start "waking up" retries,
// and SSE consumption via fetch + ReadableStream (EventSource cannot POST).

const ACCESS_KEY = "rag.access_token";
const REFRESH_KEY = "rag.refresh_token";

export const tokens = {
  get access() {
    return localStorage.getItem(ACCESS_KEY);
  },
  get refresh() {
    return localStorage.getItem(REFRESH_KEY);
  },
  set({ access_token, refresh_token }) {
    if (access_token) localStorage.setItem(ACCESS_KEY, access_token);
    if (refresh_token) localStorage.setItem(REFRESH_KEY, refresh_token);
  },
  clear() {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

// Wake-up state broadcast (cold starts on free hosts can take 60-120 s).
const WAKE_EVENT = "app:wakeup";
function setWaking(isWaking, attempt = 0) {
  window.dispatchEvent(new CustomEvent(WAKE_EVENT, { detail: { waking: isWaking, attempt } }));
}
export function onWakeup(handler) {
  window.addEventListener(WAKE_EVENT, (e) => handler(e.detail));
  return () => window.removeEventListener(WAKE_EVENT, handler);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function withColdStartRetry(fn, { attempts = 40, baseDelay = 3000 } = {}) {
  let lastError;
  for (let i = 0; i < attempts; i++) {
    try {
      const res = await fn();
      if ([502, 503, 504].includes(res.status) && i < attempts - 1) {
        setWaking(true, i + 1);
        await sleep(baseDelay);
        continue;
      }
      setWaking(false);
      return res;
    } catch (err) {
      lastError = err;
      setWaking(true, i + 1);
      await sleep(baseDelay);
    }
  }
  setWaking(false);
  throw lastError || new Error("Service unavailable");
}

async function rawFetch(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (!(options.body instanceof FormData) && options.body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (tokens.access) headers["Authorization"] = `Bearer ${tokens.access}`;
  return fetch(path, { ...options, headers });
}

async function tryRefresh() {
  if (!tokens.refresh) return false;
  try {
    const res = await fetch("/api/auth/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: tokens.refresh }),
    });
    if (!res.ok) return false;
    tokens.set(await res.json());
    return true;
  } catch {
    return false;
  }
}

export async function api(path, options = {}, { retried = false } = {}) {
  const res = await withColdStartRetry(() => rawFetch(path, options));
  if (res.status === 401 && !retried && !path.startsWith("/api/auth/login")) {
    const refreshed = await tryRefresh();
    if (refreshed) return api(path, options, { retried: true });
    tokens.clear();
    window.dispatchEvent(new CustomEvent("app:logout"));
  }
  return res;
}

export async function jsonApi(path, options = {}) {
  const res = await api(path, options);
  let body = null;
  try {
    body = await res.json();
  } catch {
    /* empty body */
  }
  if (!res.ok) {
    const detail = body?.detail || `Request failed (${res.status})`;
    const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
    err.status = res.status;
    throw err;
  }
  return body;
}

// --- SSE chat streaming -------------------------------------------------------
// Events: meta {conversation_id, sources}, token {t}, error {message}, done.
export async function sseChat(body, handlers, signal) {
  const doFetch = () =>
    rawFetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
      body: JSON.stringify(body),
      signal,
    });

  let res;
  try {
    res = await withColdStartRetry(doFetch, { attempts: 40, baseDelay: 3000 });
  } catch (err) {
    handlers.onError?.("The service is waking up. Please try again in a moment.");
    return null;
  }

  if (!res.ok) {
    let detail = `Chat failed (${res.status})`;
    try {
      const b = await res.json();
      detail = b.detail || detail;
    } catch {}
    handlers.onError?.(detail);
    return null;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result = null;

  const dispatch = (raw) => {
    const lines = raw.split("\n");
    let event = "message";
    let data = "";
    for (const line of lines) {
      if (line.startsWith("event: ")) event = line.slice(7).trim();
      else if (line.startsWith("data: ")) data += line.slice(6);
    }
    if (!event || !data) return;
    let payload;
    try {
      payload = JSON.parse(data);
    } catch {
      payload = data;
    }
    if (event === "meta") {
      result = payload;
      handlers.onMeta?.(payload);
    } else if (event === "token") {
      handlers.onToken?.(payload.t);
    } else if (event === "error") {
      handlers.onError?.(payload.message);
    } else if (event === "done") {
      handlers.onDone?.(payload);
    }
  };

  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buffer.indexOf("\n\n")) !== -1) {
        const chunk = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        if (chunk.trim() && !chunk.trimStart().startsWith(":")) dispatch(chunk);
      }
    }
  } catch (err) {
    if (err.name === "AbortError") {
      handlers.onStop?.();
    } else {
      handlers.onError?.("Connection lost during streaming.");
    }
  }
  return result;
}
