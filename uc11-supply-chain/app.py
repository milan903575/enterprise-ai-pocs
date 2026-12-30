"""UC11 supply chain exception manager. LangGraph workers read sandbox data. A reorder waits for approval."""
import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import TypedDict

from langchain.tools import tool
from langchain_groq import ChatGroq
from langgraph.graph import END, START, StateGraph

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
HERE = Path(__file__).resolve().parent
LIBRARY = HERE / "library"
LOOP_CAP = 6
SUPERVISOR_PROMPT = """You are the supervisor for one supply-chain exception.
Return one JSON object and no other text:
{"plan":"short plan"}
Ask the inventory, shipment, and supplier agents for facts.
Do not invent stock. Do not approve a reorder. A person must approve any change."""
INVENTORY_PROMPT = """You are the inventory agent.
Use only the inventory tool result.
Return one JSON object and no other text:
{"note":"short stock note"}
Do not invent stock. Do not recommend a reorder."""
SHIPMENT_PROMPT = """You are the shipment agent.
Use only the shipment tool result.
Return one JSON object and no other text:
{"note":"short shipment note"}
Do not invent an ETA. Do not recommend a reorder."""
SUPPLIER_PROMPT = """You are the supplier agent.
Use only the supplier tool result.
Return one JSON object and no other text:
{"note":"short supplier note"}
Do not invent a supplier. Do not approve a purchase."""
EXPLAIN_PROMPT = """You explain one supply-chain exception from the worker reports.
Return one JSON object and no other text:
{"summary":"short summary","alternatives":["first alternative"]}
Use only the supplied exception, inventory, supplier, shipment, and recommendation.
Do not change the recommendation. Do not approve a reorder. Do not invent stock, suppliers, or shipments.
A reorder is only a proposal. A person must approve it."""


class SupplyState(TypedDict, total=False):
    exception: dict
    policy: dict
    reorders: list
    use_model: bool
    plan: str
    inventory: dict
    shipment: dict
    supplier: dict
    recommendation: str
    qty: int
    source: str
    summary: str
    alternatives: list
    trace: list
    tools: list
    review: list


def load_env():
    for folder in (HERE, HERE.parent):
        path = folder / ".env"
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        break
    if not os.environ.get("GROQ_API_KEY", "").strip():
        raise RuntimeError("GROQ_API_KEY is missing from ai-projects/.env")
    if not os.environ.get("LANGSMITH_API_KEY", "").strip():
        os.environ["LANGSMITH_TRACING"] = "false"


def clean_text(value, limit):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def parse_json(text):
    raw = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the model did not return JSON")
    return json.loads(raw[start:end + 1])


def make_llm():
    load_env()
    return ChatGroq(
        model=MODEL,
        temperature=0,
        max_tokens=800,
        max_retries=1,
        reasoning_effort="low",
        model_kwargs={"include_reasoning": False},
    )


def ask_json(prompt, payload):
    reply = make_llm().invoke([
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps(payload)},
    ])
    content = reply.content
    if isinstance(content, list):
        content = "\n".join(block if isinstance(block, str) else str(block.get("text") or "") for block in content)
    return parse_json(content)


def available(row):
    return max(0, int(row.get("on_hand") or 0) - int(row.get("reserved") or 0))


def hours_old(updated_at, as_of):
    start = datetime.fromisoformat(str(updated_at))
    end = datetime.fromisoformat(str(as_of))
    return (end - start).total_seconds() / 3600


class Tools:
    """Sandbox tools. Reads are free. A write needs a prior approval check."""

    def __init__(self, stock, suppliers, shipments, policy):
        self.stock = stock
        self.suppliers = suppliers
        self.shipments = shipments
        self.policy = policy
        self.calls = []
        self.seen = {}

    def _remember(self, name, key, value):
        self.calls.append(name)
        if len(self.calls) > LOOP_CAP:
            raise RuntimeError("the agent loop reached its limit")
        if key in self.seen:
            return self.seen[key], True
        self.seen[key] = value
        return value, False

    def read_inventory(self, sku):
        rows = [row for row in self.stock if row.get("sku") == sku]
        value, repeated = self._remember("read_inventory", ("inventory", sku), rows)
        return value, repeated

    def read_supplier(self, sku):
        rows = [row for row in self.suppliers if row.get("sku") == sku]
        value, repeated = self._remember("read_supplier", ("supplier", sku), rows)
        return value, repeated

    def read_shipment(self, sku):
        rows = [row for row in self.shipments if row.get("sku") == sku]
        value, repeated = self._remember("read_shipment", ("shipment", sku), rows)
        return value, repeated


