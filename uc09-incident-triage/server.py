"""Incident triage API. Changes are simulated and need approval."""
import importlib.util
import json
import sys
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

LIBRARY = HERE / "library"
DATA = HERE / "data"
CHANGES = DATA / "changes.json"


def load_app():
    spec = importlib.util.spec_from_file_location("triage_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


triage_app = load_app()
app = FastAPI(title="Incident triage")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5182", "http://localhost:5182"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Approval(BaseModel):
    incident_id: str
    action: str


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


def incident_by_id(incident_id):
    for row in read_json(LIBRARY / "incidents.json", []):
        if row.get("id") == incident_id:
            return row
    raise HTTPException(404, "incident was not found")


@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    if not CHANGES.is_file() or not CHANGES.read_text(encoding="utf-8").strip():
        write_json(CHANGES, [])
    triage_app.load_env()


@app.get("/api/health")
def health():
    return {"ok": True, "app": "incident-triage"}


@app.get("/api/desk")
def desk():
    return {
        "incidents": read_json(LIBRARY / "incidents.json", []),
        "runbooks": read_json(LIBRARY / "runbooks.json", []),
        "restricted": read_json(LIBRARY / "restricted.json", []),
        "changes": read_json(CHANGES, []),
    }


def run_triage(incident, pasted_logs=None):
    return triage_app.triage(
        incident,
        read_json(LIBRARY / "logs.json", []),
        read_json(LIBRARY / "metrics.json", []),
        read_json(LIBRARY / "topology.json", []),
        read_json(LIBRARY / "runbooks.json", []),
        read_json(LIBRARY / "restricted.json", []),
        pasted_logs,
    )


def pasted_incident(rows):
    return {
        "id": "PASTED",
        "title": "Pasted logs",
        "service": rows[0]["service"],
        "severity": "medium",
        "note": "",
    }


@app.post("/api/triage")
def triage(body: dict):
    pasted = str(body.get("logs") or "").strip()
    try:
        if pasted:
            rows = triage_app.parse_pasted_logs(pasted)
            return run_triage(pasted_incident(rows), rows)
        incident = incident_by_id(str(body.get("incident_id") or ""))
        return run_triage(incident)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/triage-upload")
async def triage_upload(file: UploadFile = File(...), logs: str = Form("")):
    raw = await file.read()
    if len(raw) > 20000:
        raise HTTPException(400, "the log file is larger than 20 KB")
    text = raw.decode("utf-8", errors="replace") or logs
    try:
        rows = triage_app.parse_pasted_logs(text)
        return run_triage(pasted_incident(rows), rows)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/approve")
def approve(body: Approval):
    restricted = read_json(LIBRARY / "restricted.json", [])
    if not triage_app.allowed_action(body.action, restricted):
        raise HTTPException(400, "that action is not allowed")
    if body.incident_id != "PASTED":
        incident_by_id(body.incident_id)
    rows = read_json(CHANGES, [])
    record = {"incident_id": body.incident_id, "action": body.action, "status": "simulated"}
    if record not in rows:
        rows.append(record)
        write_json(CHANGES, rows)
    return {"saved": True, "count": len(rows), "change": record}


@app.post("/api/refuse")
def refuse(body: dict):
    action = str(body.get("action") or "")
    restricted = read_json(LIBRARY / "restricted.json", [])
    if action in restricted or not triage_app.allowed_action(action, restricted):
        return {"allowed": False, "reason": "That action is restricted. Nothing was changed."}
    return {"allowed": True, "reason": "That action is a simulated proposal only."}
