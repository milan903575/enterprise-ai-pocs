import { useEffect, useState } from "react";

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The review API is not running.");
  }
  return body;
}

export default function App() {
  const [docs, setDocs] = useState([]);
  const [playbook, setPlaybook] = useState({ clauses: [] });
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
        setDocs(desk.docs || []);
        setPlaybook(desk.playbook || { clauses: [] });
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
    const body = await api(`/api/docs/${next}`);
    setText(body.text || "");
  }

  async function runReview() {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      const body = new FormData();
      if (file) body.append("file", file);
      else if (name) body.append("name", name);
      else if (text.trim()) body.append("text", text);
      else throw new Error("Choose a document, upload one, or paste the text.");
      setResult(await api("/api/review", { method: "POST", body }));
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
      setNotice(`Saved. ${body.count} reviews on file.`);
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
          <h1>Contract review</h1>
          <p>
            Pick a fictional contract or RFP, or upload one. The app compares each clause with the playbook
            and cites the section. This is advisory only. It is not a legal conclusion.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>Document</h2>
            <label className="field">
              Sample document
              <select className="control" value={name} onChange={(event) => choose(event.target.value).catch((exc) => setError(exc.message))}>
                <option value="">Choose a document</option>
                {docs.map((item) => (
                  <option key={item.file} value={item.file}>{item.title}</option>
                ))}
              </select>
            </label>
            <p className="hint">Sample input: a contract or RFP as text. Paste the clauses, or upload a .txt file.</p>
            <label className="field">
              Or upload a text document
              <input className="control" type="file" accept=".txt,text/plain" onChange={(event) => { setFile(event.target.files?.[0] || null); setName(""); }} />
            </label>
            <label className="field">
              Text
              <textarea className="control" rows="12" value={text} onChange={(event) => { setText(event.target.value); setName(""); setFile(null); }} />
            </label>
            <button className="button" type="button" disabled={busy} onClick={runReview}>
              {busy ? "Working" : "Review"}
            </button>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {result ? (
              <div>
                <div className="review">
                  {result.notes.map((note) => <p key={note}>{note}</p>)}
                </div>
                <h2 className="field">Clause table</h2>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Section</th>
                        <th>Type</th>
                        <th>Risk</th>
                        <th>Citation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.rows.map((row, index) => (
                        <tr key={`${row.source}-${index}`}>
                          <td>{row.section || "-"} {row.title}</td>
                          <td>{row.type}</td>
                          <td><span className="badge">{row.risk}</span></td>
                          <td>{row.source}. {row.quote} {row.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <h2 className="field">Review questions</h2>
                <ul className="checks">
                  {result.questions.length ? result.questions.map((item) => <li key={item}>{item}</li>) : <li>None listed.</li>}
                </ul>
                <div className="row">
                  <button className="button button-inline" type="button" disabled={busy} onClick={save}>Save</button>
                  <button className="button button-inline button-ghost" type="button" onClick={exportResult}>Export</button>
                </div>
              </div>
            ) : null}
          </section>
          <section className="panel">
            <h2>Playbook</h2>
            <ul className="checks">
              {(playbook.clauses || []).map((item) => (
                <li key={item.id}>{item.id} {item.type}: {item.rule}</li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </main>
  );
}
