import React, { useEffect, useState } from 'react';
import ChartView from './ChartView.jsx';
import Chat from './Chat.jsx';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export default function App() {
  const [tab, setTab] = useState('query'); // 'query' | 'chat'
  const [question, setQuestion] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [chartOverride, setChartOverride] = useState('auto');
  const [health, setHealth] = useState({ status: 'unknown', ollama: 'unknown' });

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(`${API_BASE}/health`);
        const j = await r.json();
        setHealth(j);
      } catch {
        setHealth({ status: 'degraded', ollama: 'disconnected' });
      }
    })();
  }, []);

  async function submitQuery() {
    const q = (question || '').trim();
    if (!q) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const r = await fetch(`${API_BASE}/api/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: q }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j = await r.json();
      setResult(j);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  function clearQuery() {
    setQuestion('');
    setResult(null);
    setError(null);
    setChartOverride('auto');
  }

  const isHealthy = health.status === 'healthy' || health.ollama === 'connected';

  const dataRows = result?.data || [];

  return (
    <div className="container">
      <div className="header">
        <h2>Agentic Hostel Management System</h2>
        <div>
          <span className={`badge ${isHealthy ? 'green' : 'red'}`}>
            {isHealthy ? 'Healthy' : 'Degraded'}
          </span>
        </div>
      </div>

      <div className="tabs">
        <button onClick={() => setTab('query')} disabled={tab === 'query'}>Query Mode</button>
        <button onClick={() => setTab('chat')} disabled={tab === 'chat'}>Chat Mode</button>
      </div>

      {tab === 'query' ? (
        <div>
          <div className="section">
            <label>
              Ask a data question:
              <textarea value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="e.g., How many vacant seats in Block 3 this month?" />
            </label>
            <div style={{ marginTop: 8 }}>
              <button onClick={submitQuery} disabled={loading || !question.trim()}>Ask</button>
              <button onClick={clearQuery}>Clear</button>
              {loading && <span className="small" style={{ marginLeft: 8 }}>Thinking...</span>}
            </div>
          </div>

          {error && (
            <div className="section">
              <strong>Error:</strong> {error}
            </div>
          )}

          {result && (
            <div className="section">
              <h3>Results</h3>
              <div className="section">
                <h4>1) Prompt</h4>
                <pre>{result.prompt || ''}</pre>
              </div>
              <div className="section">
                <h4>2) Raw LLM Response</h4>
                <pre>{result.llm_raw || ''}</pre>
              </div>
              <div className="section">
                <h4>3) Extracted SQL + Safety</h4>
                <pre>{result.sql || ''}</pre>
                <div className="small">Safety OK: {String(result.safety_ok)}{result.error ? `, Error: ${result.error}` : ''}</div>
              </div>
              <div className="section">
                <h4>4) Chart</h4>
                <div style={{ marginBottom: 8 }}>
                  <label>Override: </label>
                  <select value={chartOverride} onChange={(e) => setChartOverride(e.target.value)}>
                    <option value="auto">Auto</option>
                    <option value="bar">Bar</option>
                    <option value="pie">Pie</option>
                    <option value="line">Line</option>
                  </select>
                </div>
                <div style={{ maxWidth: 920 }}>
                  <ChartView dataRows={dataRows} chartTypeOverride={chartOverride} />
                </div>
              </div>
              <div className="section">
                <h4>5) Results Table</h4>
                <div className="table-container">
                  {Array.isArray(dataRows) && dataRows.length > 0 ? (
                    <table>
                      <thead>
                        <tr>
                          {Object.keys(dataRows[0]).map((h) => (
                            <th key={h}>{h}</th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {dataRows.map((row, idx) => (
                          <tr key={idx}>
                            {Object.keys(dataRows[0]).map((h) => (
                              <td key={h}>{String(row[h])}</td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  ) : (
                    <div>(no rows)</div>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        <Chat />
      )}
    </div>
  );
}
