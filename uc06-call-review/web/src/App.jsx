import { useEffect, useRef, useState } from "react";

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The call review API is not running.");
  }
  return body;
}

export default function App() {
  const [calls, setCalls] = useState([]);
  const [policy, setPolicy] = useState({});
  const [reviews, setReviews] = useState([]);
  const [callId, setCallId] = useState("");
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const fileInput = useRef(null);

  async function loadDesk() {
    const desk = await api("/api/desk");
    setCalls(desk.calls || []);
    setPolicy(desk.policy || {});
    setReviews(desk.reviews || []);
  }

  useEffect(() => {
    loadDesk().catch((exc) => setError(exc.message));
  }, []);

  function clearFile() {
    setFile(null);
    if (fileInput.current) {
      fileInput.current.value = "";
    }
  }

  async function review() {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      if (file) {
        const body = new FormData();
        body.append("file", file);
        const next = await api("/api/review-upload", { method: "POST", body });
        setResult(next);
        setReviews(next.reviews || []);
      } else if (callId) {
        const next = await api("/api/review", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ call_id: callId }),
        });
        setResult(next);
        setReviews(next.reviews || []);
      } else {
        throw new Error("Choose a sample call or upload a recording.");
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
        body: JSON.stringify({
          call_id: result.call_id,
          title: result.title,
          summary: result.summary,
          disposition: result.disposition,
          transcript: result.transcript,
          actions: result.actions,
          qa_flags: result.qa_flags,
          duration: result.duration,
          saved_as: result.saved_as,
        }),
      });
      setReviews(body.reviews || []);
      setNotice(`Review saved. ${body.count} reviews on file.`);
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
          <h1>Call review</h1>
          <p>
            Pick a sample call or upload a finished recording. The app writes a transcript,
            masks personal details, and suggests a summary, disposition, and actions.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>Call</h2>
            <label className="field">
              Sample call
              <select className="control" value={callId} onChange={(event) => { setCallId(event.target.value); clearFile(); setResult(null); setNotice(""); }}>
                <option value="">Choose a sample call</option>
                {calls.map((item) => (
                  <option key={item.id} value={item.id}>{item.id}</option>
                ))}
              </select>
            </label>
            <p className="hint">Sample input: a finished call recording. Use WAV, MP3, WEBM, M4A, or OGG. A recording announcement is labeled System. A support call uses Agent and Customer. Any other conference uses speaker names.</p>
            <label className="field">
              Or upload a recording
              <input ref={fileInput} className="control" type="file" accept=".wav,.mp3,.webm,.m4a,.ogg,audio/*" onChange={(event) => { setFile(event.target.files?.[0] || null); setCallId(""); }} />
            </label>
            <div className="row">
              <button className="button button-inline" type="button" disabled={busy} onClick={review}>{busy ? "Working" : "Review"}</button>
            </div>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {result ? (
              <div>
                <div className="review">{result.notes.map((note) => <p key={note}>{note}</p>)}</div>
                {result.review.length ? <div className="review">{result.review.map((item) => <p key={item}>{item}</p>)}</div> : null}
                <p className="hint">Disposition: {result.disposition.replaceAll("_", " ")}.</p>
                <p className="hint">{result.summary}</p>
                <h2 className="field">Transcript</h2>
                <ul className="checks">{result.transcript.map((item, index) => <li key={index}>{item.start}s {item.speaker}: {item.text}</li>)}</ul>
                <h2 className="field">Actions</h2>
                <ul className="checks">{result.actions.map((item) => <li key={item}>{item}</li>)}</ul>
                <h2 className="field">QA flags</h2>
                <ul className="checks">{result.qa_flags.length ? result.qa_flags.map((item) => <li key={item}>{item}</li>) : <li>No QA flags.</li>}</ul>
                {result.saved_as ? <p className="hint">Upload saved as {result.saved_as}.</p> : null}
                <button className="button" type="button" disabled={busy} onClick={save}>Save review</button>
              </div>
            ) : null}
          </section>
          <section className="panel">
            <h2>Policy</h2>
            <p className="hint">{policy.consent}</p>
            <h2 className="field">Saved reviews</h2>
            <p className="hint">{reviews.length} reviews on file.</p>
            <ul className="checks">{reviews.map((item, index) => <li key={index}>{item.call_id}: {item.disposition}{(item.transcript || []).length ? `. ${(item.transcript || []).length} transcript lines.` : ""}</li>)}</ul>
          </section>
        </div>
      </div>
    </main>
  );
}
