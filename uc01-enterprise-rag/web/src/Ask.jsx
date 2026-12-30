import { useState } from "react";

export default function Ask() {
  const [role, setRole] = useState("employee");
  const [question, setQuestion] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function onSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch("/api/rag", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, role }),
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
      <p className="hint">Ask a policy question. The PDFs are the ones saved in Admin.</p>
      <p className="hint">Sample input: one question in plain language. Example: What is the leave policy?</p>
      <form onSubmit={onSubmit}>
        <label className="field">
          Ask as
          <select className="control" value={role} onChange={(event) => setRole(event.target.value)}>
            <option value="employee">employee</option>
            <option value="manager">manager</option>
          </select>
        </label>
        <label className="field">
          Question
          <input className="control" value={question} onChange={(event) => setQuestion(event.target.value)} />
        </label>
        <button className="button" type="submit" disabled={busy || !question.trim()}>
          {busy ? "Working" : "Ask"}
        </button>
      </form>
      {error && <p className="error">{error}</p>}
      {result && (
        <div>
          <p className="answer">{result.answer}</p>
          {result.chunks.map((chunk) => (
            <article className="chunk" key={chunk.citation}>
              <p className="chunk-meta">{chunk.citation} {chunk.group}</p>
              <p>{chunk.text}</p>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
