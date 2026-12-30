"""JSON files for orders, FAQs, tickets, and the audit log."""
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import seed

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
ORDERS_PATH = DATA / "orders.json"
FAQS_PATH = DATA / "faqs.json"
TICKETS_PATH = DATA / "tickets.json"
AUDIT_PATH = DATA / "audit.json"
LOCK = threading.Lock()
STATUSES = ("open", "pending", "resolved")


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_list(path):
    if not path.is_file():
        return []
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    return json.loads(raw)


def write_list(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")


def ensure():
    DATA.mkdir(parents=True, exist_ok=True)
    if not ORDERS_PATH.is_file():
        write_list(ORDERS_PATH, seed.orders())
    if not FAQS_PATH.is_file():
        write_list(FAQS_PATH, seed.faqs())
    if not TICKETS_PATH.is_file():
        write_list(TICKETS_PATH, seed.tickets())
    if not AUDIT_PATH.is_file() or not AUDIT_PATH.read_text(encoding="utf-8").strip():
        write_list(AUDIT_PATH, [])


def orders():
    ensure()
    return read_list(ORDERS_PATH)


def faqs():
    ensure()
    return read_list(FAQS_PATH)


def tickets():
    ensure()
    return read_list(TICKETS_PATH)


def audit():
    ensure()
    return read_list(AUDIT_PATH)


def next_id(rows, key, prefix):
    highest = 0
    for row in rows:
        tail = str(row.get(key, "")).split("-")[-1]
        if tail.isdigit():
            highest = max(highest, int(tail))
    return f"{prefix}-{highest + 1:04d}"


def add_audit(kind, summary, key="", before=None, after=None):
    with LOCK:
        rows = audit()
        entry = {
            "id": next_id(rows, "id", "A"),
            "at": now(),
            "kind": kind,
            "summary": summary,
            "key": key,
            "before": before,
            "after": after,
            "undone": False,
        }
        rows.append(entry)
        write_list(AUDIT_PATH, rows)
        return entry


def saved_ticket(key):
    for entry in reversed(audit()):
        if entry.get("kind") == "approved" and entry.get("key") == key and not entry.get("undone"):
            return entry.get("after")
    return None


def save_proposal(proposal):
    """Write one approved proposal. The same key a second time does not write again."""
    action = proposal["action"]
    fields = proposal["fields"]
    key = proposal["key"]
    with LOCK:
        already = None
        for entry in reversed(read_list(AUDIT_PATH)):
            if entry.get("kind") == "approved" and entry.get("key") == key and not entry.get("undone"):
                already = entry
                break
        if already:
            return {"saved": False, "message": "This change was already saved.", "ticket": already.get("after")}
        rows = read_list(TICKETS_PATH)
        if action == "create":
            ticket = dict(fields)
            ticket["ticket_id"] = next_id(rows, "ticket_id", "T")
            before = None
            rows.append(ticket)
            summary = f"Approved new ticket {ticket['ticket_id']}"
        else:
            found = next((row for row in rows if row["ticket_id"] == fields["ticket_id"]), None)
            if found is None:
                raise ValueError(f"ticket {fields['ticket_id']} was not found")
            before = dict(found)
            found["status"] = fields["status"]
            found["note"] = fields["note"]
            ticket = dict(found)
            summary = f"Approved update {ticket['ticket_id']} to {ticket['status']}"
        write_list(TICKETS_PATH, rows)
        entry = {
            "id": next_id(read_list(AUDIT_PATH), "id", "A"),
            "at": now(),
            "kind": "approved",
            "summary": summary,
            "key": key,
            "before": before,
            "after": ticket,
            "undone": False,
        }
        audit_rows = read_list(AUDIT_PATH)
        audit_rows.append(entry)
        write_list(AUDIT_PATH, audit_rows)
        return {"saved": True, "message": summary, "ticket": ticket, "audit_id": entry["id"]}


def latest_undo():
    for entry in reversed(audit()):
        if entry.get("kind") == "approved" and not entry.get("undone"):
            return {"id": entry["id"], "summary": entry["summary"]}
    return None


def undo(audit_id):
    with LOCK:
        rows = read_list(AUDIT_PATH)
        entry = next((row for row in rows if row.get("id") == audit_id), None)
        if entry is None or entry.get("kind") != "approved":
            raise ValueError("that approval cannot be undone")
        if entry.get("undone"):
            raise ValueError("that approval was already undone")
        tickets_now = read_list(TICKETS_PATH)
        after = entry.get("after") or {}
        current = next((row for row in tickets_now if row["ticket_id"] == after.get("ticket_id")), None)
        if current != after:
            raise ValueError("the ticket changed again, so this undo was stopped")
        if entry.get("before") is None:
            tickets_now = [row for row in tickets_now if row["ticket_id"] != after["ticket_id"]]
            summary = f"Undid new ticket {after['ticket_id']}"
        else:
            for index, row in enumerate(tickets_now):
                if row["ticket_id"] == after["ticket_id"]:
                    tickets_now[index] = entry["before"]
            summary = f"Restored {after['ticket_id']}"
        entry["undone"] = True
        write_list(TICKETS_PATH, tickets_now)
        undo_entry = {
            "id": next_id(rows, "id", "A"),
            "at": now(),
            "kind": "undo",
            "summary": summary,
            "key": entry.get("key", ""),
            "before": after,
            "after": entry.get("before"),
            "undone": False,
        }
        rows.append(undo_entry)
        write_list(AUDIT_PATH, rows)
        return {"message": summary, "ticket": entry.get("before")}
