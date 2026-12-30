import { useEffect, useState } from "react";

const SAMPLES = [
  "Where is order A1002?",
  "I want a refund for order A1001.",
  "I'm not happy.",
];

async function api(path, payload) {
  const response = await fetch(path, {
    method: payload ? "POST" : "GET",
    headers: payload ? { "Content-Type": "application/json" } : undefined,
    body: payload ? JSON.stringify(payload) : undefined,
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The support API is not running.");
  }
  return body;
}

export default function App() {
  const [desk, setDesk] = useState({ orders: 0, faqs: 0, tickets: [], undo: null });
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [tools, setTools] = useState([]);
  const [proposals, setProposals] = useState([]);
  const [handoff, setHandoff] = useState(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadDesk() {
    setDesk(await api("/api/desk"));
  }

  useEffect(() => {
    loadDesk().catch((exc) => setError(exc.message));
  }, []);

  async function send(text) {
    const content = text.trim();
    if (!content || busy) return;
    const history = [...messages, { role: "user", content }];
    setMessages(history);
    setDraft("");
    setBusy(true);
    setError("");
    setNotice("");
    setHandoff(null);
    setTools([]);
    try {
      const body = await api("/api/chat", { messages: history });
      setMessages([...history, { role: "assistant", content: body.reply }]);
      setTools(body.tools || []);
      setHandoff(body.handoff);
      if (body.proposals?.length) setProposals(body.proposals);
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function approve(proposal) {
    setBusy(true);
    setError("");
    try {
      const body = await api("/api/approve", { proposal });
      setNotice(body.message);
      setProposals((current) => current.filter((item) => item.key !== proposal.key));
      await loadDesk();
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function undo() {
    if (!desk.undo) return;
    setBusy(true);
    setError("");
    try {
      const body = await api("/api/undo", { audit_id: desk.undo.id });
      setNotice(body.message);
      await loadDesk();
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
          <h1>Support agent</h1>
          <p>
            The agent can search {desk.faqs} FAQs, look up {desk.orders} orders, and propose a ticket.
            A ticket is saved only after you approve it. Refunds are not paid and no email is sent.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>Chat</h2>
            <p className="hint">Sample input: one customer message. Example: Where is order A1002?</p>
            <div className="chat">
              {messages.map((message, index) => (
                <p key={index} className={message.role === "user" ? "bubble bubble-user" : "bubble bubble-agent"}>
                  {message.content}
                </p>
              ))}
            </div>
            <div className="row">
              {SAMPLES.map((sample) => (
                <button key={sample} className="button button-inline button-ghost" type="button" disabled={busy} onClick={() => send(sample)}>
                  {sample}
                </button>
              ))}
            </div>
            <form
              onSubmit={(event) => {
                event.preventDefault();
                send(draft);
              }}
            >
              <label className="hint" htmlFor="message">Message</label>
              <input id="message" className="control" value={draft} onChange={(event) => setDraft(event.target.value)} />
              <button className="button" type="submit" disabled={busy}>{busy ? "Working" : "Send"}</button>
            </form>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {handoff ? (
              <p className="handoff">
                Handed to a person. {handoff.reason}. {handoff.summary}
              </p>
            ) : null}
            {tools.length ? (
              <ul className="tool-list">
                {tools.map((item, index) => (
                  <li key={index}>
                    <strong>{item.name}</strong>. {item.result}
                  </li>
                ))}
              </ul>
            ) : null}
            {proposals.map((proposal) => (
              <article key={proposal.key} className="proposal">
                <h3>{proposal.action === "create" ? "New ticket, not saved yet" : "Ticket update, not saved yet"}</h3>
                <dl>
                  {Object.entries(proposal.fields).map(([field, value]) => (
                    <span key={field}>
                      <dt>{field}</dt>
                      <dd>{value || "—"}</dd>
                    </span>
                  ))}
                </dl>
                <button className="button button-inline" type="button" disabled={busy} onClick={() => approve(proposal)}>
                  Approve
                </button>
              </article>
            ))}
          </section>
          <section className="panel">
            <h2>Tickets</h2>
            <p className="hint">{desk.tickets.length} mock tickets. Undo puts the last approved change back.</p>
            {desk.undo ? (
              <button className="button button-inline button-ghost" type="button" disabled={busy} onClick={undo}>
                Undo {desk.undo.summary}
              </button>
            ) : null}
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Ticket</th>
                    <th>Topic</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {desk.tickets.map((ticket) => (
                    <tr key={ticket.ticket_id}>
                      <td>{ticket.ticket_id}<br />{ticket.customer_name}</td>
                      <td>{ticket.topic}</td>
                      <td><span className="badge">{ticket.status}</span></td>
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
