import React, { useRef } from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, Route, Routes, useLocation } from "react-router-dom";
import "./styles.css";
import Dashboard from "./pages/Dashboard";
import Incidents from "./pages/Incidents";
import NewIncident from "./pages/NewIncident";
import IncidentPage from "./pages/IncidentPage";
import MemoryExplorer from "./pages/MemoryExplorer";
import Insights from "./pages/Insights";
import Settings from "./pages/Settings";
import { Background, Navbar, Page, SurfaceCtx, useSpotlight } from "./shell";

function App() {
  const surfaceRef = useRef<HTMLDivElement | null>(null);
  const isHome = useLocation().pathname === "/";
  useSpotlight();
  return (
    <SurfaceCtx.Provider value={surfaceRef}>
      <Background isHome={isHome} surfaceRef={surfaceRef} />
      <a href="#main" className="skip-link">Skip to main content</a>
      <Navbar />
      <main id="main" tabIndex={-1} className="page-wrap">
        <Page>
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/incidents" element={<Incidents />} />
            <Route path="/new" element={<NewIncident />} />
            <Route path="/incidents/:id" element={<IncidentPage />} />
            <Route path="/memory" element={<MemoryExplorer />} />
            <Route path="/insights" element={<Insights />} />
            <Route path="/settings" element={<Settings />} />
            <Route path="*" element={<div className="empty">Page not found.</div>} />
          </Routes>
        </Page>
      </main>
    </SurfaceCtx.Provider>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><BrowserRouter><App /></BrowserRouter></React.StrictMode>,
);