def inventory_report(exception, policy, rows):
    local = next((row for row in rows if row.get("warehouse") == exception["warehouse"]), None)
    others = []
    for row in rows:
        if row.get("warehouse") == exception["warehouse"]:
            continue
        others.append({
            "warehouse": row["warehouse"],
            "available": available(row),
            "open": bool(row.get("warehouse_open", True)),
        })
    return {
        "sku": exception["sku"],
        "warehouse": exception["warehouse"],
        "on_hand": int((local or {}).get("on_hand") or 0),
        "reserved": int((local or {}).get("reserved") or 0),
        "available": available(local or {}),
        "reorder_point": int((local or {}).get("reorder_point") or 0),
        "warehouse_open": bool((local or {}).get("warehouse_open", True)),
        "stale": bool(local) and hours_old(local.get("updated_at"), policy["as_of"]) > policy["stale_hours"],
        "updated_at": (local or {}).get("updated_at"),
        "other_warehouses": others,
        "missing": local is None,
        "note": "",
    }


def supplier_report(exception, rows):
    primary = next((row for row in rows if not row.get("alternate")), rows[0] if rows else None)
    alternate = next((row for row in rows if row.get("alternate") and row.get("available")), None)
    chosen = primary if primary and primary.get("available") else alternate
    return {
        "sku": exception["sku"],
        "primary_id": (primary or {}).get("supplier_id"),
        "primary_available": bool((primary or {}).get("available")),
        "alternate_id": (alternate or {}).get("supplier_id"),
        "supplier_id": (chosen or {}).get("supplier_id"),
        "available": bool(chosen),
        "lead_days": (chosen or {}).get("lead_days"),
        "missing": not rows,
        "note": "",
    }


def shipment_report(exception, rows):
    row = rows[0] if rows else {}
    return {
        "sku": exception["sku"],
        "inbound_qty": int(row.get("inbound_qty") or 0),
        "eta_days": row.get("eta_days"),
        "status": row.get("status") or "none",
        "missing": not rows,
        "note": "",
    }


def open_reorder(exception, reorders):
    for row in reorders:
        if row.get("exception_id") == exception["id"] or (
            row.get("sku") == exception["sku"] and row.get("status") == "simulated"
        ):
            return row
    return None


def decide(exception, inventory, supplier, shipment, policy, reorders):
    needed = int(exception["needed"])
    gap = max(0, needed - inventory["available"])
    if open_reorder(exception, reorders):
        return "already_ordered", 0, None
    if inventory["missing"] or supplier["missing"] or shipment["missing"]:
        return "review", 0, None
    if inventory["stale"]:
        return "review", 0, None
    if shipment["status"] == "delivered" and inventory["available"] == 0:
        return "review", 0, None
    if shipment["status"] == "in_transit" and shipment["eta_days"] is None:
        return "review", 0, None
    if shipment["status"] == "damaged":
        return "escalate", 0, None
    if not inventory["warehouse_open"]:
        return "escalate", 0, None
    if needed > policy["max_reorder_qty"]:
        return "escalate", 0, None
    if inventory["available"] >= needed and inventory["available"] >= policy["safety_stock"]:
        return "no_action" if exception["kind"] == "stockout" else "monitor", 0, None
    if exception["kind"] == "late_shipment" and inventory["available"] >= policy["safety_stock"] and inventory["available"] >= needed:
        return "monitor", 0, None
    spare = next(
        (
            row for row in inventory["other_warehouses"]
            if row["open"] and row["available"] >= gap
        ),
        None,
    )
    if spare and gap > 0:
        return "transfer", gap, spare["warehouse"]
    eta = shipment["eta_days"]
    if (
        shipment["status"] in ("in_transit", "delayed")
        and eta is not None
        and eta <= policy["wait_days"]
        and shipment["inbound_qty"] >= gap
        and gap > 0
    ):
        return "wait", 0, None
    if gap > 0 and supplier["available"]:
        qty = min(policy["max_reorder_qty"], max(gap, inventory["reorder_point"]))
        return "reorder", qty, supplier["supplier_id"]
    if gap > 0:
        return "escalate", 0, None
    return "monitor", 0, None


