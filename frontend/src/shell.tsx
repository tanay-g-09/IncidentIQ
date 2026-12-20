import { createContext, useContext, useEffect, useRef, useState, type MutableRefObject, type ReactNode } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import LaserFlow from "./LaserFlow";
import "./LaserFlow.css";

/** Home registers the element the beam should land on. Other routes leave it null (beam falls to the viewport bottom). */
export const SurfaceCtx = createContext<MutableRefObject<HTMLDivElement | null>>({ current: null });
export const useSurface = () => useContext(SurfaceCtx);

function useNarrow() {
  const [narrow, setNarrow] = useState(() => window.innerWidth < 760);
  useEffect(() => {
    const on = () => setNarrow(window.innerWidth < 760);
    window.addEventListener("resize", on);
    return () => window.removeEventListener("resize", on);
  }, []);
  return narrow;
}

/**
 * One persistent WebGL layer for the whole app (no re-mount between pages = smooth route changes).
 * Home: full effect, interactive, lands on the hero panel. Other pages: dimmed, frozen frame, beam pushed to the
 * right edge so tables and forms stay readable and the GPU is idle.
 */
export function Background({ isHome, surfaceRef }: { isHome: boolean; surfaceRef: MutableRefObject<HTMLDivElement | null> }) {
  const narrow = useNarrow();
  return (
    <div className={`bg-layer${isHome ? "" : " dim"}`} aria-hidden="true">
      <LaserFlow
        surfaceRef={isHome ? surfaceRef : undefined}
        beamPosition={isHome ? (narrow ? 0.95 : 0.6) : 0.94}
        surfaceLevel={1}
        color="#3847ff"
        intensity={isHome ? 1.8 : 1}
        flare={1.5}
        spread={1.5}
        spill={1}
        fog={isHome ? 0.2 : 0.08}
        dust={isHome ? 1.6 : 0.5}
        mouseInteraction={isHome}
        paused={!isHome}
        revealImage={undefined}
        dpr={isHome ? (narrow ? 1 : 1.25) : 1}
      />
    </div>
  );
}

type Health = { memory: string; llm: string; api: string };

function useHealth() {
  const [h, setH] = useState<Health | null>(null);
  useEffect(() => {
    let alive = true;
    const poll = () => fetch("/health").then((r) => r.json()).then((d) => alive && setH(d)).catch(() => alive && setH({ api: "down", memory: "unknown", llm: "unknown" }));
    poll();
    const t = setInterval(poll, 30000);
    return () => { alive = false; clearInterval(t); };
  }, []);
  return h;
}

export function Navbar() {
  const [open, setOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);
  const loc = useLocation();
  const h = useHealth();
  useEffect(() => setOpen(false), [loc.pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") { setOpen(false); document.getElementById("menu-toggle")?.focus(); } };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [open]);
  useEffect(() => {
    const on = () => setScrolled(window.scrollY > 8);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  const mem = h?.memory === "up" ? "ok" : h?.memory === "disabled" ? "warn" : h ? "bad" : "";
  const llm = h?.llm === "configured" ? "ok" : h ? "warn" : "";
  return (
    <header className={`topbar${scrolled ? " scrolled" : ""}`}>
      <div className="topbar-in">
        <Link to="/" className="brand"><span className="brand-mark" />IncidentIQ</Link>
        <nav id="main-nav" className={`nav-links${open ? " open" : ""}`} aria-label="Main">
          <NavLink to="/" end>Home</NavLink>
          <NavLink to="/incidents">Incidents</NavLink>
          <NavLink to="/memory">Memory</NavLink>
          <NavLink to="/insights">Insights</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <div className="pills">
          <Link to="/settings" className="pill" aria-label={`Memory service: ${h?.memory ?? "checking"}`} title={`Hindsight memory: ${h?.memory ?? "checking…"}`}><span className={`dot ${mem}`} aria-hidden="true" />Memory</Link>
          <Link to="/settings" className="pill" aria-label={`AI provider: ${h?.llm ?? "checking"}`} title={`LLM provider: ${h?.llm ?? "checking…"}`}><span className={`dot ${llm}`} aria-hidden="true" />AI</Link>
        </div>
        <Link to="/new" className="nav-cta">New incident</Link>
        <button id="menu-toggle" className="burger" aria-label={open ? "Close menu" : "Open menu"} aria-controls="main-nav" aria-expanded={open} onClick={() => setOpen(!open)}><span aria-hidden="true">{open ? "✕" : "☰"}</span></button>
      </div>
    </header>
  );
}

/** Re-keyed per route: children fade/rise in with a short stagger (CSS only). */
export function Page({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const shown = useRef(pathname);  // compare paths (not a "first run" flag) so React StrictMode's double effect can't steal focus on load
  useEffect(() => {
    if (shown.current === pathname) return;
    shown.current = pathname;
    window.scrollTo({ top: 0, behavior: "instant" as ScrollBehavior });
    // Move keyboard/screen-reader focus to the new page without a visible ring (skip-link and tab order restart here).
    document.getElementById("main")?.focus({ preventScroll: true });
  }, [pathname]);
  return <div className="page" key={pathname}>{children}</div>;
}

/** Cursor-follow spotlight on every .card (sets --mx/--my; pure CSS does the rest). */
export function useSpotlight() {
  useEffect(() => {
    let frame = 0;
    const on = (e: PointerEvent) => {
      const card = (e.target as HTMLElement | null)?.closest?.(".card") as HTMLElement | null;
      if (!card) return;
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const r = card.getBoundingClientRect();
        card.style.setProperty("--mx", `${e.clientX - r.left}px`);
        card.style.setProperty("--my", `${e.clientY - r.top}px`);
      });
    };
    document.addEventListener("pointermove", on, { passive: true });
    return () => document.removeEventListener("pointermove", on);
  }, []);
}
