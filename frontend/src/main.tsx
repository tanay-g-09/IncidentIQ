import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter, NavLink, Route, Routes } from "react-router-dom";
import "./styles.css";
import Dashboard from "./pages/Dashboard";
import Incidents from "./pages/Incidents";
import NewIncident from "./pages/NewIncident";
import IncidentPage from "./pages/IncidentPage";
import MemoryExplorer from "./pages/MemoryExplorer";
import Insights from "./pages/Insights";
import Settings from "./pages/Settings";

function App() {
  const link = ({ isActive }: { isActive: boolean }) => (isActive ? "active" : "");
  return (
    <div className="shell">
      <nav className="side" aria-label="Main">
        <div className="brand">IncidentIQ<small>Evidence-led investigation</small></div>
        <NavLink to="/" end className={link}>Dashboard</NavLink>
        <NavLink to="/incidents" className={link}>Incidents</NavLink>
        <NavLink to="/new" className={link}>New incident</NavLink>
        <NavLink to="/memory" className={link}>Memory explorer</NavLink>
        <NavLink to="/insights" className={link}>Patterns &amp; analytics</NavLink>
        <NavLink to="/settings" className={link}>Settings</NavLink>
      </nav>
      <main>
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
      </main>
    </div>
  );
}

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode><BrowserRouter><App /></BrowserRouter></React.StrictMode>,
);