def proposal_for(exception, recommendation, qty, source):
    if recommendation == "reorder":
        return {
            "exception_id": exception["id"],
            "sku": exception["sku"],
            "qty": qty,
            "supplier_id": source,
            "request_id": f"{exception['id']}-{exception['sku']}-{qty}",
            "action": f"simulate: reorder {exception['sku']}",
            "status": "waiting for approval",
        }
    if recommendation == "transfer":
        return {
            "exception_id": exception["id"],
            "sku": exception["sku"],
            "qty": qty,
            "supplier_id": source,
            "request_id": f"{exception['id']}-{exception['sku']}-transfer",
            "action": f"simulate: transfer {exception['sku']} from {source}",
            "status": "waiting for approval",
        }
    return None


def worker_note(prompt, payload, use_model, review):
    if not use_model:
        return ""
    try:
        return clean_text(ask_json(prompt, payload).get("note"), 240)
    except Exception:
        review.append("A worker model note was missing. The tool result was still used.")
        return ""


def build_graph(tools):
    @tool
    def read_inventory(sku: str) -> str:
        """Read sandbox stock rows for one SKU."""
        rows, _repeated = tools.read_inventory(sku)
        return json.dumps(rows)

    @tool
    def read_shipment(sku: str) -> str:
        """Read sandbox shipment rows for one SKU."""
        rows, _repeated = tools.read_shipment(sku)
        return json.dumps(rows)

    @tool
    def read_supplier(sku: str) -> str:
        """Read sandbox supplier rows for one SKU."""
        rows, _repeated = tools.read_supplier(sku)
        return json.dumps(rows)

    def supervisor_node(state: SupplyState):
        exception = state["exception"]
        trace = list(state.get("trace") or [])
        review = list(state.get("review") or [])
        plan = "Ask inventory, shipment, and supplier, then recommend a fix."
        if state.get("use_model"):
            try:
                plan = clean_text(ask_json(SUPERVISOR_PROMPT, {"exception": exception}).get("plan"), 240) or plan
            except Exception:
                review.append("The supervisor model note was missing. The workers still ran.")
        trace.append({"agent": "supervisor", "tool": "start", "detail": plan, "repeated": False})
        return {"plan": plan, "trace": trace, "review": review}

    def inventory_node(state: SupplyState):
        exception = state["exception"]
        rows = json.loads(read_inventory.invoke({"sku": exception["sku"]}))
        report = inventory_report(exception, state["policy"], rows)
        review = list(state.get("review") or [])
        report["note"] = worker_note(INVENTORY_PROMPT, {"exception": exception, "tool_result": rows}, state.get("use_model"), review)
        trace = list(state.get("trace") or [])
        trace.append({
            "agent": "inventory",
            "tool": "read_inventory",
            "detail": report["note"] or f"{report['warehouse']} available {report['available']}",
            "repeated": False,
        })
        return {"inventory": report, "trace": trace, "review": review, "tools": list(tools.calls)}

    def shipment_node(state: SupplyState):
        exception = state["exception"]
        rows = json.loads(read_shipment.invoke({"sku": exception["sku"]}))
        report = shipment_report(exception, rows)
        review = list(state.get("review") or [])
        report["note"] = worker_note(SHIPMENT_PROMPT, {"exception": exception, "tool_result": rows}, state.get("use_model"), review)
        trace = list(state.get("trace") or [])
        trace.append({
            "agent": "shipment",
            "tool": "read_shipment",
            "detail": report["note"] or f"{report['status']} eta {report['eta_days']}",
            "repeated": False,
        })
        return {"shipment": report, "trace": trace, "review": review, "tools": list(tools.calls)}

    def supplier_node(state: SupplyState):
        exception = state["exception"]
        rows = json.loads(read_supplier.invoke({"sku": exception["sku"]}))
        report = supplier_report(exception, rows)
        review = list(state.get("review") or [])
        report["note"] = worker_note(SUPPLIER_PROMPT, {"exception": exception, "tool_result": rows}, state.get("use_model"), review)
        trace = list(state.get("trace") or [])
        trace.append({
            "agent": "supplier",
            "tool": "read_supplier",
            "detail": report["note"] or ("supplier available" if report["available"] else "supplier unavailable"),
            "repeated": False,
        })
        return {"supplier": report, "trace": trace, "review": review, "tools": list(tools.calls)}

    def decide_node(state: SupplyState):
        recommendation, qty, source = decide(
            state["exception"],
            state["inventory"],
            state["supplier"],
            state["shipment"],
            state["policy"],
            state["reorders"],
        )
        trace = list(state.get("trace") or [])
        trace.append({"agent": "supervisor", "tool": "decide", "detail": recommendation, "repeated": False})
        return {"recommendation": recommendation, "qty": qty, "source": source or "", "trace": trace}

    def explain_node(state: SupplyState):
        review = list(state.get("review") or [])
        summary = ""
        alternatives = []
        if state.get("use_model"):
            try:
                payload = ask_json(EXPLAIN_PROMPT, {
                    "exception": state["exception"],
                    "inventory": state["inventory"],
                    "supplier": state["supplier"],
                    "shipment": state["shipment"],
                    "recommendation": state["recommendation"],
                })
                summary = clean_text(payload.get("summary"), 400)
                alternatives = [clean_text(item, 200) for item in (payload.get("alternatives") or []) if clean_text(item, 200)][:3]
            except Exception:
                review.append("The model did not return a summary. The recommendation still comes from the worker reports.")
        if not summary:
            summary = f"{state['exception']['title']}. Recommendation: {state['recommendation'].replace('_', ' ')}."
        if not alternatives:
            alternatives = [summary]
        if state["recommendation"] in ("review", "escalate"):
            review.append("A person should review this exception before any stock move.")
        return {"summary": summary, "alternatives": alternatives, "review": review}

    graph = StateGraph(SupplyState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("inventory", inventory_node)
    graph.add_node("shipment", shipment_node)
    graph.add_node("supplier", supplier_node)
    graph.add_node("decide", decide_node)
    graph.add_node("explain", explain_node)
    graph.add_edge(START, "supervisor")
    graph.add_edge("supervisor", "inventory")
    graph.add_edge("inventory", "shipment")
    graph.add_edge("shipment", "supplier")
    graph.add_edge("supplier", "decide")
    graph.add_edge("decide", "explain")
    graph.add_edge("explain", END)
    return graph.compile()


def resolve(exception, stock, suppliers, shipments, policy, reorders, use_model=True):
    load_env()
    tools = Tools(stock, suppliers, shipments, policy)
    try:
        state = build_graph(tools).invoke({
            "exception": exception,
            "policy": policy,
            "reorders": reorders,
            "use_model": use_model,
            "trace": [],
            "tools": [],
            "review": [],
        })
    except RuntimeError as exc:
        return {
            "exception_id": exception["id"],
            "title": exception["title"],
            "recommendation": "escalate",
            "summary": str(exc),
            "alternatives": [],
            "inventory": {},
            "supplier": {},
            "shipment": {},
            "trace": [],
            "tools": tools.calls,
            "proposal": None,
            "review": ["The agent loop stopped at its limit."],
            "model": MODEL,
        }
    recommendation = state["recommendation"]
    qty = state.get("qty") or 0
    source = state.get("source") or None
    return {
        "exception_id": exception["id"],
        "order_id": exception["order_id"],
        "sku": exception["sku"],
        "warehouse": exception["warehouse"],
        "title": exception["title"],
        "kind": exception["kind"],
        "needed": exception["needed"],
        "recommendation": recommendation,
        "qty": qty,
        "source": source,
        "summary": state.get("summary") or "",
        "alternatives": state.get("alternatives") or [],
        "inventory": state.get("inventory") or {},
        "supplier": state.get("supplier") or {},
        "shipment": state.get("shipment") or {},
        "trace": state.get("trace") or [],
        "tools": state.get("tools") or tools.calls,
        "proposal": proposal_for(exception, recommendation, qty, source),
        "review": state.get("review") or [],
        "plan": state.get("plan") or "",
        "model": MODEL,
        "notes": [
            "Workers only read sandbox inventory, supplier, and shipment data.",
            "A reorder or transfer is simulated only after a person approves it.",
            "The app does not buy stock or dispatch a real shipment.",
        ],
    }


def allowed_action(action):
    return str(action or "").startswith("simulate:")
