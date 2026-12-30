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
      <p className="hint">Tune how this app writes SQL. The Ask screen only asks.</p>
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
      {error && <p className="error">{error}</p>}
    </section>
  );
}
