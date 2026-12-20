import { useEffect, useState } from 'react';
import { api } from '../api';
import { Scale } from 'lucide-react';

export default function Policies() {
  const [policies, setPolicies] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const data = await api.getPolicies();
        setPolicies(data);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  if (loading) return <div className="page-container">Loading Policies...</div>;

  return (
    <div className="page-container max-w-4xl">
      <header className="page-header">
        <div>
          <h1 className="page-title">Active Policies</h1>
          <p className="text-secondary mt-1">Read-only view of the current recovery guardrails.</p>
        </div>
      </header>

      <div className="grid grid-cols-2 gap-6">
        
        {/* Risk & Value */}
        <div className="card">
          <h3 className="font-display text-lg mb-4 flex items-center gap-2">
            <Scale size={18} className="text-info" /> Risk & Economic Limits
          </h3>
          <div className="flex flex-col gap-4">
            <div className="bg-tertiary p-4 rounded border border-border-light">
              <div className="text-xs text-secondary uppercase font-bold mb-1">Max Fraud Probability</div>
              <div className="text-xl font-mono text-danger">{(policies?.safety?.max_fraud_probability || 0.8) * 100}%</div>
              <div className="text-xs text-muted mt-2">Any case exceeding this probability is immediately SKIPPED.</div>
            </div>
            
            <div className="bg-tertiary p-4 rounded border border-border-light">
              <div className="text-xs text-secondary uppercase font-bold mb-1">Min Recovery Amount</div>
              <div className="text-xl font-mono">₹{(policies?.economics?.min_recovery_amount_paise || 5000) / 100}</div>
              <div className="text-xs text-muted mt-2">Transactions below this threshold are not pursued to avoid customer friction.</div>
            </div>

            <div className="bg-tertiary p-4 rounded border border-border-light">
              <div className="text-xs text-secondary uppercase font-bold mb-1">High Value Threshold</div>
              <div className="text-xl font-mono text-warning">₹{(policies?.economics?.high_value_threshold_paise || 100000) / 100}</div>
              <div className="text-xs text-muted mt-2">Transactions above this value require manual approval before action.</div>
            </div>
          </div>
        </div>

        {/* Retry & Compliance */}
        <div className="card">
          <h3 className="font-display text-lg mb-4 flex items-center gap-2">
            <Scale size={18} className="text-success" /> Rules & Compliance
          </h3>
          <div className="flex flex-col gap-4">
            <div className="bg-tertiary p-4 rounded border border-border-light">
              <div className="text-xs text-secondary uppercase font-bold mb-1">Max Retries Allowed</div>
              <div className="text-xl font-mono text-primary">{policies?.safety?.max_retries_allowed || 3}</div>
              <div className="text-xs text-muted mt-2">Maximum automated actions per failed payment.</div>
            </div>

            <div className="bg-tertiary p-4 rounded border border-border-light">
              <div className="text-xs text-secondary uppercase font-bold mb-1">Quiet Hours</div>
              <div className="text-xl font-mono text-primary">
                {policies?.compliance?.quiet_hours_start || '22:00'} - {policies?.compliance?.quiet_hours_end || '08:00'}
              </div>
              <div className="text-xs text-muted mt-2">No active customer interventions (SMS/Email) during this window.</div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
