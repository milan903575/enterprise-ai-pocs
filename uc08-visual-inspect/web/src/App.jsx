import { useEffect, useState } from "react";

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The inspection API is not running.");
  }
  return body;
}

export default function App() {
  const [samples, setSamples] = useState([]);
  const [checklist, setChecklist] = useState({ checks: [], defects: [] });
  const [sample, setSample] = useState("");
  const [file, setFile] = useState(null);
  const [expected, setExpected] = useState("");
  const [result, setResult] = useState(null);
  const [queue, setQueue] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadDesk() {
    const desk = await api("/api/samples");
    const saved = await api("/api/queue");
    setSamples(desk.samples || []);
    setChecklist(desk.checklist || { checks: [], defects: [] });
    setQueue(saved.review || []);
  }

  useEffect(() => {
    loadDesk().catch((exc) => setError(exc.message));
  }, []);

  async function inspect() {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      const body = new FormData();
      body.append("expected_code", expected);
      if (file) {
        body.append("file", file);
        const inspected = await api("/api/inspect", { method: "POST", body });
        setResult(inspected);
        setNotice(`Photo saved in the photos folder as ${inspected.filename}.`);
        await loadDesk();
      } else if (sample) {
        body.append("name", sample);
        setResult(await api("/api/inspect-sample", { method: "POST", body }));
      } else {
        throw new Error("Choose a sample photo or upload one.");
      }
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
      setNotice(`Saved. ${body.count} inspection records on file.`);
      await loadDesk();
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
    link.download = `${result.filename}.json`;
    link.click();
  }

  const preview = file ? URL.createObjectURL(file) : sample ? `/api/samples/${sample}` : "";

  return (
    <main className="page">
      <div className="shell">
        <header className="header">
          <h1>Visual inspect</h1>
          <p>
            Upload a parcel photo or pick one of the {samples.length} photos. The vision model lists visible defects.
            A blurry, dark, unclear, or low-confidence photo is flagged for a person. The app does not reject a parcel.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>Photo</h2>
            <label className="field">
              Sample
              <select className="control" value={sample} onChange={(event) => { setSample(event.target.value); setFile(null); }}>
                <option value="">Choose a sample</option>
                {samples.map((item) => (
                  <option key={item.file} value={item.file}>
                    {item.file} · {item.quality === "poor" ? "poor photo" : item.label}
                  </option>
                ))}
              </select>
            </label>
            <p className="hint">Sample input: one parcel photo. JPG, PNG, or WEBP. An expected printed code is optional.</p>
            <label className="field">
              Or upload a JPG or PNG
              <input className="control" type="file" accept="image/jpeg,image/png,image/webp" onChange={(event) => { setFile(event.target.files?.[0] || null); setSample(""); }} />
            </label>
            <label className="field">
              Expected code, optional
              <input className="control" value={expected} onChange={(event) => setExpected(event.target.value)} placeholder="190196611145" />
            </label>
            {preview ? <img className="preview" src={preview} alt="Parcel to inspect" /> : null}
            <button className="button" type="button" disabled={busy || (!file && !sample)} onClick={inspect}>
              {busy ? "Working" : "Inspect"}
            </button>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {result ? (
              <div>
                <p className="hint">Condition: {result.condition}. Confidence: {result.confidence}. Quality: {result.quality}.</p>
                <p className="hint">Defects: {result.defects.length ? result.defects.join(", ") : "none listed"}.</p>
                {result.code ? <p className="hint">Printed code: {result.code}</p> : null}
                {result.evidence ? <p className="hint">{result.evidence}</p> : null}
                {result.review ? (
                  <div className="review">
                    <p>Review. This is not a rejection.</p>
                    {result.reasons.map((reason) => <p key={reason}>{reason}</p>)}
                  </div>
                ) : <p className="notice">No review flag. A person can still check the photo.</p>}
                <div className="row">
                  <button className="button button-inline" type="button" disabled={busy} onClick={save}>Save</button>
                  <button className="button button-inline button-ghost" type="button" onClick={exportResult}>Export</button>
                </div>
              </div>
            ) : null}
          </section>
          <section className="panel">
            <h2>Checklist</h2>
            <ul className="checks">
              {(checklist.checks || []).map((item) => <li key={item}>{item}</li>)}
            </ul>
            <h2 className="field">Review queue</h2>
            <p className="hint">{queue.length} saved records need a person.</p>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Photo</th>
                    <th>Result</th>
                  </tr>
                </thead>
                <tbody>
                  {queue.map((row, index) => (
                    <tr key={`${row.filename}-${index}`}>
                      <td>{row.filename}</td>
                      <td><span className="badge">{row.condition}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
