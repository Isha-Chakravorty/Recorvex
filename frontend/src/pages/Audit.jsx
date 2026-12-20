import { useEffect, useState } from 'react';
import { api } from '../api';
import { Terminal } from 'lucide-react';

export default function Audit() {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadData() {
      try {
        const data = await api.getAudit(50);
        setLogs(data);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    }
    loadData();
  }, []);

  return (
    <div className="page-container max-w-5xl">
      <header className="page-header">
        <div>
          <h1 className="page-title">Audit Ledger</h1>
          <p className="text-secondary mt-1">Cryptographically verifiable system activity trace.</p>
        </div>
      </header>

      <div className="card p-0 overflow-hidden bg-bg-primary border-border-light">
        <div className="bg-bg-tertiary px-4 py-3 border-b border-border-light flex items-center gap-2 text-sm font-mono text-secondary">
          <Terminal size={16} /> system_audit_trace.log
        </div>
        
        <div className="p-4 overflow-y-auto" style={{ maxHeight: '70vh' }}>
          {loading ? (
            <div className="text-muted font-mono text-sm">Loading logs...</div>
          ) : (
            <div className="flex flex-col gap-1">
              {logs.map((log, i) => (
                <div key={i} className="font-mono text-xs flex hover:bg-bg-tertiary px-2 py-1 rounded">
                  <div className="text-muted w-48 shrink-0">{new Date(log.created_at).toISOString().replace('T', ' ').substring(0, 19)}</div>
                  <div className="text-info w-48 shrink-0">ACT-{log.action_id}</div>
                  <div className={`font-bold w-48 shrink-0 ${log.outcome === 'ERROR' ? 'text-danger' : 'text-primary'}`}>{log.step}</div>
                  <div className="text-secondary truncate">{log.reasoning} {log.api_call && `[API: ${log.api_call}]`}</div>
                </div>
              ))}
              {logs.length === 0 && (
                <div className="text-muted font-mono text-sm">No audit logs found.</div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
