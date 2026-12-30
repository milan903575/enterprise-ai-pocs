import { useEffect, useState } from "react";

const EMPTY = { temperature: 0, max_tokens: 400, reasoning_effort: "low" };

function Slider({ label, min, max, step, value, onChange }) {
  return (
    <label className="field">
      <span className="slider-row">
        <span>{label}</span>
        <span className="slider-value">{value}</span>
      </span>
      <input className="slider" type="range" min={min} max={max} step={step} value={value} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function FaqEditor({ onError }) {
  const [faqs, setFaqs] = useState([]);
  const [faqId, setFaqId] = useState("");
  const [language, setLanguage] = useState("en");
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");

  async function load() {
    const response = await fetch("/api/faqs");
    const data = await response.json();
    setFaqs(data.faqs || []);
  }

  useEffect(() => {
    load().catch((err) => onError(err.message));
  }, [onError]);

  async function add(event) {
    event.preventDefault();
    const response = await fetch("/api/admin/faqs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: faqId, language, question, answer }),
    });
    const data = await response.json();
    if (!response.ok) {
      onError(typeof data.detail === "string" ? data.detail : "Could not add the FAQ");
      return;
    }
    onError("");
    setFaqs(data.faqs);
    setFaqId("");
    setQuestion("");
    setAnswer("");
  }

  async function remove(id) {
    const response = await fetch(`/api/admin/faqs?faq_id=${encodeURIComponent(id)}`, { method: "DELETE" });
    const data = await response.json();
    if (response.ok) setFaqs(data.faqs);
  }

  return (
    <div>
      <h2 className="section-title">FAQs</h2>
      <p className="hint">Add a stored question and answer. Tamil, Telugu, and Malayalam are detected by script. The model only picks the FAQ id.</p>
      <form onSubmit={add}>
        <label className="field">
          Id
          <input className="control" value={faqId} onChange={(event) => setFaqId(event.target.value)} placeholder="returns-window" />
        </label>
        <label className="field">
          Language
          <select className="control" value={language} onChange={(event) => setLanguage(event.target.value)}>
            <option value="en">English</option>
            <option value="hi">Hindi</option>
            <option value="kn">Kannada</option>
            <option value="ta">Tamil</option>
            <option value="te">Telugu</option>
            <option value="ml">Malayalam</option>
          </select>
        </label>
        <label className="field">
          Question
          <input className="control" value={question} onChange={(event) => setQuestion(event.target.value)} />
        </label>
        <label className="field">
          Stored answer
          <input className="control" value={answer} onChange={(event) => setAnswer(event.target.value)} />
        </label>
        <button className="button" type="submit" disabled={!faqId.trim() || !question.trim() || !answer.trim()}>Add FAQ</button>
      </form>
      {faqs.map((item) => (
        <div className="file-row" key={item.id}>
          <span className="file-name">{item.id}</span>
          <button className="link-button" type="button" onClick={() => remove(item.id)}>Remove</button>
        </div>
      ))}
    </div>
  );
}

export default function Admin() {
  const [settings, setSettings] = useState(EMPTY);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    fetch("/api/admin")
      .then((response) => response.json())
      .then((data) => setSettings(data.settings))
      .catch((err) => setError(err.message));
  }, []);

  function setField(name, value) {
    setSettings({ ...settings, [name]: name === "reasoning_effort" ? value : Number(value) });
  }

  async function save(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSaved("");
    try {
      const response = await fetch("/api/admin/settings", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          temperature: Number(settings.temperature),
          max_tokens: Number(settings.max_tokens),
          reasoning_effort: settings.reasoning_effort,
        }),
      });
      const data = await response.json();
      if (!response.ok) {
        setError(typeof data.detail === "string" ? data.detail : "Could not save");
      } else {
        setSettings(data.settings);
        setSaved("Saved. The next question uses these values.");
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel">
      <h2>Admin</h2>
      <p className="hint">Tune how this app matches a question, and keep the stored FAQs here. The Ask screen only asks.</p>
      <form onSubmit={save}>
        <div className="fields">
          <Slider label="Temperature" min="0" max="2" step="0.1" value={settings.temperature} onChange={(value) => setField("temperature", value)} />
          <Slider label="Max tokens" min="50" max="2000" step="50" value={settings.max_tokens} onChange={(value) => setField("max_tokens", value)} />
          <label className="field">
            Reasoning effort
            <select className="control" value={settings.reasoning_effort} onChange={(event) => setField("reasoning_effort", event.target.value)}>
              <option value="low">low</option>
              <option value="medium">medium</option>
              <option value="high">high</option>
            </select>
          </label>
        </div>
        <button className="button" type="submit" disabled={busy}>{busy ? "Saving" : "Save settings"}</button>
      </form>
      {saved && <p className="hint">{saved}</p>}
      <FaqEditor onError={setError} />
      {error && <p className="error">{error}</p>}
    </section>
  );
}
