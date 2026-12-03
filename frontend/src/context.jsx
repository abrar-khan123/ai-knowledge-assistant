import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { jsonApi, onWakeup, tokens } from "./api";

// --- Toasts -----------------------------------------------------------------
const ToastCtx = createContext(null);

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const idRef = useRef(0);

  const push = useCallback((message, kind = "error") => {
    const id = ++idRef.current;
    setToasts((t) => [...t, { id, message, kind }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 5000);
  }, []);

  const toast = useMemo(
    () => ({
      success: (m) => push(m, "success"),
      error: (m) => push(m, "error"),
      info: (m) => push(m, "info"),
    }),
    [push]
  );

  return (
    <ToastCtx.Provider value={toast}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-80 flex-col gap-2">
        {toasts.map((t) => (
          <div
            key={t.id}
            role="alert"
            className={`pointer-events-auto rounded-lg border px-4 py-3 text-sm shadow-lg ${
              t.kind === "success"
                ? "border-green-700/60 bg-ink-850 text-green-300"
                : t.kind === "info"
                  ? "border-ink-600 bg-ink-850 text-ink-200"
                  : "border-red-800/70 bg-ink-850 text-red-300"
            }`}
          >
            {t.message}
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export const useToast = () => useContext(ToastCtx);

// --- Auth ---------------------------------------------------------------------
const AuthCtx = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let alive = true;
    (async () => {
      if (!tokens.access) {
        setLoading(false);
        return;
      }
      try {
        const me = await jsonApi("/api/auth/me");
        if (alive) setUser(me);
      } catch {
        tokens.clear();
      } finally {
        if (alive) setLoading(false);
      }
    })();
    const onLogout = () => setUser(null);
    window.addEventListener("app:logout", onLogout);
    return () => {
      alive = false;
      window.removeEventListener("app:logout", onLogout);
    };
  }, []);

  const logout = useCallback(async () => {
    try {
      if (tokens.refresh) await jsonApi("/api/auth/logout", { method: "POST", body: JSON.stringify({ refresh_token: tokens.refresh }) });
    } catch {
      /* best effort */
    }
    tokens.clear();
    setUser(null);
  }, []);

  return <AuthCtx.Provider value={{ user, setUser, loading, logout }}>{children}</AuthCtx.Provider>;
}

export const useAuth = () => useContext(AuthCtx);

// --- Public app config (/api/config) -------------------------------------------
const ConfigCtx = createContext(null);

export function ConfigProvider({ children }) {
  const [config, setConfig] = useState(null);
  useEffect(() => {
    (async () => {
      try {
        setConfig(await jsonApi("/api/config"));
      } catch {
        /* leave null; UI handles */
      }
    })();
  }, []);
  return <ConfigCtx.Provider value={config}>{children}</ConfigCtx.Provider>;
}

export const useConfig = () => useContext(ConfigCtx);

// --- Waking-up overlay ----------------------------------------------------------
export function WakeUpOverlay() {
  const [state, setState] = useState({ waking: false, attempt: 0 });
  useEffect(() => onWakeup(setState), []);
  if (!state.waking) return null;
  return (
    <div className="fixed inset-0 z-[90] flex items-center justify-center bg-ink-950/95">
      <div className="card max-w-md p-8 text-center">
        <div className="mx-auto mb-4 h-10 w-10 animate-spin rounded-full border-2 border-ink-600 border-t-gold-500" />
        <h2 className="text-lg font-semibold text-gold-400">Waking up the assistant</h2>
        <p className="mt-2 text-sm text-ink-500">
          The service was asleep and is restarting (this can take up to 2 minutes on the free tier).
          Attempt {state.attempt} - we keep retrying automatically.
        </p>
      </div>
    </div>
  );
}
