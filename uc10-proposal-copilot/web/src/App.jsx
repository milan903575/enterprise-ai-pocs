import { useEffect, useState } from "react";

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The proposal API is not running.");
  }
  return body;
}

export default function App() {
  const [rfps, setRfps] = useState([]);
  const [capabilities, setCapabilities] = useState([]);
  const [rateCard, setRateCard] = useState({ roles: {} });
  const [name, setName] = useState("");
  const [text, setText] = useState("");
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/api/desk")
      .then((desk) => {
        setRfps(desk.rfps || []);
        setCapabilities(desk.capabilities || []);
        setRateCard(desk.rate_card || { roles: {} });
      })
      .catch((exc) => setError(exc.message));
  }, []);

  async function choose(next) {
    setName(next);
    setFile(null);
    setResult(null);
    setNotice("");
    if (!next) {
      setText("");
      return;
    }
    const body = await api(`/api/rfps/${next}`);
    setText(body.text || "");
  }

  async function build() {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      const body = new FormData();
      if (file) {
        body.append("file", file);
      } else if (name) {
        body.append("name", name);
      } else if (text.trim()) {
        body.append("text", text);
      } else {
        throw new Error("Choose an RFP, upload one, or paste the requirements.");
      }
      setResult(await api("/api/draft", { method: "POST", body }));
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setBusy(true);
    setError("");
    try {
      const body = await api("/api/saves", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(result),
      });
      setNotice(`Saved. ${body.count} drafts on file.`);
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  function exportResult() {
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = `${result.source}.json`;
    link.click();
  }

  return (
    <main className="page">
      <div className="shell">
        <header className="header">
          <h1>Proposal copilot</h1>
          <p>
            Pick a fictional RFP or upload one. The draft uses only the approved capability sheets.
            Prices come from the rate card. This is not a binding quote.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>RFP</h2>
            <label className="field">
              Sample RFP
              <select className="control" value={name} onChange={(event) => choose(event.target.value).catch((exc) => setError(exc.message))}>
                <option value="">Choose an RFP</option>
                {rfps.map((item) => (
                  <option key={item.file} value={item.file}>{item.title}</option>
                ))}
              </select>
            </label>
            <p className="hint">Sample input: an RFP as text. Paste the requirements, or upload a .txt file.</p>
            <label className="field">
              Or upload a text RFP
              <input className="control" type="file" accept=".txt,text/plain" onChange={(event) => { setFile(event.target.files?.[0] || null); setName(""); }} />
            </label>
            <label className="field">
              Requirements
              <textarea className="control" rows="10" value={text} onChange={(event) => { setText(event.target.value); setName(""); setFile(null); }} />
            </label>
            <button className="button" type="button" disabled={busy} onClick={build}>
              {busy ? "Working" : "Build draft"}
            </button>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {result ? (
              <div>
                <div className="review">
                  {result.notes.map((note) => <p key={note}>{note}</p>)}
                </div>
                <h2 className="field">Compliance matrix</h2>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Id</th>
                        <th>Requirement</th>
                        <th>Status</th>
                        <th>Evidence</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.matrix.map((row) => (
                        <tr key={row.id}>
                          <td>{row.id}</td>
                          <td>{row.requirement}</td>
                          <td><span className="badge">{row.status}</span></td>
                          <td>{row.source ? `${row.source}. ` : ""}{row.evidence}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <h2 className="field">Price from the rate card</h2>
                <p className="hint">Total: {result.price_total} {result.currency}</p>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Capability</th>
                        <th>Role</th>
                        <th>Days</th>
                        <th>Amount</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.price_lines.map((line, index) => (
                        <tr key={`${line.capability_id}-${line.role}-${index}`}>
                          <td>{line.name}</td>
                          <td>{line.role}</td>
                          <td>{line.days}</td>
                          <td>{line.amount}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <h2 className="field">Outline</h2>
                <p className="draft">{result.outline}</p>
                <h2 className="field">Assumptions</h2>
                <ul className="checks">{result.assumptions.map((item) => <li key={item}>{item}</li>)}</ul>
                <h2 className="field">Exclusions</h2>
                <ul className="checks">{result.exclusions.length ? result.exclusions.map((item) => <li key={item}>{item}</li>) : <li>None listed.</li>}</ul>
                <h2 className="field">Draft proposal</h2>
                <p className="draft">{result.draft}</p>
                <div className="row">
                  <button className="button button-inline" type="button" disabled={busy} onClick={save}>Save</button>
                  <button className="button button-inline button-ghost" type="button" onClick={exportResult}>Export</button>
                </div>
              </div>
            ) : null}
          </section>
          <section className="panel">
            <h2>Approved capabilities</h2>
            <ul className="checks">
              {capabilities.map((item) => (
                <li key={item.id}>{item.id} {item.name}</li>
              ))}
            </ul>
            <h2 className="field">Rate card</h2>
            <ul className="checks">
              {Object.entries(rateCard.roles || {}).map(([role, rate]) => (
                <li key={role}>{role}: {rate} {rateCard.currency} per day</li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </main>
  );
}
