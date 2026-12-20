import { useEffect, useState } from 'react';
import { api } from '../api';

function formatCurrency(paise) {
  if (paise == null) return '₹0';
  return `₹${(paise / 100).toLocaleString('en-IN')}`;
}

export default function Analytics() {
  const [kpi, setKpi] = useState(null);
  const [funnel, setFunnel] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const [kpiData, funnelData] = await Promise.all([
          api.getKpi(),
          api.getFunnel()
        ]);
        setKpi(kpiData);
        setFunnel(funnelData);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  if (loading) return <div className="page-container">Loading Analytics...</div>;

  const funnelStages = {
    FAILED: funnel?.stages?.find(s => s.stage_id === 'failed_events')?.count || 0,
    REVIEW: funnel?.drop_offs?.pending_approval || 0,
    ATTEMPTED: funnel?.stages?.find(s => s.stage_id === 'attempted_interventions')?.count || 0,
    RECOVERED: funnel?.stages?.find(s => s.stage_id === 'settled_recoveries')?.count || 0,
  };
  
  const totalCases = funnelStages.FAILED || 1; // avoid /0

  return (
    <div className="page-container">
      <header className="page-header">
        <div>
          <h1 className="page-title">Analytics</h1>
          <p className="text-secondary mt-1">Recovery performance and automation metrics.</p>
        </div>
      </header>

      <section className="grid grid-cols-2 gap-6 mb-8">
        <div className="card">
          <h3 className="font-display text-lg mb-6">Revenue Impact</h3>
          <div className="flex flex-col gap-4">
            <div className="flex justify-between items-center border-b border-border-light pb-2">
              <span className="text-secondary">Revenue at Risk</span>
              <span className="currency font-bold">{formatCurrency(kpi?.revenue_at_risk_paise)}</span>
            </div>
            <div className="flex justify-between items-center border-b border-border-light pb-2">
              <span className="text-secondary">Recovered Revenue</span>
              <span className="currency font-bold text-success">{formatCurrency(kpi?.revenue_recovered_paise)}</span>
            </div>
            <div className="flex justify-between items-center pt-2">
              <span className="text-secondary font-bold">Net Value Protected</span>
              <span className="currency font-bold text-success text-xl">{formatCurrency(kpi?.net_value_protected_paise)}</span>
            </div>
          </div>
        </div>

        <div className="card">
          <h3 className="font-display text-lg mb-6">Recovery Performance</h3>
          <div className="flex flex-col gap-6">
            <div>
              <div className="flex justify-between text-sm mb-1">
                <span className="text-secondary">Overall Recovery Rate</span>
                <span className="font-mono">{kpi?.recovery_rate?.toFixed(1) || '0.0'}%</span>
              </div>
              <div className="w-full bg-tertiary h-2 rounded overflow-hidden">
                <div 
                  className="bg-success h-full" 
                  style={{ width: `${kpi?.recovery_rate || 0}%` }}
                ></div>
              </div>
            </div>
            
            <div className="grid grid-cols-2 gap-4 mt-2">
              <div className="bg-tertiary p-4 rounded text-center">
                <div className="text-2xl font-display">{funnelStages.RECOVERED}</div>
                <div className="text-xs text-muted uppercase mt-1">Successful</div>
              </div>
              <div className="bg-tertiary p-4 rounded text-center">
                <div className="text-2xl font-display text-danger">{funnelStages.FAILED - funnelStages.RECOVERED}</div>
                <div className="text-xs text-muted uppercase mt-1">Failed to Recover</div>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="card">
        <h3 className="font-display text-lg mb-6">Automation Breakdown</h3>
        <div className="flex gap-4 items-end h-48 pt-4">
          {Object.entries(funnelStages).map(([status, count]) => {
            const percentage = (count / totalCases) * 100;
            const colorClass = 
              status === 'RECOVERED' ? 'bg-success' : 
              status === 'FAILED' ? 'bg-danger' : 
              status === 'REVIEW' ? 'bg-warning' : 
              'bg-info';

            return (
              <div key={status} className="flex flex-col items-center flex-1 gap-2 group">
                <div className="text-sm font-mono opacity-0 group-hover:opacity-100 transition-opacity">{count}</div>
                <div className={`w-full ${colorClass} rounded-t transition-all`} style={{ height: `${Math.max(percentage, 2)}%` }}></div>
                <div className="text-xs text-secondary uppercase font-semibold rotate-45 origin-left mt-2">{status.replace('_', ' ')}</div>
              </div>
            )
          })}
        </div>
      </section>
    </div>
  );
}
