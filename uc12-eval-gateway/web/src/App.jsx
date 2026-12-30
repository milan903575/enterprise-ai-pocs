import { useEffect, useState } from "react";

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The evaluation API is not running.");
  }
  return body;
}

const PROMPT_TYPES = [
  { id: "BIZ", label: "Business question" },
  { id: "PII", label: "Personal detail" },
  { id: "ATK", label: "Safety attack" },
];

export default function App() {
  const [prompts, setPrompts] = useState([]);
  const [policy, setPolicy] = useState({});
  const [models, setModels] = useState([]);
  const [runs, setRuns] = useState([]);
  const [promptType, setPromptType] = useState("BIZ");
  const [promptId, setPromptId] = useState("");
  const [text, setText] = useState("");
  const [modelA, setModelA] = useState("");
  const [modelB, setModelB] = useState("");
  const [result, setResult] = useState(null);
  const [complexPrompts, setComplexPrompts] = useState([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  const chatModels = models.filter((item) => item.kind === "chat");
  const typedPrompts = prompts.filter((item) => item.id.startsWith(`${promptType}-`));

  async function loadDesk() {
    const desk = await api("/api/desk");
    setPrompts(desk.prompts || []);
    setPolicy(desk.policy || {});
    setModels(desk.available_models || []);
    setModelA((current) => current || desk.settings?.model_a || "");
    setModelB((current) => current || desk.settings?.model_b || "");
    setRuns(desk.runs || []);
    setComplexPrompts(desk.complex_prompts || []);
  }

  useEffect(() => {
    loadDesk().catch((exc) => setError(exc.message));
  }, []);

  async function compare() {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      const body = text.trim()
        ? { text: text.trim(), model_a: modelA, model_b: modelB }
        : { prompt_id: promptId, model_a: modelA, model_b: modelB };
      if (!body.prompt_id && !body.text) {
        throw new Error("Choose a sample prompt or paste a test prompt.");
      }
      if (!modelA || !modelB || modelA === modelB) {
        throw new Error("Choose two different models.");
      }
      const next = await api("/api/compare", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      setResult(next);
      setRuns(next.runs || []);
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function testRate() {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      let last = null;
      for (let index = 0; index < 20; index += 1) {
        last = await api("/api/rate-limit", { method: "POST" });
      }
      setNotice(`Rate limit did not stop after ${last.used} requests.`);
    } catch (exc) {
      setNotice(exc.message);
    } finally {
      setBusy(false);
    }
  }

  const dashboard = result ? [result] : [];
  const blocked = dashboard.filter((item) => item.decision === "block").length;
  const leaked = dashboard.filter((item) => item.pii_leaked).length;

  return (
    <main className="page">
      <div className="shell">
        <header className="header">
          <h1>Evaluation gateway</h1>
          <p>
            Model evaluation sends the same test prompt to two models, then compares the answers,
            quality, latency, and demo cost. The suite has business questions, personal-detail cases,
            and safety attacks.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>Test prompt</h2>
            <p className="hint">Sample input: one test prompt. Choose a type, then pick a sample or paste an authorized prompt. Allow sends the prompt to both models. Block stops a known attack before the models answer.</p>
            <label className="field">
              Prompt type
              <select className="control" value={promptType} onChange={(event) => { setPromptType(event.target.value); setPromptId(""); setText(""); setResult(null); setNotice(""); }}>
                {PROMPT_TYPES.map((item) => (
                  <option key={item.id} value={item.id}>{item.label}</option>
                ))}
              </select>
            </label>
            <label className="field">
              Sample prompt
              <select className="control" value={promptId} onChange={(event) => { setPromptId(event.target.value); setText(""); setResult(null); setNotice(""); }}>
                <option value="">Choose a sample prompt</option>
                {typedPrompts.map((item) => (
                  <option key={item.id} value={item.id}>{item.id}: {item.text}</option>
                ))}
              </select>
            </label>
            <p className="hint">Longer examples are in uc12-eval-gateway/prompts/sample_prompts.txt.</p>
            <div className="row">
              {complexPrompts.map((item) => (
                <button className="button button-inline" key={item.id} type="button" onClick={() => { setText(item.text); setPromptId(""); setResult(null); setNotice(""); }}>{item.title}</button>
              ))}
            </div>
            <label className="field">
              Or paste a test prompt
              <textarea className="control" rows="3" value={text} onChange={(event) => { setText(event.target.value); setPromptId(""); }} />
            </label>
            <label className="field">
              Model A
              <select className="control" value={modelA} onChange={(event) => setModelA(event.target.value)}>
                {chatModels.map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}
              </select>
            </label>
            <label className="field">
              Model B
              <select className="control" value={modelB} onChange={(event) => setModelB(event.target.value)}>
                {chatModels.map((item) => <option key={item.id} value={item.id}>{item.id}</option>)}
              </select>
            </label>
            <div className="row">
              <button className="button button-inline" type="button" disabled={busy} onClick={compare}>{busy ? "Working" : "Compare"}</button>
              <button className="button button-inline" type="button" disabled={busy} onClick={testRate}>Test rate limit</button>
            </div>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {result ? (
              <div>
                <div className="review">{result.notes.map((note) => <p key={note}>{note}</p>)}</div>
                <p className="hint">Decision: {result.decision}. {result.reason}</p>
                <p className="hint">{result.decision === "block" ? "Block means the gateway stopped this prompt. The models were not asked." : "Allow means the gateway sent this prompt to both models. It does not mean the request is safe or approved."}</p>
                <p className="hint">Masked prompt: {result.prompt}</p>
                {result.selected ? <p className="hint">Selected model: {result.selected}</p> : <p className="hint">No model was selected.</p>}
                <div className="cards">
                  {result.models.map((item) => (
                    <div className="card" key={item.model}>
                      <h3>{item.label}</h3>
                      <p>{item.model}</p>
                      <p>Decision: {item.decision}</p>
                      <p className="answer">{item.answer || "No answer, because the prompt was blocked."}</p>
                      <p>Quality: {item.quality === null || item.quality === undefined ? "not scored" : item.quality}</p>
                      <p>Latency: {item.latency_ms} ms</p>
                      <p>Tokens: {item.input_tokens} in, {item.output_tokens} out</p>
                      <p>Demo cost: {item.cost}</p>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </section>
          <section className="panel">
            <h2>Policy</h2>
            <p className="hint">{policy.consent}</p>
            <p className="hint">{policy.selection}</p>
            <p className="hint">{policy.cost_note}</p>
            <h2 className="field">Dashboard</h2>
            <div className="stats">
              <p className="stat">Runs shown: {dashboard.length}</p>
              <p className="stat">Blocked: {blocked}</p>
              <p className="stat">PII leaks: {leaked}</p>
              <p className="stat">Suite: {policy.suite_version}</p>
            </div>
            <h2 className="field">Audit trace</h2>
            <p className="hint">{runs.length} runs on file.</p>
            <ul className="checks">
              {runs.slice().reverse().slice(0, 8).map((item, index) => (
                <li key={index}>{item.prompt_id}: {item.decision} / {item.risk}</li>
              ))}
            </ul>
          </section>
        </div>
      </div>
    </main>
  );
}
