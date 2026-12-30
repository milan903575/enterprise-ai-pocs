"""Proposal copilot API. A draft is not a binding quote."""
import importlib.util
import json
import sys
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

LIBRARY = HERE / "library"
RFPS = LIBRARY / "rfps"
DATA = HERE / "data"
DRAFTS = DATA / "drafts.json"


def load_app():
    spec = importlib.util.spec_from_file_location("proposal_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


proposal = load_app()
app = FastAPI(title="Proposal copilot")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5180", "http://localhost:5180"],
    allow_methods=["*"],
    allow_headers=["*"],
)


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


def rfp_path(name):
    path = (RFPS / Path(name).name).resolve()
    if path.parent != RFPS.resolve() or not path.is_file():
        raise HTTPException(404, "RFP was not found")
    return path


@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    if not DRAFTS.is_file() or not DRAFTS.read_text(encoding="utf-8").strip():
        write_json(DRAFTS, [])
    proposal.load_env()


@app.get("/api/health")
def health():
    return {"ok": True, "app": "proposal-copilot"}


@app.get("/api/desk")
def desk():
    rfps = []
    for path in sorted(RFPS.glob("RFP-*.txt")):
        rfps.append({"file": path.name, "title": path.read_text(encoding="utf-8").splitlines()[0]})
    return {
        "rfps": rfps,
        "capabilities": read_json(LIBRARY / "capabilities.json", []),
        "rate_card": read_json(LIBRARY / "rate_card.json", {}),
    }


@app.get("/api/rfps/{name}")
def rfp_text(name: str):
    path = rfp_path(name)
    return {"file": path.name, "text": path.read_text(encoding="utf-8")}


@app.post("/api/draft")
async def draft(name: str = Form(""), text: str = Form(""), file: UploadFile | None = File(None)):
    source = "pasted RFP"
    body = text
    if file is not None and file.filename:
        raw = await file.read()
        if len(raw) > 1_000_000:
            raise HTTPException(400, "the RFP file is larger than 1 MB")
        body = raw.decode("utf-8", errors="replace")
        source = Path(file.filename).name
    elif name:
        path = rfp_path(name)
        body = path.read_text(encoding="utf-8")
        source = path.name
    try:
        return proposal.build(
            body,
            read_json(LIBRARY / "capabilities.json", []),
            read_json(LIBRARY / "rate_card.json", {}),
            source,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/api/drafts")
def drafts():
    return {"drafts": read_json(DRAFTS, [])}


@app.post("/api/saves")
async def save(record: dict):
    if not isinstance(record, dict) or not record.get("source"):
        raise HTTPException(400, "draft is missing")
    rows = read_json(DRAFTS, [])
    rows.append(record)
    write_json(DRAFTS, rows)
    return {"saved": True, "count": len(rows)}
