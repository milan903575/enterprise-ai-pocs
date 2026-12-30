import { useEffect, useState } from "react";

const EMPTY = {
  temperature: 0,
  max_tokens: 400,
  reasoning_effort: "low",
  chunk_size: 700,
  chunk_overlap: 80,
  search_k: 6,
  keep: 3,
};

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
  const [files, setFiles] = useState([]);
  const [group, setGroup] = useState("employee");
  const [error, setError] = useState("");
  const [saved, setSaved] = useState("");
  const [busy, setBusy] = useState(false);

  async function load() {
    const response = await fetch("/api/admin");
    const data = await response.json();
    setSettings(data.settings);
    setFiles(data.files);
  }

  useEffect(() => {
    load().catch((err) => setError(err.message));
  }, []);

  function setField(name, value) {
    if (name === "search_k") {
      const nextSearch = Number(value);
      const delta = nextSearch - Number(settings.search_k);
      const keep = Number(settings.keep);
      const atFloor = keep <= 1 && delta < 0;
      const atFull = keep >= 20 && delta > 0;
      const nextKeep = atFloor || atFull ? keep : Math.min(20, Math.max(1, keep + delta));
      setSettings({ ...settings, search_k: nextSearch, keep: Math.min(nextKeep, nextSearch) });
      return;
    }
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
          ...settings,
          temperature: Number(settings.temperature),
          max_tokens: Number(settings.max_tokens),
          chunk_size: Number(settings.chunk_size),
          chunk_overlap: Number(settings.chunk_overlap),
          search_k: Number(settings.search_k),
          keep: Number(settings.keep),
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

  async function upload(event) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    setError("");
    const body = new FormData();
    body.append("file", file);
    body.append("group", group);
    const response = await fetch("/api/admin/files", { method: "POST", body });
    const data = await response.json();
    if (!response.ok) {
      setError(typeof data.detail === "string" ? data.detail : "Upload failed");
    } else {
      setFiles(data.files);
    }
  }

  async function retag(name, nextGroup) {
    const response = await fetch("/api/admin/files", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name, group: nextGroup }),
    });
    const data = await response.json();
    if (response.ok) setFiles(data.files);
  }

  async function remove(name) {
    const response = await fetch(`/api/admin/files?name=${encodeURIComponent(name)}`, { method: "DELETE" });
    const data = await response.json();
    if (response.ok) setFiles(data.files);
  }

  return (
    <section className="panel">
      <h2>Admin</h2>
      <p className="hint">Keep the policy PDFs here, and tune how this app answers. The Ask screen only asks.</p>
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
          <Slider label="Chunk size" min="100" max="2000" step="50" value={settings.chunk_size} onChange={(value) => setField("chunk_size", value)} />
          <Slider label="Chunk overlap" min="0" max="1000" step="10" value={settings.chunk_overlap} onChange={(value) => setField("chunk_overlap", value)} />
          <Slider label="Search count" min="1" max="20" step="1" value={settings.search_k} onChange={(value) => setField("search_k", value)} />
          <Slider label="Chunks kept" min="1" max={settings.search_k} step="1" value={settings.keep} onChange={(value) => setField("keep", value)} />
        </div>
        <button className="button" type="submit" disabled={busy}>{busy ? "Saving" : "Save settings"}</button>
      </form>
      {saved && <p className="hint">{saved}</p>}
      <h2 className="section-title">Policy PDFs</h2>
      <div className="row">
        <select className="group-select" value={group} onChange={(event) => setGroup(event.target.value)}>
          <option value="employee">employee</option>
          <option value="manager">manager</option>
        </select>
        <label className="button button-inline">
          Upload PDF
          <input className="hidden-input" type="file" accept="application/pdf,.pdf" onChange={upload} />
        </label>
      </div>
      {files.map((file) => (
        <div className="file-row" key={file.name}>
          <span className="file-name">{file.name}</span>
          <select className="group-select" value={file.group} onChange={(event) => retag(file.name, event.target.value)}>
            <option value="employee">employee</option>
            <option value="manager">manager</option>
          </select>
          <button className="link-button" type="button" onClick={() => remove(file.name)}>Remove</button>
        </div>
      ))}
      {files.length === 0 && <p className="hint">No PDFs yet.</p>}
      {error && <p className="error">{error}</p>}
    </section>
  );
}
