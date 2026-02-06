import React, { useEffect, useRef, useState } from 'react';
import ChartView from './ChartView.jsx';

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';

function getSessionId() {
  let sid = localStorage.getItem('agentic_session_id');
  if (sid) return sid;
  if (window.crypto && window.crypto.randomUUID) {
    sid = window.crypto.randomUUID();
  } else {
    // Fallback UUID v4-ish
    sid = 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, function (c) {
      const r = (Math.random() * 16) | 0,
        v = c === 'x' ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }
  localStorage.setItem('agentic_session_id', sid);
  return sid;
}

function DebugPanel({ meta }) {
  if (!meta) return null;
  return (
    <details>
      <summary>Debug (show)</summary>
      <div className="small">
        <div>Type: {String(meta.type || '')}</div>
        <div>RAG used: {meta.type === 'rag' ? 'yes' : 'no'}</div>
        <div>Memory used: {meta.memory_used ? 'yes' : 'no'}</div>
        {meta.memory_context && (
          <div>
            <strong>Memory context:</strong>
            <pre>{String(meta.memory_context)}</pre>
          </div>
        )}
        {Array.isArray(meta.kb_hits) && meta.kb_hits.length > 0 && (
          <details>
            <summary>Show supporting passages</summary>
            {meta.kb_hits.map((h, i) => (
              <div key={i} style={{ marginBottom: 8 }}>
                <div><strong>Source:</strong> {String(h.source || '')}</div>
                <div><strong>Score:</strong> {String(h.score || '')}</div>
                <div><strong>Text:</strong> {String(h.text || '').slice(0, 600)}</div>
              </div>
            ))}
          </details>
        )}
        {meta.rag_prompt && (
          <div>
            <strong>RAG prompt:</strong>
            <pre>{String(meta.rag_prompt)}</pre>
          </div>
        )}
        <details>
          <summary>Raw JSON</summary>
          <pre>{JSON.stringify(meta, null, 2)}</pre>
        </details>
      </div>
    </details>
  );
}

export default function Chat() {
  const [messages, setMessages] = useState([]); // {role, text, meta?}
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [sessionId, setSessionId] = useState(getSessionId());
  const [sessionInfo, setSessionInfo] = useState(null);
  const boxRef = useRef(null);

  useEffect(() => {
    (async () => {
      try {
        const r = await fetch(`${API_BASE}/api/session/${sessionId}`);
        const j = await r.json();
        setSessionInfo(j);
      } catch {
        setSessionInfo(null);
      }
    })();
  }, [sessionId]);

  useEffect(() => {
    if (boxRef.current) {
      boxRef.current.scrollTop = boxRef.current.scrollHeight;
    }
  }, [messages, loading]);

  async function send() {
    const msg = (input || '').trim();
    if (!msg) return;

    setLoading(true);
    setMessages((prev) => [...prev, { role: 'user', text: msg }]);
    setInput('');

    try {
      const r = await fetch(`${API_BASE}/api/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: msg, debug: true, session_id: sessionId }),
      });
      const j = await r.json();
      if (j.session_id && j.session_id !== sessionId) {
        setSessionId(j.session_id);
        localStorage.setItem('agentic_session_id', j.session_id);
      }
      setMessages((prev) => [...prev, { role: 'assistant', text: String(j.answer || j.llm_raw || ''), meta: j }]);
    } catch (e) {
      setMessages((prev) => [...prev, { role: 'assistant', text: `Error: ${String(e)}` }]);
    } finally {
      setLoading(false);
    }
  }

  async function clearSession() {
    try {
      await fetch(`${API_BASE}/api/session/${sessionId}`, { method: 'DELETE' });
    } catch {}
    const sid = getSessionId();
    setSessionId(sid);
    setMessages([]);
    setSessionInfo(null);
  }

  function newSession() {
    const sid = getSessionId();
    setSessionId(sid);
    setMessages([]);
    setSessionInfo(null);
  }

  function onKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      send();
    }
  }

  function renderMessage(msg, idx) {
    const isUser = msg.role === 'user';
    const meta = msg.meta || {};
    return (
      <div className={`message ${isUser ? 'user' : 'assistant'}`} key={idx}>
        <div className="role">{isUser ? 'User' : 'Assistant'}</div>
        <div className="content" style={{ whiteSpace: 'pre-wrap' }}>{msg.text}</div>
        {!isUser && meta && (
          <div style={{ marginTop: 8 }}>
            {/* BI/SQL responses */}
            {meta.type === 'sql' && (
              <div>
                {meta.sql && (
                  <div className="section">
                    <h4>SQL</h4>
                    <pre>{String(meta.sql)}</pre>
                    <div className="small">Safety OK: {String(meta.safety_ok)}{meta.error ? `, Error: ${meta.error}` : ''}</div>
                  </div>
                )}
                {Array.isArray(meta.data) && meta.data.length > 0 && (
                  <div className="section">
                    <h4>Chart</h4>
                    <ChartView dataRows={meta.data} chartTypeOverride={'auto'} />
                  </div>
                )}
                <div className="section">
                  <h4>Results Table</h4>
                  <div className="table-container">
                    {Array.isArray(meta.data) && meta.data.length > 0 ? (
                      <table>
                        <thead>
                          <tr>
                            {Object.keys(meta.data[0]).map((h) => (
                              <th key={h}>{h}</th>
                            ))}
                          </tr>
                        </thead>
                        <tbody>
                          {meta.data.map((row, i) => (
                            <tr key={i}>
                              {Object.keys(meta.data[0]).map((h) => (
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

            {/* Non-BI: show sources and kb_hits if present */}
            {meta.type !== 'sql' && Array.isArray(meta.sources) && meta.sources.length > 0 && (
              <div className="section">
                <h4>Sources</h4>
                <ul>
                  {meta.sources.map((s, i) => (
                    <li key={i}>{String(s)}</li>
                  ))}
                </ul>
              </div>
            )}

            {Array.isArray(meta.kb_hits) && meta.kb_hits.length > 0 && (
              <details className="section">
                <summary>Show supporting passages</summary>
                {meta.kb_hits.map((h, i) => (
                  <div key={i} style={{ marginBottom: 8 }}>
                    <div><strong>Source:</strong> {String(h.source || '')}</div>
                    <div><strong>Score:</strong> {String(h.score || '')}</div>
                    <div><strong>Text:</strong> {String(h.text || '').slice(0, 600)}</div>
                  </div>
                ))}
              </details>
            )}

            <DebugPanel meta={meta} />
          </div>
        )}
      </div>
    );
  }

  return (
    <div>
      <div className="section" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <div className="small">Session: {sessionId}</div>
        <button onClick={newSession}>New Session</button>
        <button onClick={clearSession}>Clear History</button>
        <div className="small" style={{ marginLeft: 'auto' }}>
          Messages: {messages.length} {loading && '• Thinking...'}
        </div>
      </div>

      <div className="chat-box" ref={boxRef}>
        {messages.length === 0 ? (
          <div className="small">
            <p>Welcome! Try prompts like:</p>
            <ul>
              <li>"How many vacant seats in Block 3 this month?"</li>
              <li>"List AC rooms available for first-years."</li>
              <li>"Show mess breakfast options for nut allergies."</li>
              <li>"What are hostel types and their fees?"</li>
            </ul>
          </div>
        ) : (
          messages.map((m, i) => renderMessage(m, i))
        )}
      </div>

      <div className="section">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Type a message... (Enter to send, Shift+Enter for newline)"
          style={{ minHeight: 100 }}
        />
        <div style={{ marginTop: 8 }}>
          <button onClick={send} disabled={loading || !input.trim()}>Send</button>
          <button onClick={() => setInput('')}>Clear</button>
          {loading && <span className="small" style={{ marginLeft: 8 }}>Thinking...</span>}
        </div>
      </div>
    </div>
  );
}
