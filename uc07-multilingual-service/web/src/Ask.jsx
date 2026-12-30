import { useEffect, useRef, useState } from "react";

const NAMES = { en: "English", hi: "Hindi", kn: "Kannada", ta: "Tamil", te: "Telugu", ml: "Malayalam" };

export default function Ask() {
  const [faqs, setFaqs] = useState([]);
  const [question, setQuestion] = useState("");
  const [output, setOutput] = useState("en");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [listening, setListening] = useState(false);
  const recorder = useRef(null);

  useEffect(() => {
    fetch("/api/faqs")
      .then((response) => response.json())
      .then((data) => setFaqs(data.faqs || []))
      .catch((err) => setError(err.message));
  }, []);

  async function onSubmit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const response = await fetch("/api/language", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question, language: output }),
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

  async function startMic() {
    setError("");
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const media = new MediaRecorder(stream);
      const chunks = [];
      media.ondataavailable = (event) => {
        if (event.data.size) chunks.push(event.data);
      };
      media.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        setBusy(true);
        try {
          const blob = new Blob(chunks, { type: media.mimeType || "audio/webm" });
          const body = new FormData();
          body.append("file", blob, "speech.webm");
          const response = await fetch("/api/language/transcribe", { method: "POST", body });
          const data = await response.json();
          if (!response.ok) {
            setError(typeof data.detail === "string" ? data.detail : "The recording was not transcribed");
          } else {
            setQuestion(data.text || "");
          }
        } catch (err) {
          setError(err.message);
        } finally {
          setBusy(false);
        }
      };
      recorder.current = media;
      media.start();
      setListening(true);
    } catch (err) {
      setError("The microphone was not allowed.");
    }
  }

  function stopMic() {
    recorder.current?.stop();
    recorder.current = null;
    setListening(false);
  }

  return (
    <section className="panel">
      <h2>Ask</h2>
      <p className="hint">Type or speak the question. Pick the language for the answer. The answer is the stored FAQ line in that language.</p>
      <p className="hint">Sample input: one service question, typed or spoken. Example: How long do I have to return an item?</p>
      {faqs.map((item) => (
        <div className="chunk" key={item.id}>
          <p className="chunk-meta">{item.id}</p>
          {Object.entries(item.question || {}).map(([code, text]) => (
            <button className="choice" key={code} type="button" onClick={() => setQuestion(text)}>
              {NAMES[code] || code}: {text}
            </button>
          ))}
        </div>
      ))}
      <form onSubmit={onSubmit}>
        <label className="field">
          Question
          <input className="control" value={question} onChange={(event) => setQuestion(event.target.value)} />
        </label>
        <label className="field">
          Answer language
          <select className="control" value={output} onChange={(event) => setOutput(event.target.value)}>
            {Object.entries(NAMES).map(([code, name]) => (
              <option key={code} value={code}>{name}</option>
            ))}
          </select>
        </label>
        <div className="row">
          <button className="button button-inline" type="button" disabled={busy} onClick={listening ? stopMic : startMic}>
            {listening ? "Stop mic" : "Start mic"}
          </button>
          <button className="button button-inline" type="submit" disabled={busy || listening || !question.trim()}>
            {busy ? "Working" : "Ask"}
          </button>
        </div>
      </form>
      {listening && <p className="hint">Listening. Click Stop mic when you finish speaking.</p>}
      {error && <p className="error">{error}</p>}
      {result && (
        <div>
          <p className="hint">Question language: {NAMES[result.language] || result.language}. Answer language: {NAMES[result.output_language] || result.output_language}. Model: {result.model_called ? "called" : "not called"}.</p>
          {result.faq && <p className="hint">FAQ: {result.faq}</p>}
          <p className="answer">{result.answer}</p>
        </div>
      )}
    </section>
  );
}
