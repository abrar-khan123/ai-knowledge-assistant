import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { jsonApi, tokens } from "../api";
import { useAuth, useConfig, useToast } from "../context";
import { Spinner } from "../components";

export default function Login() {
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [busy, setBusy] = useState(false);
  const { setUser } = useAuth();
  const config = useConfig();
  const toast = useToast();
  const navigate = useNavigate();

  const demo = config?.demo_credentials;

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    try {
      const path = mode === "login" ? "/api/auth/login" : "/api/auth/register";
      const body =
        mode === "login"
          ? { email, password }
          : { email, password, display_name: displayName || email.split("@")[0] };
      const result = await jsonApi(path, { method: "POST", body: JSON.stringify(body) });
      tokens.set(result);
      const me = await jsonApi("/api/auth/me");
      setUser(me);
      navigate("/dashboard");
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-ink-950 p-4">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <svg className="mx-auto mb-4" width="52" height="52" viewBox="0 0 32 32">
            <rect width="32" height="32" rx="7" fill="#16161F" />
            <path d="M16 6l2.5 5.9 6.5.6-4.9 4.3 1.5 6.2L16 19.7l-5.6 3.3 1.5-6.2L7 12.5l6.5-.6z" fill="#D4A843" />
          </svg>
          <h1 className="text-2xl font-semibold text-ink-200">Enterprise AI Knowledge Assistant</h1>
          <p className="mt-2 text-sm text-ink-500">Private, local-first RAG. Answers cite your documents.</p>
        </div>

        <div className="card p-6">
          <div className="mb-6 grid grid-cols-2 rounded-lg border border-ink-700 bg-ink-900 p-1 text-sm">
            {["login", "register"].map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className={`rounded-md py-1.5 transition ${mode === m ? "bg-gold-500/15 font-medium text-gold-400" : "text-ink-500 hover:text-ink-300"}`}
              >
                {m === "login" ? "Sign in" : "Create account"}
              </button>
            ))}
          </div>

          <form onSubmit={submit} className="space-y-4">
            {mode === "register" && (
              <div>
                <label className="label" htmlFor="name">Display name</label>
                <input id="name" className="input" value={displayName} onChange={(e) => setDisplayName(e.target.value)} placeholder="Alex Recruiter" />
              </div>
            )}
            <div>
              <label className="label" htmlFor="email">Email</label>
              <input id="email" type="email" required className="input" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" />
            </div>
            <div>
              <label className="label" htmlFor="password">Password</label>
              <input id="password" type="password" required minLength={8} className="input" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="At least 8 characters" />
            </div>
            <button type="submit" disabled={busy} className="btn-gold w-full">
              {busy ? <Spinner size="h-4 w-4" /> : mode === "login" ? "Sign in" : "Create account"}
            </button>
          </form>
        </div>

        {config?.demo_mode && demo && (
          <div className="mt-4 rounded-lg border border-gold-600/40 bg-gold-500/5 p-4 text-center text-sm text-ink-300">
            <p className="font-medium text-gold-400">Public demo</p>
            <p className="mt-1 text-xs text-ink-500">
              Sign in with <span className="font-mono text-gold-300">{demo.email}</span> / <span className="font-mono text-gold-300">{demo.password}</span>. Sample documents are pre-loaded; uploads and registration are disabled.
            </p>
            <button
              onClick={() => {
                setMode("login");
                setEmail(demo.email);
                setPassword(demo.password);
              }}
              className="btn-ghost mt-3 w-full"
            >
              Use demo account
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
