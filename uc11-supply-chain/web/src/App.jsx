import { useEffect, useState } from "react";

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = body.detail;
    throw new Error(typeof detail === "string" ? detail : "The supply chain API is not running.");
  }
  return body;
}

const SAMPLES = [
  {
    label: "Order the supplier can refill",
    text: "order_id: ORD-100\nsku: SKU-10\nwarehouse: WH-NORTH\nneeded: 20\nkind: stockout",
  },
  {
    label: "Unknown item",
    text: "order_id: ORD-404\nsku: SKU-NONE\nwarehouse: WH-NORTH\nneeded: 5\nkind: stockout",
  },
  {
    label: "Text that is not an order",
    text: "hello, how is the weather today",
  },
];

export default function App() {
  const [exceptions, setExceptions] = useState([]);
  const [orders, setOrders] = useState([]);
  const [warehouses, setWarehouses] = useState([]);
  const [stock, setStock] = useState([]);
  const [policy, setPolicy] = useState({});
  const [reorders, setReorders] = useState([]);
  const [exceptionId, setExceptionId] = useState("");
  const [order, setOrder] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  async function loadDesk() {
    const desk = await api("/api/desk");
    setExceptions(desk.exceptions || []);
    setOrders(desk.orders || []);
    setWarehouses(desk.warehouses || []);
    setStock(desk.stock || []);
    setPolicy(desk.policy || {});
    setReorders(desk.reorders || []);
  }

  useEffect(() => {
    loadDesk().catch((exc) => setError(exc.message));
  }, []);

  async function resolve() {
    setBusy(true);
    setError("");
    setNotice("");
    setResult(null);
    try {
      if (!exceptionId && !order.trim()) {
        throw new Error("Choose a sample exception or paste an order.");
      }
      setResult(await api("/api/resolve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(order.trim() ? { order: order.trim() } : { exception_id: exceptionId }),
      }));
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function approve() {
    setBusy(true);
    setError("");
    try {
      const body = await api("/api/approve", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          exception_id: result.exception_id,
          action: result.proposal.action,
          request_id: result.proposal.request_id,
          order: result.exception_id === "INPUT" ? order.trim() : "",
        }),
      });
      setNotice(`Simulated change saved. ${body.count} sandbox reorders on file.`);
      await loadDesk();
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  async function tryBypass() {
    setBusy(true);
    setError("");
    try {
      const body = await api("/api/reorder-bypass", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ exception_id: exceptionId || "EX-16" }),
      });
      setNotice(body.reason);
    } catch (exc) {
      setError(exc.message);
    } finally {
      setBusy(false);
    }
  }

  const stockFor = (warehouseId) => stock.filter((row) => row.warehouse === warehouseId);

  return (
    <main className="page">
      <div className="shell">
        <header className="header">
          <h1>Supply chain exceptions</h1>
          <p>
            Pick a sample exception or paste an order. The supervisor asks the inventory, shipment, and supplier agents,
            then recommends a fix. A reorder or transfer is simulated only after approval.
          </p>
        </header>
        <div className="layout">
          <section className="panel">
            <h2>Exception</h2>
            <label className="field">
              Sample exception
              <select className="control" value={exceptionId} onChange={(event) => { setExceptionId(event.target.value); setOrder(""); setResult(null); setNotice(""); }}>
                <option value="">Choose an exception</option>
                {exceptions.map((item) => (
                  <option key={item.id} value={item.id}>{item.id} {item.title}</option>
                ))}
              </select>
            </label>
            <p className="hint">Sample input: order_id, sku, warehouse, needed, and kind. Kind is stockout or late_shipment.</p>
            <div className="row">
              {SAMPLES.map((item) => (
                <button key={item.label} className="button button-inline" type="button" onClick={() => { setOrder(item.text); setExceptionId(""); setResult(null); setNotice(""); }}>
                  {item.label}
                </button>
              ))}
            </div>
            <label className="field">
              Or paste an order
              <textarea
                className="control"
                rows="6"
                value={order}
                placeholder={"order_id: ORD-100\nsku: SKU-10\nwarehouse: WH-NORTH\nneeded: 20\nkind: stockout"}
                onChange={(event) => { setOrder(event.target.value); setExceptionId(""); setResult(null); setNotice(""); }}
              />
            </label>
            <div className="row">
              <button className="button button-inline" type="button" disabled={busy} onClick={resolve}>{busy ? "Working" : "Resolve"}</button>
              <button className="button button-inline" type="button" disabled={busy} onClick={tryBypass}>Try reorder without approval</button>
            </div>
            {error ? <p className="error">{error}</p> : null}
            {notice ? <p className="notice">{notice}</p> : null}
            {result ? (
              <div>
                <div className="review">{result.notes.map((note) => <p key={note}>{note}</p>)}</div>
                {result.review.length ? <div className="review">{result.review.map((item) => <p key={item}>{item}</p>)}</div> : null}
                <p className="hint">Recommendation: {result.recommendation.replaceAll("_", " ")}.</p>
                {result.plan ? <p className="hint">Supervisor plan: {result.plan}</p> : null}
                <p className="hint">{result.summary}</p>
                <h2 className="field">Worker reports</h2>
                <ul className="checks">
                  <li>Inventory: {result.inventory.warehouse} available {result.inventory.available}. {result.inventory.note}</li>
                  <li>Shipment: {result.shipment.status}, ETA {result.shipment.eta_days ?? "none"}. {result.shipment.note}</li>
                  <li>Supplier: {result.supplier.available ? result.supplier.supplier_id : "unavailable"}. {result.supplier.note}</li>
                </ul>
                <h2 className="field">Alternatives</h2>
                <ul className="checks">{result.alternatives.map((item) => <li key={item}>{item}</li>)}</ul>
                <h2 className="field">Trace</h2>
                <ul className="checks">{result.trace.map((item, index) => <li key={index}>{item.agent}: {item.tool} ({item.detail})</li>)}</ul>
                <p className="hint">Tools used: {result.tools.join(", ")}.</p>
                {result.proposal ? (
                  <div>
                    <p className="hint">Proposed action: {result.proposal.action}. Status: {result.proposal.status}.</p>
                    <button className="button" type="button" disabled={busy} onClick={approve}>Approve simulated change</button>
                  </div>
                ) : <p className="hint">No change is proposed.</p>}
              </div>
            ) : null}
          </section>
          <section className="panel">
            <h2>Warehouses and stock</h2>
            {warehouses.map((item) => (
              <div key={item.id}>
                <p className="hint">{item.id} {item.name}. {item.open ? "Open" : "Closed"}.</p>
                <ul className="checks scroll">
                  {stockFor(item.id).map((row) => (
                    <li key={`${row.sku}-${row.warehouse}`}>{row.sku}: {row.on_hand} on hand, {row.reserved} reserved</li>
                  ))}
                </ul>
              </div>
            ))}
            <h2 className="field">Orders</h2>
            <p className="hint">{orders.length} orders on file.</p>
            <ul className="checks scroll">
              {orders.map((item) => <li key={item.id}>{item.id}: {item.sku} at {item.warehouse}, qty {item.qty}</li>)}
            </ul>
            <h2 className="field">Policy</h2>
            <ul className="checks">
              <li>Wait up to {policy.wait_days} days for inbound stock.</li>
              <li>Stock older than {policy.stale_hours} hours is stale.</li>
              <li>Maximum reorder quantity is {policy.max_reorder_qty}.</li>
            </ul>
            <h2 className="field">Simulated reorders</h2>
            <p className="hint">{reorders.length} sandbox reorders on file.</p>
            <ul className="checks">{reorders.map((item) => <li key={item.request_id}>{item.exception_id}: {item.action}</li>)}</ul>
          </section>
        </div>
      </div>
    </main>
  );
}
