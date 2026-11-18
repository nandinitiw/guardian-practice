import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import Home from "./pages/Home";
import Setup from "./pages/Setup";
import SessionPage from "./pages/Session";
import Report from "./pages/Report";
import History from "./pages/History";
import Settings from "./pages/Settings";
import Drill from "./pages/Drill";
import Behavioral from "./pages/Behavioral";

const NAV = [
  ["/", "Dashboard"], ["/setup", "Start session"], ["/drill", "Review drill"],
  ["/behavioral", "Behavioral"], ["/history", "History"], ["/settings", "Settings"],
] as const;

export default function App() {
  const loc = useLocation();
  const inSession = /^\/session\//.test(loc.pathname);
  return (
    <div className="flex h-full flex-col">
      {!inSession && (
        <header className="flex items-center gap-6 border-b border-line bg-panel px-6 py-3">
          <div className="flex items-center gap-2 font-semibold">
            <span className="inline-block h-3 w-3 rounded-full bg-accent" aria-hidden />
            Guardian Practice
          </div>
          <nav className="flex gap-1 text-sm">
            {NAV.map(([to, label]) => (
              <NavLink key={to} to={to} end={to === "/"}
                className={({ isActive }) => `rounded-md px-3 py-1.5 ${isActive ? "bg-accent text-on-accent" : "text-muted hover:text-fg"}`}>
                {label}
              </NavLink>
            ))}
          </nav>
        </header>
      )}
      <main className="min-h-0 flex-1">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/setup" element={<Setup />} />
          <Route path="/session/:id" element={<SessionPage />} />
          <Route path="/report/:id" element={<Report />} />
          <Route path="/history" element={<History />} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/drill" element={<Drill />} />
          <Route path="/behavioral" element={<Behavioral />} />
        </Routes>
      </main>
    </div>
  );
}
