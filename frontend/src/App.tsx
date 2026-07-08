import { Routes, Route, Link } from "react-router-dom";
import Dashboard from "./pages/Dashboard";
import AssetDetail from "./pages/AssetDetail";
import Settings from "./pages/Settings";
import Performance from "./pages/Performance";
import SystemStatusPanel from "./components/SystemStatusPanel";
import { OkxHistoryTable } from "./components/OkxHistoryTable";

export default function App() {
  return (
    <div style={{ padding: 10 }}>
      <div style={{
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
        marginBottom: 20,
        borderBottom: '1px solid #ddd',
        paddingBottom: '10px'
      }}>
        <nav>
          <Link to="/" style={{ marginRight: '15px', fontWeight: 'bold', textDecoration: 'none', color: '#2c3e50' }}>Dashboard</Link>
          <Link to="/performance" style={{ marginRight: '15px', fontWeight: 'bold', textDecoration: 'none', color: '#2c3e50' }}>Performance</Link>
          <Link to="/settings" style={{ marginRight: '15px', fontWeight: 'bold', textDecoration: 'none', color: '#2c3e50' }}>Configuración</Link>
          <Link to="/okx-history" style={{ marginRight: '15px', fontWeight: 'bold', textDecoration: 'none', color: '#8e44ad' }}>Historial OKX</Link>
          <a href="http://localhost:8501" target="_blank" rel="noopener noreferrer" style={{ fontWeight: 'bold', textDecoration: 'none', color: '#e74c3c' }}>Alpha Signals 🚀</a>
        </nav>

        <SystemStatusPanel compact={true} />
      </div>

      <Routes>
        <Route path="/" element={<Dashboard />} />
        <Route path="/asset/:symbol" element={<AssetDetail />} />
        <Route path="/performance" element={<Performance />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="/okx-history" element={<OkxHistoryTable />} />
      </Routes>
    </div>
  );
}
