import { useState } from "react";
import Admin from "./Admin";
import Ask from "./Ask";

export default function App() {
  const [tab, setTab] = useState("ask");
  return (
    <main className="page">
      <div className="shell">
        <header className="header">
          <h1>Enterprise RAG</h1>
        </header>
        <nav className="tabs">
          <button className={tab === "ask" ? "tab tab-active" : "tab"} type="button" onClick={() => setTab("ask")}>Ask</button>
          <button className={tab === "admin" ? "tab tab-active" : "tab"} type="button" onClick={() => setTab("admin")}>Admin</button>
        </nav>
        {tab === "ask" ? <Ask /> : <Admin />}
      </div>
    </main>
  );
}
