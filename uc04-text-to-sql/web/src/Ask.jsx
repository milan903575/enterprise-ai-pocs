import { useEffect, useState } from "react";

export default function Ask() {
  const [tables, setTables] = useState([]);
  const [tableName, setTableName] = useState("fact_sales");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/sql/tables")
      .then((response) => response.json())
      .then((data) => setTables(data.tables || []))
      .catch(() => setTables([]));
  }, []);

  const selected = tables.find((item) => item.name === tableName);
  const columns = result?.rows?.[0] ? Object.keys(result.rows[0]) : [];

  async function onSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch("/api/sql", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question }),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(typeof data.detail === "string" ? data.detail : "Request failed");
      } else {
        setResult(data);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <h2>Ask</h2>
      <p className="hint">Ask in plain language. Python checks the SQL before it runs.</p>
      <p className="hint">Sample input: one question about the allowed tables. Example: How many sales rows are there?</p>
      <label className="field">
        Tables
        <select className="control" value={tableName} onChange={(event) => setTableName(event.target.value)}>
          {tables.map((item) => (
            <option key={item.name} value={item.name}>{item.name}{item.allowed ? "" : " (not allowed)"}</option>
          ))}
        </select>
      </label>
      {selected && (
        <div>
          <p className="hint">{selected.allowed ? "Questions may use this table." : "Questions may not use this table."}</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>{selected.columns.map((column) => <th key={column}>{column}</th>)}</tr>
              </thead>
              <tbody>
                {(selected.rows || []).map((row, index) => (
                  <tr key={index}>
                    {selected.columns.map((column) => <td key={column}>{String(row[column])}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      <form onSubmit={onSubmit}>
        <label className="field">
          Question
          <input className="control" value={question} onChange={(event) => setQuestion(event.target.value)} />
        </label>
        <button className="button" type="submit" disabled={busy || !question.trim()}>
          {busy ? "Working" : "Ask"}
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {result?.rejected && <p className="answer">Rejected: {result.rejected}. SQL was not run.</p>}
      {result && !result.rejected && result.rows.length > 0 && (
        <div>
          <pre className="sql">{result.sql}</pre>
          <p className="hint">Source: {result.source}</p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr>
              </thead>
              <tbody>
                {result.rows.map((row, index) => (
                  <tr key={index}>
                    {columns.map((column) => <td key={column}>{String(row[column])}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {result && !result.rejected && result.rows.length === 0 && <p className="answer">No rows.</p>}
    </section>
  );
}
