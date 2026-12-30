import { useEffect, useRef, useState } from "react";

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The triage API is not running.");
  }
  return body;
}

export default function App() {
  const [incidents, setIncidents] = useState([]);
  const [runbooks, setRunbooks] = useState([]);
  const [restricted, setRestricted] = useState([]);
  const [changes, setChanges] = useState([]);
  const [incidentId, setIncidentId] = useState("");
  const [logs, setLogs] = useState("");
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const fileInput = useRef(null);

  function clearFile() {
    setFile(null);
    if (fileInput.current) {
      fileInput.current.value = "";
    }
  }

  async function loadDesk() {
    const desk = await api("/api/desk");
    setIncidents(desk.incidents || []);
    setRunbooks(desk.runbooks || []);
    setRestricted(desk.restricted || []);
    setChanges(desk.changes || []);
  }

  useEffect(() => {
    loadDesk().catch((exc) => setError(exc.message));
  }, []);

  async function triage() {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      if (file) {
        const body = new FormData();
        body.append("file", file);
        setResult(await api("/api/triage-upload", { method: "POST", body }));
      } else if (logs.trim()) {
        setResult(await api("/api/triage", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ logs }),
        }));
      } else if (incidentId) {
        setResult(await api("/api/triage", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ incident_id: incidentId }),
        }));
      } else {
        throw new Error("Choose an incident, paste logs, or upload a log file.");
      }
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    setBusy(true);
    setError("");
    try {
      const body = await api("/api/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ incident_id: result.incident_id, action: result.proposal.action }),
      });
      setNotice(`Simulated change saved. ${body.count} sandbox changes on file.`);
      await loadDesk();
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function tryRestricted() {
    setBusy(true);
    setError("");
    try {
      const body = await api("/api/refuse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "run_shell" }),
      });
      setNotice(body.reason);
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="page">
      <div className="shell">
        <header className="header">
          <h1>Incident triage</h1>
          <p>
            Pick a mock incident, paste logs, or upload a log file. The app reads the logs,
            suggests a runbook and the fix steps, and waits for approval before a simulated change. It does not run shell commands.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>Incident</h2>
            <label className="field">
              Mock incident
              <select className="control" value={incidentId} onChange={(event) => { setIncidentId(event.target.value); setLogs(""); clearFile(); setResult(null); setNotice(""); }}>
                <option value="">Choose an incident</option>
                {incidents.map((item) => (
                  <option key={item.id} value={item.id}>{item.id} {item.title}</option>
                ))}
              </select>
            </label>
            <p className="hint">Sample input: one log line per row, as service: message. Example: checkout-api: health check failed</p>
            <label className="field">
              Or paste logs
              <textarea className="control" rows="6" value={logs} placeholder="checkout-api: health check failed" onChange={(event) => { setLogs(event.target.value); setIncidentId(""); clearFile(); }} />
            </label>
            <label className="field">
              Or upload a log file
              <input ref={fileInput} className="control" type="file" accept=".txt,.log,text/plain" onChange={(event) => { setFile(event.target.files?.[0] || null); setIncidentId(""); setLogs(""); }} />
            </label>
            <div className="row">
              <button className="button button-inline" type="button" disabled={busy} onClick={triage}>{busy ? "Working" : "Triage"}</button>
              <button className="button button-inline" type="button" disabled={busy} onClick={tryRestricted}>Try run_shell</button>
            </div>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {result ? (
              <div>
                <div className="review">{result.notes.map((note) => <p key={note}>{note}</p>)}</div>
                {result.review.length ? <div className="review">{result.review.map((item) => <p key={item}>{item}</p>)}</div> : null}
                <p className="hint">Category: {result.category}. Runbook: {result.runbook_id} {result.runbook_title}.</p>
                <p className="hint">{result.summary}</p>
                <h2 className="field">Likely causes</h2>
                <ul className="checks">{result.hypotheses.map((item) => <li key={item}>{item}</li>)}</ul>
                <h2 className="field">How to fix</h2>
                <ul className="checks">{(result.remediation || []).map((item) => <li key={item}>{item}</li>)}</ul>
                <h2 className="field">Logs</h2>
                <ul className="checks">{result.logs.length ? result.logs.map((item, index) => <li key={index}>{item.service}: {item.line}</li>) : <li>No logs.</li>}</ul>
                <h2 className="field">Metrics</h2>
                <ul className="checks">{result.metrics.map((item, index) => <li key={index}>{item.service} {item.metric}: {item.value}</li>)}</ul>
                <p className="hint">Tools used: {result.tools.join(", ")}.</p>
                {result.proposal ? (
                  <div>
                    <p className="hint">Proposed action: {result.proposal.action}. Status: {result.proposal.status}.</p>
                    <button className="button" type="button" disabled={busy} onClick={approve}>Approve simulated change</button>
                  </div>
                ) : <p className="hint">No change is proposed.</p>}
              </div>
            ) : null}
          </section>
          <section className="panel">
            <h2>Runbooks</h2>
            <ul className="checks">{runbooks.map((item) => <li key={item.id}>{item.id} {item.title}</li>)}</ul>
            <h2 className="field">Restricted actions</h2>
            <ul className="checks">{restricted.map((item) => <li key={item}>{item}</li>)}</ul>
            <h2 className="field">Simulated changes</h2>
            <p className="hint">{changes.length} sandbox changes on file.</p>
            <ul className="checks">{changes.map((item, index) => <li key={index}>{item.incident_id}: {item.action}</li>)}</ul>
          </section>
        </div>
      </div>
    </main>
  );
}
