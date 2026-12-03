import { NavLink, Navigate, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useAuth, useConfig } from "./context";
import Login from "./pages/Login";
import Dashboard from "./pages/Dashboard";
import Chat from "./pages/Chat";
import Documents from "./pages/Documents";
import History from "./pages/History";
import Status from "./pages/Status";
import Settings from "./pages/Settings";
import { Spinner } from "./components";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: "M3 12l9-9 9 9M5 10v10h5v-6h4v6h5V10" },
  { to: "/chat", label: "AI Chat", icon: "M4 5h16v10H9l-5 4V5z" },
  { to: "/documents", label: "Documents", icon: "M6 3h8l4 4v14H6V3zm8 0v4h4" },
  { to: "/history", label: "Conversations", icon: "M12 8v4l3 3M3 12a9 9 0 103-6.7" },
  { to: "/status", label: "System Status", icon: "M12 3a9 9 0 100 18 9 9 0 000-18zm0 5v4l3 2" },
  { to: "/settings", label: "Settings", icon: "M12 9a3 3 0 100 6 3 3 0 000-6zm7 3l2-1-1-3-2 .5a6 6 0 00-2-1.2L15.5 5h-3L12 6.3a6 6 0 00-2 1.2L8 7 7 10l2 1a6 6 0 000 2l-2 1 1 3 2-.5a6 6 0 002 1.2l.5 1.3h3l.5-1.3a6 6 0 002-1.2l2 .5 1-3-2-1a6 6 0 000-2z" },
];

function Shell({ children }) {
  const { user, logout } = useAuth();
  const config = useConfig();
  const navigate = useNavigate();
  const location = useLocation();
  const isChatPage =
    location.pathname === "/chat" ||
    location.pathname.startsWith("/chat/");

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-ink-950">
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* Sidebar */}
        <aside className="hidden h-full w-60 shrink-0 flex-col border-r border-ink-800 bg-ink-900 md:flex">
          <div className="flex items-center gap-2 border-b border-ink-800 px-5 py-4">
            <svg width="26" height="26" viewBox="0 0 32 32">
              <rect width="32" height="32" rx="7" fill="#16161F" />
              <path d="M16 6l2.5 5.9 6.5.6-4.9 4.3 1.5 6.2L16 19.7l-5.6 3.3 1.5-6.2L7 12.5l6.5-.6z" fill="#D4A843" />
            </svg>
            <div>
              <p className="text-sm font-semibold text-ink-200">Knowledge Assistant</p>
              <p className="text-[10px] uppercase tracking-wider text-ink-500">local-first RAG</p>
            </div>
          </div>
          <nav className="flex-1 space-y-1 p-3">
            {NAV.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) =>
                  `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition ${
                    isActive
                      ? "bg-gold-500/10 font-medium text-gold-400"
                      : "text-ink-300 hover:bg-ink-800 hover:text-ink-200"
                  }`
                }
              >
                <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d={item.icon} />
                </svg>
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="border-t border-ink-800 p-4">
            <p className="truncate text-sm font-medium text-ink-200">{user?.display_name}</p>
            <p className="truncate text-xs text-ink-500">{user?.email}</p>
            <button
              onClick={async () => {
                await logout();
                navigate("/login");
              }}
              className="mt-3 text-xs font-medium text-ink-500 transition hover:text-gold-400"
            >
              Sign out
            </button>
          </div>
        </aside>

        {/* Main */}
        <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          {config?.demo_mode && (
            <div className="border-b border-gold-600/40 bg-gold-500/10 px-4 py-2 text-center text-xs font-medium text-gold-300">
              {config.banner}
            </div>
          )}
          <main
            className={`min-w-0 min-h-0 flex-1 ${
            isChatPage
              ? "overflow-hidden p-0"
              : "overflow-y-auto p-4 md:p-6"
            }`}
          >
            {children}
          </main>
        </div>
      </div>

      {/* Mobile nav */}
      <nav className="flex shrink-0 border-t border-ink-800 bg-ink-900 md:hidden">
        {NAV.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              `flex flex-1 flex-col items-center gap-0.5 py-2.5 text-[10px] ${isActive ? "text-gold-400" : "text-ink-500"}`
            }
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8">
              <path d={item.icon} />
            </svg>
            {item.label.split(" ")[0]}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center">
        <Spinner size="h-8 w-8" />
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  return <Shell>{children}</Shell>;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route
        path="/"
        element={
          <Protected>
            <Dashboard />
          </Protected>
        }
      />
      {[
        ["/dashboard", Dashboard],
        ["/chat", Chat],
        ["/chat/:conversationId", Chat],
        ["/documents", Documents],
        ["/history", History],
        ["/status", Status],
        ["/settings", Settings],
      ].map(([path, Page]) => (
        <Route
          key={path}
          path={path}
          element={
            <Protected>
              <Page />
            </Protected>
          }
        />
      ))}
      <Route path="*" element={<Navigate to="/dashboard" replace />} />
    </Routes>
  );
}
