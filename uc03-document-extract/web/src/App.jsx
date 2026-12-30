import { useEffect, useState } from "react";

export default function App() {
  const [result, setResult] = useState(null);
  const [duplicate, setDuplicate] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    fetch("/api/health")
      .then((response) => { if (!response.ok) throw new Error("api"); if (active) setError(""); })
      .catch(() => { if (active) setError("The document extract API is not running."); });
    return () => { active = false; };
  }, []);

  async function onFile(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    setBusy(true);
    setError("");
    setNotice("");
    setDuplicate("");
    try {
      const response = await fetch("/api/invoices", { method: "POST", body: form });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Request failed");
      setResult(body.extract || body);
      setDuplicate(body.duplicate ? body.message : "");
    } catch (err) {
      setResult(null);
      setDuplicate("");
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function exportExtract() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(result, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    const base = (result.filename || "extract").replace(/\.[^.]+$/, "");
    link.href = url;
    link.download = `${base}.json`;
    link.click();
    URL.revokeObjectURL(url);
  }

  async function saveExtract() {
    if (!result) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const response = await fetch("/api/saves", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(result),
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Save failed");
      setNotice(`Saved. ${body.count} extract${body.count === 1 ? "" : "s"} in data/records.json`);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <main className="page">
      <div className="shell">
        <header className="header">
          <h1>Document extract</h1>
          <p>Upload an image or a PDF. The pages go straight to the vision model. Tesseract and pdfplumber are not used. The first three pages are sent. Terms, disclaimers, and bank details are left out. A duplicate is marked on the page, not inside the JSON.</p>
        </header>
        <section className="panel">
          <h2>Read a file</h2>
          <p className="hint">Sample input: one invoice file. PDF, PNG, or JPG. An invoice, a tax invoice, or a purchase order is read. Another document stops.</p>
          <div className="row">
            <label className="button button-inline">
              Upload
              <input className="hidden-input" type="file" accept=".pdf,.png,.jpg,.jpeg" onChange={onFile} disabled={busy || saving} />
            </label>
          </div>
          {error ? <p className="error">{error}</p> : null}
          {duplicate ? <p className="duplicate">Duplicate. {duplicate}</p> : null}
          {result ? <pre className="json-view">{JSON.stringify(result, null, 2)}</pre> : null}
          {result ? (
            <div className="row">
              <button className="button button-inline" type="button" onClick={saveExtract} disabled={busy || saving}>
                {saving ? "Saving" : "Save extracted"}
              </button>
              <button className="button button-inline button-ghost" type="button" onClick={exportExtract} disabled={busy || saving}>
                Export
              </button>
            </div>
          ) : null}
          {notice ? <p className="notice">{notice}</p> : null}
        </section>
      </div>
    </main>
  );
}
