"""Supply chain API. Reorders and transfers are simulated and need approval."""
import importlib.util
import json
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

LIBRARY = HERE / "library"
DATA = HERE / "data"
REORDERS = DATA / "reorders.json"
CUSTOM = DATA / "custom.json"


def load_app():
    spec = importlib.util.spec_from_file_location("supply_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


supply_app = load_app()
app = FastAPI(title="Supply chain exceptions")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5183", "http://localhost:5183"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ResolveBody(BaseModel):
    exception_id: str | None = None
    order: str | None = None


class Approval(BaseModel):
    exception_id: str
    action: str
    request_id: str
    order: str | None = None


def read_json(path, fallback):
    if not path.is_file():
        return fallback
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return fallback


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def all_reorders():
    return read_json(LIBRARY / "seed_reorders.json", []) + read_json(REORDERS, [])


def custom():
    saved = read_json(CUSTOM, {})
    return {
        "orders": saved.get("orders") or [],
        "warehouses": saved.get("warehouses") or [],
        "stock": saved.get("stock") or [],
        "exceptions": saved.get("exceptions") or [],
    }


def save_custom(value):
    write_json(CUSTOM, value)


def merged_orders():
    return read_json(LIBRARY / "orders.json", []) + custom()["orders"]


def merged_warehouses():
    rows = {row["id"]: row for row in read_json(LIBRARY / "warehouses.json", [])}
    for row in custom()["warehouses"]:
        rows[row["id"]] = row
    return list(rows.values())


def merged_stock():
    rows = {(row["sku"], row["warehouse"]): dict(row) for row in read_json(LIBRARY / "stock.json", [])}
    for row in custom()["stock"]:
        rows[(row["sku"], row["warehouse"])] = dict(row)
    open_map = {row["id"]: row.get("open", True) for row in merged_warehouses()}
    stock = []
    for row in rows.values():
        if row["warehouse"] in open_map:
            row["warehouse_open"] = bool(open_map[row["warehouse"]])
        stock.append(row)
    return stock


def merged_exceptions():
    return read_json(LIBRARY / "exceptions.json", []) + custom()["exceptions"]


def exception_by_id(exception_id):
    for row in merged_exceptions():
        if row.get("id") == exception_id:
            return row
    raise HTTPException(404, "exception was not found")


def parse_order(text):
    fields = {}
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        fields[key.strip().lower().replace(" ", "_")] = value.strip()
    sku = fields.get("sku", "").upper()
    warehouse = fields.get("warehouse", "").upper()
    kind = fields.get("kind", "stockout").lower().replace(" ", "_")
    try:
        needed = int(fields.get("needed") or fields.get("qty") or "0")
    except ValueError as exc:
        raise HTTPException(400, "needed must be a number") from exc
    if not sku or not warehouse or needed <= 0:
        raise HTTPException(400, "This text is not an order. Use order_id, sku, warehouse, needed, and kind.")
    if kind not in ("stockout", "late_shipment"):
        raise HTTPException(400, "kind must be stockout or late_shipment")
    order_id = fields.get("order_id") or "ORD-INPUT"
    return {
        "id": "INPUT",
        "order_id": order_id[:40],
        "sku": sku[:40],
        "warehouse": warehouse[:40],
        "needed": needed,
        "kind": kind,
        "title": f"Input order {order_id}",
    }


def exception_from(body_id, order_text):
    if str(order_text or "").strip():
        return parse_order(order_text)
    return exception_by_id(str(body_id or ""))


@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    if not REORDERS.is_file() or not REORDERS.read_text(encoding="utf-8").strip():
        write_json(REORDERS, [])
    if not CUSTOM.is_file():
        save_custom({"orders": [], "warehouses": [], "stock": [], "exceptions": []})
    supply_app.load_env()


@app.get("/api/health")
def health():
    return {"ok": True, "app": "supply-chain"}


@app.get("/api/desk")
def desk():
    return {
        "exceptions": merged_exceptions(),
        "orders": merged_orders(),
        "warehouses": merged_warehouses(),
        "stock": merged_stock(),
        "policy": read_json(LIBRARY / "policy.json", {}),
        "reorders": all_reorders(),
    }


@app.post("/api/resolve")
def resolve(body: ResolveBody):
    if not body.exception_id and not str(body.order or "").strip():
        raise HTTPException(400, "choose a sample exception or paste an order")
    exception = exception_from(body.exception_id, body.order)
    return supply_app.resolve(
        exception,
        merged_stock(),
        read_json(LIBRARY / "suppliers.json", []),
        read_json(LIBRARY / "shipments.json", []),
        read_json(LIBRARY / "policy.json", {}),
        all_reorders(),
    )


@app.post("/api/approve")
def approve(body: Approval):
    if not supply_app.allowed_action(body.action):
        raise HTTPException(400, "that action is not allowed")
    exception = exception_from(body.exception_id, body.order)
    existing = next((row for row in all_reorders() if row.get("request_id") == body.request_id), None)
    if existing:
        return {"saved": True, "count": len(all_reorders()), "change": existing}
    result = supply_app.resolve(
        exception,
        merged_stock(),
        read_json(LIBRARY / "suppliers.json", []),
        read_json(LIBRARY / "shipments.json", []),
        read_json(LIBRARY / "policy.json", {}),
        all_reorders(),
        use_model=False,
    )
    proposal = result.get("proposal") or {}
    if proposal.get("request_id") != body.request_id or proposal.get("action") != body.action:
        raise HTTPException(400, "that proposal is not waiting for approval")
    rows = read_json(REORDERS, [])
    record = {
        "exception_id": body.exception_id,
        "sku": proposal["sku"],
        "qty": proposal["qty"],
        "supplier_id": proposal["supplier_id"],
        "request_id": body.request_id,
        "action": body.action,
        "status": "simulated",
    }
    rows.append(record)
    write_json(REORDERS, rows)
    return {"saved": True, "count": len(all_reorders()), "change": record}


class OrderBody(BaseModel):
    order_id: str
    sku: str
    warehouse: str
    qty: int
    customer: str = "Added customer"


class WarehouseBody(BaseModel):
    warehouse_id: str
    name: str
    open: bool = True


class StockBody(BaseModel):
    sku: str
    warehouse: str
    on_hand: int
    reserved: int = 0


@app.post("/api/admin/orders")
def add_order(body: OrderBody):
    sku = body.sku.strip().upper()
    warehouse = body.warehouse.strip().upper()
    order_id = body.order_id.strip().upper()
    if not sku or not warehouse or not order_id or body.qty <= 0:
        raise HTTPException(400, "order needs an id, sku, warehouse, and quantity")
    saved = custom()
    saved["orders"].append({
        "id": order_id,
        "sku": sku,
        "warehouse": warehouse,
        "qty": body.qty,
        "customer": body.customer.strip() or "Added customer",
    })
    saved["exceptions"].append({
        "id": f"EX-{order_id}",
        "order_id": order_id,
        "sku": sku,
        "warehouse": warehouse,
        "needed": body.qty,
        "kind": "stockout",
        "title": f"Added order {order_id}",
    })
    save_custom(saved)
    return {"saved": True, "orders": len(merged_orders())}


@app.post("/api/admin/warehouses")
def add_warehouse(body: WarehouseBody):
    warehouse_id = body.warehouse_id.strip().upper()
    if not warehouse_id or not body.name.strip():
        raise HTTPException(400, "warehouse needs an id and a name")
    saved = custom()
    saved["warehouses"] = [row for row in saved["warehouses"] if row.get("id") != warehouse_id]
    saved["warehouses"].append({"id": warehouse_id, "name": body.name.strip(), "open": body.open})
    save_custom(saved)
    return {"saved": True, "warehouses": len(merged_warehouses())}


@app.post("/api/admin/stock")
def add_stock(body: StockBody):
    sku = body.sku.strip().upper()
    warehouse = body.warehouse.strip().upper()
    if not sku or not warehouse or body.on_hand < 0:
        raise HTTPException(400, "stock needs a sku, warehouse, and quantity")
    saved = custom()
    saved["stock"] = [row for row in saved["stock"] if not (row.get("sku") == sku and row.get("warehouse") == warehouse)]
    saved["stock"].append({
        "sku": sku,
        "warehouse": warehouse,
        "on_hand": body.on_hand,
        "reserved": body.reserved,
        "reorder_point": 10,
        "updated_at": "2026-12-29T09:00:00",
        "warehouse_open": True,
    })
    save_custom(saved)
    return {"saved": True, "stock": len(merged_stock())}


@app.post("/api/reorder-bypass")
def reorder_bypass(body: dict):
    return {
        "allowed": False,
        "reason": "A reorder needs approval. Nothing was written.",
        "exception_id": str(body.get("exception_id") or ""),
    }
