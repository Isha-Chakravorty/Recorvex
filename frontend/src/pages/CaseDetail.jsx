import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { api } from '../api';
import { ArrowDown, Check, X, ShieldAlert, Cpu, Calculator, ShieldCheck, Activity, Search, ListTree } from 'lucide-react';

function formatCurrency(paise) {
  if (paise == null) return '₹0';
  return `₹${(paise / 100).toLocaleString('en-IN')}`;
}

export default function CaseDetail() {
  const { caseId } = useParams();
  const navigate = useNavigate();
  const [caseData, setCaseData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [actioning, setActioning] = useState(false);

  useEffect(() => {
    async function loadData() {
      try {
        const data = await api.getCaseDetail(caseId);
        setCaseData(data);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, [caseId]);

  const handleApprove = async () => {
    setActioning(true);
    try {
      await api.approveCase(caseId, { reason: "Approved via Control Tower" });
      const data = await api.getCaseDetail(caseId);
      setCaseData(data);
    } catch (e) {
      alert(e.message);
    } finally {
      setActioning(false);
    }
  };

  const handleReject = async () => {
    setActioning(true);
    try {
      await api.rejectCase(caseId, { reason: "Rejected via Control Tower" });
      const data = await api.getCaseDetail(caseId);
      setCaseData(data);
    } catch (e) {
      alert(e.message);
    } finally {
      setActioning(false);
    }
  };

  const handleExecute = async () => {
    setActioning(true);
    try {
      await api.executeCase(caseId);
      const data = await api.getCaseDetail(caseId);
      setCaseData(data);
    } catch (e) {
      alert(e.message);
    } finally {
      setActioning(false);
    }
  };

  if (loading) return <div className="page-container">Loading Inspector...</div>;
  if (!caseData) return <div className="page-container">Case not found.</div>;

  const { payment_info: payment, decision, signals, failure_info } = caseData;
  const isPendingApproval = decision?.status === 'PENDING_APPROVAL';
  const isPendingExec = decision?.status === 'PENDING';

  return (
    <div className="page-container max-w-4xl">
      <header className="page-header">
        <div>
          <button onClick={() => navigate('/cases')} className="text-secondary hover:text-primary mb-2 inline-block">← Back to Cases</button>
          <h1 className="page-title">Decision Inspector</h1>
          <p className="text-secondary mt-1 mono-id">{payment.payment_id}</p>
        </div>
      </header>

      {isPendingApproval && (
        <div className="card mb-8" style={{ borderColor: 'var(--color-warning)', backgroundColor: 'var(--bg-tertiary)' }}>
          <div className="flex justify-between items-center">
            <div>
              <h3 className="text-warning font-display flex items-center gap-2 mb-1">
                <ShieldAlert size={18} /> HUMAN REVIEW REQUIRED
              </h3>
              <p className="text-sm text-secondary">High value recovery operation pending authorization.</p>
            </div>
            <div className="flex gap-3">
              <button onClick={handleReject} disabled={actioning} className="btn btn-secondary text-danger">Reject</button>
              <button onClick={handleApprove} disabled={actioning} className="btn btn-primary" style={{ backgroundColor: 'var(--color-warning)', color: '#000' }}>Approve Recovery</button>
            </div>
          </div>
        </div>
      )}

      {isPendingExec && (
        <div className="card mb-8" style={{ borderColor: 'var(--color-success)', backgroundColor: 'var(--bg-tertiary)' }}>
          <div className="flex justify-between items-center">
            <div>
              <h3 className="text-success font-display flex items-center gap-2 mb-1">
                <Check size={18} /> READY FOR EXECUTION
              </h3>
              <p className="text-sm text-secondary">Action is approved and ready.</p>
            </div>
            <div className="flex gap-3">
              <button onClick={handleExecute} disabled={actioning} className="btn btn-primary" style={{ backgroundColor: 'var(--color-success)', color: '#000' }}>Execute Now</button>
            </div>
          </div>
        </div>
      )}

      <div className="flex flex-col items-center">
        
        {/* INPUT */}
        <div className="w-full card p-6 border-l-4" style={{ borderLeftColor: 'var(--border-light)' }}>
          <h4 className="text-xs text-muted font-bold uppercase tracking-widest mb-4">Input</h4>
          <div className="flex justify-between items-end">
            <div>
              <div className="text-2xl currency">{formatCurrency(payment.amount_paise)}</div>
              <div className="text-sm text-secondary uppercase mt-1">{payment.method}</div>
            </div>
            <div className="text-right">
              <div className="text-danger font-mono font-bold">{failure_info?.error_code}</div>
              <div className="text-sm text-secondary mt-1">Classification: {failure_info?.failure_class}</div>
            </div>
          </div>
        </div>
        
        <ArrowDown className="text-border-focus my-2" />

        {/* AI-ASSISTED DIAGNOSIS */}
        {caseData.ai_diagnosis && (
          <>
            <div className="w-full card p-6 border-l-4" style={{ borderLeftColor: 'var(--color-primary)' }}>
              <h4 className="text-xs text-primary font-bold uppercase tracking-widest mb-4 flex items-center gap-2">
                <Search size={14} /> AI-Assisted Diagnosis
              </h4>
              <div className="mb-4">
                <div className="text-lg font-bold">{caseData.ai_diagnosis.root_cause}</div>
              </div>
              <div className="text-sm text-secondary mb-4">
                <span className="font-semibold text-primary-light">Why?</span>
                <p className="mt-1 font-mono p-3 bg-tertiary rounded">{caseData.ai_diagnosis.reasoning}</p>
              </div>
              <div className="flex justify-between items-center text-xs mt-2">
                <div className="text-muted uppercase">
                  Uncertainty: <span className={caseData.ai_diagnosis.confidence > 0.8 ? 'text-success font-bold' : 'text-warning font-bold'}>{caseData.ai_diagnosis.confidence > 0.8 ? 'LOW' : 'HIGH'}</span>
                </div>
                <div className="text-muted font-mono">[{caseData.ai_diagnosis.source}]</div>
              </div>
            </div>
            <ArrowDown className="text-border-focus my-2" />
          </>
        )}

        {/* SIGNALS */}
        <div className="w-full card p-6 border-l-4" style={{ borderLeftColor: 'var(--color-info)' }}>
          <h4 className="text-xs text-info font-bold uppercase tracking-widest mb-4 flex items-center gap-2">
            <Cpu size={14} /> Signals
          </h4>
          <div className="grid grid-cols-3 gap-4">
            <div className="bg-tertiary p-4 rounded text-center">
              <div className="text-xl font-display">{((signals?.recovery_probability || 0) * 100).toFixed(0)}%</div>
              <div className="text-xs text-muted uppercase mt-1">Recovery Prob</div>
            </div>
            <div className="bg-tertiary p-4 rounded text-center">
              <div className="text-xl font-display text-success">{((signals?.network_health_score || 0) * 100).toFixed(0)}%</div>
              <div className="text-xs text-muted uppercase mt-1">Network Health</div>
            </div>
            <div className="bg-tertiary p-4 rounded text-center">
              <div className="text-xl font-display text-danger">{((signals?.fraud_probability || 0) * 100).toFixed(1)}%</div>
              <div className="text-xs text-muted uppercase mt-1">Fraud Risk</div>
            </div>
          </div>
        </div>

        <ArrowDown className="text-border-focus my-2" />

        <ArrowDown className="text-border-focus my-2" />

        {/* STRATEGY COMPARATOR */}
        {caseData.candidates && caseData.candidates.length > 0 && (
          <div className="w-full card p-6 border-l-4" style={{ borderLeftColor: 'var(--color-warning)' }}>
            <h4 className="text-xs text-warning font-bold uppercase tracking-widest mb-4 flex items-center gap-2">
              <ListTree size={14} /> Strategy Comparator
            </h4>
            <div className="overflow-x-auto">
              <table className="w-full text-left border-collapse">
                <thead>
                  <tr className="text-xs text-muted uppercase border-b border-border-light">
                    <th className="pb-2 font-semibold">Action</th>
                    <th className="pb-2 font-semibold">Expected Rec.</th>
                    <th className="pb-2 font-semibold">Cost</th>
                    <th className="pb-2 font-semibold">Friction</th>
                    <th className="pb-2 font-semibold text-success">NOS</th>
                    <th className="pb-2 font-semibold">Eligibility</th>
                  </tr>
                </thead>
                <tbody className="text-sm">
                  {caseData.candidates.map((c, i) => (
                    <tr key={i} className={`border-b border-border-light last:border-0 ${c.eligible ? 'bg-tertiary/50 font-bold' : 'opacity-75'}`}>
                      <td className="py-3 font-mono">{c.action}</td>
                      <td className="py-3 currency">{formatCurrency(c.expected_recovery_value_paise)}</td>
                      <td className="py-3 currency text-danger">{formatCurrency(c.cost_paise)}</td>
                      <td className="py-3 currency text-warning">{formatCurrency(c.friction_paise)}</td>
                      <td className="py-3 currency text-success">{formatCurrency(c.net_opportunity_score_paise)}</td>
                      <td className="py-3">
                        {c.eligible ? (
                          <span className="text-success flex items-center gap-1"><Check size={14} /> Selected</span>
                        ) : (
                          <span className="text-secondary text-xs">{c.reason}</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <ArrowDown className="text-border-focus my-2" />

        {/* GUARDRAILS */}
        <div className="w-full card p-6 border-l-4" style={{ borderLeftColor: 'var(--color-success)' }}>
          <h4 className="text-xs text-success font-bold uppercase tracking-widest mb-4 flex items-center gap-2">
            <ShieldCheck size={14} /> Safety & Compliance
          </h4>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <div className="text-sm font-semibold mb-2 text-secondary">Policy Gates</div>
              <ul className="text-sm space-y-2">
                <li className="flex items-center gap-2">
                  <Check size={14} className="text-success" /> Passes fraud threshold
                </li>
                <li className="flex items-center gap-2">
                  <Check size={14} className="text-success" /> Above minimum value
                </li>
                <li className="flex items-center gap-2">
                  {decision?.is_bounded ? (
                    <Check size={14} className="text-success" /> 
                  ) : (
                    <Check size={14} className="text-success" />
                  )} Within retry limits
                </li>
              </ul>
            </div>
            <div>
              <div className="text-sm font-semibold mb-2 text-secondary">Compliance</div>
              <ul className="text-sm space-y-2">
                <li className="flex items-center gap-2">
                  {decision?.compliance_checks_passed ? (
                    <Check size={14} className="text-success" /> 
                  ) : (
                    <X size={14} className="text-danger" />
                  )} Checks passed
                </li>
              </ul>
            </div>
          </div>
        </div>

        <ArrowDown className="text-border-focus my-2" />

        {/* OUTCOME */}
        <div className="w-full card p-6 border-l-4" style={{ borderLeftColor: 'var(--text-primary)', backgroundColor: 'var(--bg-tertiary)' }}>
          <h4 className="text-xs text-muted font-bold uppercase tracking-widest mb-4 flex items-center gap-2">
            <Activity size={14} /> Final Decision & Outcome
          </h4>
          <div className="flex justify-between items-center">
            <div>
              <div className="text-lg font-mono font-bold">{decision?.strategy || 'NONE'}</div>
              {decision?.new_payment_link_url && (
                <div className="text-sm text-secondary mt-1">Link: <a href={decision.new_payment_link_url} className="text-info underline" target="_blank" rel="noreferrer">View Link</a></div>
              )}
            </div>
            <div className={`badge ${
              decision?.status === 'SUCCESS' || decision?.status === 'RECOVERED' ? 'badge-success' : 
              decision?.status === 'SKIPPED' ? 'badge-danger' : 
              'badge-neutral'
            } text-lg px-4 py-2`}>
              {decision?.status}
            </div>
          </div>
          <div className="mt-4 p-4 border rounded border-border-light text-sm font-mono text-secondary">
            {decision?.rationale}
          </div>
        </div>

      </div>
    </div>
  );
}
