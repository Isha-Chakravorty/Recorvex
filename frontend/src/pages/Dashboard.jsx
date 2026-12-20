import { useEffect, useState } from 'react';
import { ShieldCheck, CircleAlert, Activity, AlertOctagon } from 'lucide-react';
import { api } from '../api';
import { Link } from 'react-router-dom';

function formatCurrency(paise) {
  if (paise == null) return '₹0';
  const rupees = paise / 100;
  if (rupees >= 100000) return `₹${(rupees / 100000).toFixed(2)}L`;
  if (rupees >= 1000) return `₹${(rupees / 1000).toFixed(1)}K`;
  return `₹${rupees.toLocaleString('en-IN')}`;
}

export default function Dashboard() {
  const [kpi, setKpi] = useState(null);
  const [funnel, setFunnel] = useState(null);
  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const [kpiData, funnelData, casesData] = await Promise.all([
          api.getKpi(),
          api.getFunnel(),
          api.getCases(10)
        ]);
        setKpi(kpiData);
        setFunnel(funnelData);
        setCases(casesData || []);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  if (loading) return <div className="page-container"><p>Loading Control Tower...</p></div>;

  const pendingApprovals = cases.filter(c => c.status === 'PENDING_APPROVAL');

  const funnelStages = {
    failed: funnel?.stages?.find(s => s.stage_id === 'failed_events')?.count || 0,
    review: funnel?.drop_offs?.pending_approval || 0,
    pending: funnel?.stages?.find(s => s.stage_id === 'attempted_interventions')?.count || 0,
    success: funnel?.stages?.find(s => s.stage_id === 'settled_recoveries')?.count || 0,
  };

  return (
    <div className="page-container">
      <header className="page-header">
        <div>
          <h1 className="page-title">Control Tower</h1>
          <p className="text-secondary mt-1">Live Revenue Recovery Operations</p>
        </div>
      </header>

      {/* Hero Metrics */}
      <section className="grid grid-cols-3 gap-6 mb-8">
        <div className="card flex-col gap-2">
          <span className="text-muted text-sm font-semibold uppercase tracking-wider">Revenue at Risk</span>
          <span className="currency text-3xl">{formatCurrency(kpi?.revenue_at_risk_paise)}</span>
        </div>
        <div className="card flex-col gap-2">
          <span className="text-muted text-sm font-semibold uppercase tracking-wider">Net Value Protected</span>
          <span className="currency text-3xl text-success">{formatCurrency(kpi?.net_value_protected_paise)}</span>
        </div>
        <div className="card flex-col gap-2">
          <span className="text-muted text-sm font-semibold uppercase tracking-wider">Recovery Rate</span>
          <span className="currency text-3xl">
            {kpi?.recovery_rate ? (kpi.recovery_rate).toFixed(1) : '0.0'}%
          </span>
        </div>
      </section>

      {/* Main Grid */}
      <div className="grid grid-cols-3 gap-8">
        
        {/* Left Col: Pipeline & Activity */}
        <div className="col-span-2 flex flex-col gap-8">
          
          <div className="card">
            <h2 className="font-display text-lg mb-4 flex items-center gap-2">
              <Activity size={18}/> Recovery Pipeline
            </h2>
            <div className="flex justify-between items-center bg-tertiary p-6 rounded-md">
              <div className="text-center">
                <div className="text-2xl font-display">{funnelStages.failed}</div>
                <div className="text-xs text-muted mt-1 uppercase">Failed</div>
              </div>
              <div className="text-secondary">→</div>
              <div className="text-center">
                <div className="text-2xl font-display">{funnelStages.review}</div>
                <div className="text-xs text-muted mt-1 uppercase">Review</div>
              </div>
              <div className="text-secondary">→</div>
              <div className="text-center">
                <div className="text-2xl font-display text-warning">{funnelStages.pending}</div>
                <div className="text-xs text-muted mt-1 uppercase">Attempted</div>
              </div>
              <div className="text-secondary">→</div>
              <div className="text-center">
                <div className="text-2xl font-display text-success">{funnelStages.success}</div>
                <div className="text-xs text-muted mt-1 uppercase">Recovered</div>
              </div>
            </div>
          </div>

          <div>
            <h2 className="font-display text-lg mb-4 flex items-center justify-between">
              Recent Operations
              <Link to="/cases" className="text-info text-sm font-sans hover:underline">View All →</Link>
            </h2>
            <div className="data-table-container">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Payment ID</th>
                    <th>Reason</th>
                    <th className="text-right">Amount</th>
                    <th>Action</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {cases.slice(0, 5).map(c => (
                    <tr key={c.case_id}>
                      <td className="mono-id">{c.payment_id}</td>
                      <td>{c.failure_class}</td>
                      <td className="text-right currency">₹{c.amount_paise / 100}</td>
                      <td>{c.recommended_action || 'NONE'}</td>
                      <td>
                        <span className={`badge ${
                          c.status === 'SUCCESS' || c.status === 'RECOVERED' ? 'badge-success' : 
                          c.status === 'PENDING_APPROVAL' ? 'badge-warning' : 
                          'badge-neutral'
                        }`}>
                          {c.status || 'UNKNOWN'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {cases.length === 0 && (
                <div className="p-8 text-center text-secondary">
                  No recent operations.
                </div>
              )}
            </div>
          </div>

        </div>

        {/* Right Col: Attention Required */}
        <div className="col-span-1">
          <div className="card" style={{ borderColor: 'var(--color-warning)' }}>
            <h2 className="font-display text-lg mb-4 text-warning flex items-center gap-2">
              <CircleAlert size={18}/> Attention Required
            </h2>
            
            <div className="flex flex-col gap-3">
              {pendingApprovals.length === 0 ? (
                <div className="text-secondary text-sm flex items-center gap-2">
                  <ShieldCheck size={16} className="text-success" />
                  All operations automated. No manual review required.
                </div>
              ) : (
                pendingApprovals.map(c => (
                  <div key={c.case_id} className="p-4 border border-border-light rounded bg-tertiary">
                    <div className="flex justify-between items-start mb-2">
                      <div className="mono-id text-xs">{c.payment_id}</div>
                      <div className="badge badge-warning">High Value</div>
                    </div>
                    <div className="text-lg currency mb-3">₹{c.amount_paise / 100}</div>
                    <Link to={`/cases/${c.case_id}`} className="btn btn-secondary w-full text-sm">
                      Review Case
                    </Link>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

      </div>
    </div>
  );
}
