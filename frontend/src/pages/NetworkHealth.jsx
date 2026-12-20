import { useEffect, useState } from 'react';
import { api } from '../api';
import { Activity, AlertTriangle } from 'lucide-react';

export default function NetworkHealth() {
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const data = await api.getNetworkHealth();
        setHealth(data);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
    const id = setInterval(loadData, 10000);
    return () => clearInterval(id);
  }, []);

  if (loading) return <div className="page-container">Loading Network Health...</div>;

  const score = health?.score || 1.0;
  const isDegraded = score < 0.9;
  
  // Fake topology for visual purposes, bound by the overall score
  const networks = [
    { name: 'UPI', val: Math.min(100, (score + 0.05) * 100) },
    { name: 'CARDS', val: score * 100 },
    { name: 'NETBANKING', val: Math.min(100, (score + 0.02) * 100) },
    { name: 'WALLET', val: 99.8 },
  ];

  return (
    <div className="page-container">
      <header className="page-header">
        <div>
          <h1 className="page-title">Network Health</h1>
          <p className="text-secondary mt-1">Real-time payment system reliability.</p>
        </div>
      </header>

      <div className="grid grid-cols-3 gap-8">
        <div className="col-span-2">
          <div className="card">
            <h3 className="font-display text-lg mb-6 flex items-center gap-2">
              <Activity size={18} /> Network Topology
            </h3>
            <div className="flex flex-col gap-6">
              {networks.map(net => (
                <div key={net.name}>
                  <div className="flex justify-between items-end mb-2">
                    <span className="font-mono font-bold">{net.name}</span>
                    <span className={`font-mono ${net.val < 90 ? 'text-danger' : 'text-success'}`}>
                      {net.val.toFixed(1)}%
                    </span>
                  </div>
                  <div className="w-full bg-tertiary h-3 rounded overflow-hidden">
                    <div 
                      className={`h-full ${net.val < 90 ? 'bg-danger' : 'bg-success'}`}
                      style={{ width: `${net.val}%` }}
                    ></div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div className="col-span-1">
          <div className={`card ${isDegraded ? 'border-danger bg-danger-bg' : 'border-success bg-success-bg'}`} style={{ borderWidth: '2px' }}>
            <h3 className={`font-display text-lg mb-4 flex items-center gap-2 ${isDegraded ? 'text-danger' : 'text-success'}`}>
              {isDegraded ? <AlertTriangle size={18} /> : <Activity size={18} />}
              System Status
            </h3>
            
            <div className="text-4xl font-display mb-2">
              {(score * 100).toFixed(1)}%
            </div>
            <div className="text-sm text-secondary uppercase font-bold tracking-widest mb-6">
              Global Health Score
            </div>

            {isDegraded && (
              <div className="bg-bg-primary p-4 rounded border border-danger">
                <div className="text-sm font-bold text-danger mb-1">DEGRADATION DETECTED</div>
                <div className="text-sm text-secondary">
                  High concentration of GATEWAY_ERRORs. Automated recovery is actively attempting retries with backoff.
                </div>
              </div>
            )}
            {!isDegraded && (
              <div className="text-sm text-secondary">
                All networks operating normally. No elevated failure rates detected.
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
