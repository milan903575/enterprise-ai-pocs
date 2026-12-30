"""Document extract. Page images go straight to the vision model."""
import importlib.util
import json
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
RECORDS_PATH = DATA / "records.json"


def load_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


app_lib = load_module("invoice_app", "app.py")
app = FastAPI(title="Document extract")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5177", "http://localhost:5177"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    if not RECORDS_PATH.is_file() or not RECORDS_PATH.read_text(encoding="utf-8").strip():
        RECORDS_PATH.write_text("[]\n", encoding="utf-8")


@app.get("/api/health")
def health():
    return {"ok": True}


def read_records():
    if not RECORDS_PATH.is_file():
        return []
    raw = RECORDS_PATH.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    loaded = json.loads(raw)
    if not isinstance(loaded, list):
        raise HTTPException(500, "records.json must be a list")
    return loaded


@app.post("/api/invoices")
async def add_invoice(file: UploadFile = File(...)):
    data = await file.read()
    if not data:
        raise HTTPException(400, "file is empty")
    try:
        saved = read_records()
    except json.JSONDecodeError:
        saved = []
    try:
        return app_lib.extract(file.filename or "invoice.pdf", data, saved)
    except ValueError as error:
        raise HTTPException(400, str(error)) from error
    except RuntimeError as error:
        raise HTTPException(500, str(error)) from error


@app.post("/api/saves")
async def save_extract(body: dict):
    if not body:
        raise HTTPException(400, "nothing to save")
    try:
        records = read_records()
    except json.JSONDecodeError as error:
        raise HTTPException(500, "records.json is not valid JSON") from error
    records.append(body)
    RECORDS_PATH.write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    return {"saved": True, "count": len(records), "file": "data/records.json"}
