import { useEffect, useState } from 'react';
import { api } from '../api';
import { Link } from 'react-router-dom';
import { Filter, Search } from 'lucide-react';

export default function Cases() {
  const [cases, setCases] = useState([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState('ALL');

  useEffect(() => {
    async function fetchCases() {
      try {
        const data = await api.getCases(100);
        setCases(data || []);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    fetchCases();
  }, []);

  const filteredCases = cases.filter(c => {
    if (filter === 'ALL') return true;
    if (filter === 'APPROVAL') return c.status === 'PENDING_APPROVAL';
    if (filter === 'BLOCKED') return c.status === 'SKIPPED' || c.status === 'REJECTED';
    return true;
  });

  return (
    <div className="page-container">
      <header className="page-header">
        <div>
          <h1 className="page-title">Cases Workspace</h1>
          <p className="text-secondary mt-1">Manage failed payments and recovery operations.</p>
        </div>
      </header>

      <div className="card mb-6 flex justify-between items-center" style={{ padding: '1rem 1.5rem' }}>
        <div className="flex items-center gap-4">
          <div className="relative">
            <Search size={16} className="absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
            <input 
              type="text" 
              placeholder="Search payment ID..." 
              className="pl-9 pr-4 py-2 bg-tertiary border border-border-light rounded-md text-sm text-primary w-64"
              style={{ outline: 'none' }}
            />
          </div>
          <div className="flex items-center gap-2 border-l border-border-light pl-4">
            <Filter size={16} className="text-muted" />
            <select 
              className="bg-transparent text-sm text-primary border-none outline-none cursor-pointer"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option value="ALL">All Cases</option>
              <option value="APPROVAL">Requires Approval</option>
              <option value="BLOCKED">Blocked / Skipped</option>
            </select>
          </div>
        </div>
        <div className="text-sm text-secondary">
          Showing {filteredCases.length} records
        </div>
      </div>

      <div className="data-table-container">
        {loading ? (
          <div className="p-8 text-center text-secondary">Loading cases...</div>
        ) : (
          <table className="data-table">
            <thead>
              <tr>
                <th>Payment ID</th>
                <th>Failure Class</th>
                <th className="text-right">Amount</th>
                <th>Risk Prob</th>
                <th>Action</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filteredCases.map(c => {
                const fraudProb = c.fraud_probability || 0;
                const isHighRisk = fraudProb > 0.7;

                return (
                  <tr key={c.case_id}>
                    <td className="mono-id">{c.payment_id}</td>
                    <td>{c.failure_class || 'UNKNOWN'}</td>
                    <td className="text-right currency">₹{(c.amount_paise / 100).toLocaleString('en-IN')}</td>
                    <td>
                      <span className={isHighRisk ? 'text-danger font-semibold' : 'text-success'}>
                        {(fraudProb * 100).toFixed(1)}%
                      </span>
                    </td>
                    <td>{c.recommended_action || 'NONE'}</td>
                    <td>
                      <span className={`badge ${
                        c.status === 'SUCCESS' || c.status === 'RECOVERED' ? 'badge-success' : 
                        c.status === 'PENDING_APPROVAL' ? 'badge-warning' : 
                        c.status === 'SKIPPED' || c.status === 'REJECTED' ? 'badge-danger' : 
                        'badge-neutral'
                      }`}>
                        {c.status || 'UNKNOWN'}
                      </span>
                    </td>
                    <td className="text-right">
                      <Link to={`/cases/${c.case_id}`} className="text-info text-sm hover:underline">
                        Inspect
                      </Link>
                    </td>
                  </tr>
                );
              })}
              {filteredCases.length === 0 && (
                <tr>
                  <td colSpan="7" className="text-center py-8 text-secondary">No cases match the criteria.</td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
