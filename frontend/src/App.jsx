import { BrowserRouter as Router, Routes, Route, NavLink, useLocation } from 'react-router-dom';
import { 
  Activity, 
  LayoutDashboard, 
  ListTodo, 
  Scale, 
  Network, 
  ScrollText,
  ShieldAlert
} from 'lucide-react';
import { useEffect, useState } from 'react';
import './App.css';
import { api } from './api';

// Pages
import Dashboard from './pages/Dashboard';
import Cases from './pages/Cases';
import CaseDetail from './pages/CaseDetail';
import NetworkHealth from './pages/NetworkHealth';
import Analytics from './pages/Analytics';
import Audit from './pages/Audit';
import Policies from './pages/Policies';

function Layout({ children }) {
  const [health, setHealth] = useState({ score: 1.0 });

  useEffect(() => {
    // Poll network health every 30s
    const fetchHealth = async () => {
      try {
        const data = await api.getNetworkHealth();
        setHealth(data);
      } catch (e) {
        console.error("Failed to fetch health");
      }
    };
    fetchHealth();
    const id = setInterval(fetchHealth, 30000);
    return () => clearInterval(id);
  }, []);

  const isDegraded = health.score < 0.9;

  return (
    <div className="layout-container">
      <aside className="sidebar">
        <div className="sidebar-header">
          <ShieldAlert size={24} className={isDegraded ? "text-warning" : "text-success"} />
          <span className="brand-title">RecoverX</span>
        </div>
        
        <nav className="nav-menu">
          <NavLink to="/" className={({isActive}) => `nav-item ${isActive ? 'active' : ''}`}>
            <LayoutDashboard size={20} />
            <span>Control Tower</span>
          </NavLink>
          <NavLink to="/cases" className={({isActive}) => `nav-item ${isActive ? 'active' : ''}`}>
            <ListTodo size={20} />
            <span>Cases</span>
          </NavLink>
          <NavLink to="/analytics" className={({isActive}) => `nav-item ${isActive ? 'active' : ''}`}>
            <Activity size={20} />
            <span>Analytics</span>
          </NavLink>
          <NavLink to="/network" className={({isActive}) => `nav-item ${isActive ? 'active' : ''}`}>
            <Network size={20} />
            <span>Network Health</span>
          </NavLink>
          <NavLink to="/audit" className={({isActive}) => `nav-item ${isActive ? 'active' : ''}`}>
            <ScrollText size={20} />
            <span>Audit</span>
          </NavLink>
          <NavLink to="/policies" className={({isActive}) => `nav-item ${isActive ? 'active' : ''}`}>
            <Scale size={20} />
            <span>Policies</span>
          </NavLink>
        </nav>
        
        <div className="system-status">
          <div className={`status-dot ${isDegraded ? 'degraded' : 'operational'}`}></div>
          <span>{isDegraded ? 'NETWORK DEGRADED' : 'SYSTEM OPERATIONAL'}</span>
        </div>
      </aside>

      <main className="main-content">
        {children}
      </main>
    </div>
  );
}

function App() {
  return (
    <Router>
      <Layout>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/cases" element={<Cases />} />
          <Route path="/cases/:caseId" element={<CaseDetail />} />
          <Route path="/analytics" element={<Analytics />} />
          <Route path="/network" element={<NetworkHealth />} />
          <Route path="/audit" element={<Audit />} />
          <Route path="/policies" element={<Policies />} />
        </Routes>
      </Layout>
    </Router>
  );
}

export default App;
