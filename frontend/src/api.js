const API_BASE_URL = 'http://localhost:8000/api';
const DASHBOARD_KEY = 'test_dashboard_key_2026';

/**
 * Centralized API client for RecoverX
 */
async function fetchClient(endpoint, options = {}) {
  const url = `${API_BASE_URL}${endpoint}`;
  
  const headers = {
    'Content-Type': 'application/json',
    'X-Dashboard-Key': DASHBOARD_KEY,
    ...options.headers,
  };

  const config = {
    ...options,
    headers,
  };

  try {
    const response = await fetch(url, config);
    if (!response.ok) {
      let errorDetail = 'Unknown Error';
      try {
        const errorData = await response.json();
        errorDetail = errorData.detail || errorData.message || JSON.stringify(errorData);
      } catch (e) {
        errorDetail = response.statusText;
      }
      throw new Error(`API Error ${response.status}: ${errorDetail}`);
    }
    
    // Some endpoints might return 204 No Content
    if (response.status === 204) return null;
    return await response.json();
  } catch (error) {
    console.error(`[API Client Error] ${options.method || 'GET'} ${endpoint}:`, error);
    throw error;
  }
}

export const api = {
  // Cases
  getCases: async (limit = 50, offset = 0) => {
    const res = await fetchClient(`/cases?limit=${limit}&offset=${offset}`);
    return res.data || [];
  },
  getCaseDetail: (caseId) => fetchClient(`/cases/${caseId}`),
  createCase: (payload) => fetchClient(`/cases`, { method: 'POST', body: JSON.stringify(payload) }),
  approveCase: (caseId, payload) => fetchClient(`/cases/${caseId}/approve`, { 
    method: 'POST', 
    headers: { 'X-Actor-Id': 'human_operator_1', 'X-Actor-Role': 'admin' },
    body: JSON.stringify(payload)
  }),
  rejectCase: (caseId, payload) => fetchClient(`/cases/${caseId}/reject`, {
    method: 'POST',
    headers: { 'X-Actor-Id': 'human_operator_1', 'X-Actor-Role': 'admin' },
    body: JSON.stringify(payload)
  }),
  executeCase: (caseId) => fetchClient(`/cases/${caseId}/execute`, { method: 'POST' }),

  // Metrics & Analytics
  getKpi: () => fetchClient(`/metrics`),
  getFunnel: () => fetchClient(`/analytics/funnel`),
  getNetworkHealth: () => fetchClient(`/network-health`),

  // Audit
  getAudit: async (limit = 50) => {
    const res = await fetchClient(`/audit?limit=${limit}`);
    return res.data || [];
  },

  // Policies
  getPolicies: () => fetchClient(`/policies`),
};
