"""Enterprise RAG app. PDFs and model settings stay in this app."""
import importlib.util
import json
import shutil
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
PDF_DIR = DATA / "pdfs"
LIBRARY_PATH = DATA / "library.json"
SETTINGS_PATH = DATA / "settings.json"
SAMPLES = HERE / "sample-pdfs"
SAMPLE_GROUPS = {
    "leave_policy.pdf": "employee",
    "it_password.pdf": "employee",
    "manager_bonus.pdf": "manager",
}
DEFAULTS = {
    "temperature": 0,
    "max_tokens": 400,
    "reasoning_effort": "low",
    "chunk_size": 700,
    "chunk_overlap": 80,
    "search_k": 6,
    "keep": 3,
}

def load_rag():
    spec = importlib.util.spec_from_file_location("rag_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

rag = load_rag()
app = FastAPI(title="Enterprise RAG")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class Question(BaseModel):
    question: str
    role: str = "employee"

class SettingsBody(BaseModel):
    temperature: float
    max_tokens: int
    reasoning_effort: str
    chunk_size: int
    chunk_overlap: int
    search_k: int
    keep: int

class GroupBody(BaseModel):
    name: str
    group: str

def read_json(path, fallback):
    if not path.is_file():
        return fallback
    return json.loads(path.read_text(encoding="utf-8"))

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")

def library():
    rows = read_json(LIBRARY_PATH, [])
    kept = []
    for row in rows:
        if (PDF_DIR / row["name"]).is_file() and row["group"] in {"employee", "manager"}:
            kept.append({"name": row["name"], "group": row["group"]})
    return kept

def save_library(rows):
    write_json(LIBRARY_PATH, rows)
    app.state.store = None

def check_settings(raw):
    temperature = float(raw["temperature"])
    max_tokens = int(raw["max_tokens"])
    chunk_size = int(raw["chunk_size"])
    chunk_overlap = int(raw["chunk_overlap"])
    search_k = int(raw["search_k"])
    keep = int(raw["keep"])
    reasoning = str(raw["reasoning_effort"])
    if not 0 <= temperature <= 2:
        raise ValueError("temperature must be from 0 to 2")
    if not 50 <= max_tokens <= 2000:
        raise ValueError("max tokens must be from 50 to 2000")
    if reasoning not in {"low", "medium", "high"}:
        raise ValueError("reasoning effort must be low, medium, or high")
    if not 100 <= chunk_size <= 2000:
        raise ValueError("chunk size must be from 100 to 2000")
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("overlap must be smaller than the chunk size")
    if not 1 <= search_k <= 20:
        raise ValueError("search count must be from 1 to 20")
    if not 1 <= keep <= search_k:
        raise ValueError("keep must be from 1 up to the search count")
    return {
        "temperature": temperature,
        "max_tokens": max_tokens,
        "reasoning_effort": reasoning,
        "chunk_size": chunk_size,
        "chunk_overlap": chunk_overlap,
        "search_k": search_k,
        "keep": keep,
    }

def settings():
    saved = read_json(SETTINGS_PATH, {})
    merged = dict(DEFAULTS)
    merged.update({key: saved[key] for key in DEFAULTS if key in saved})
    return check_settings(merged)

def apply_settings(values):
    app.state.settings = values
    app.state.llm = rag.make_llm(values["temperature"], values["max_tokens"], values["reasoning_effort"])
    app.state.store = None
    write_json(SETTINGS_PATH, values)

def seed_samples():
    if LIBRARY_PATH.is_file():
        return
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    rows = []
    for name, group in SAMPLE_GROUPS.items():
        source = SAMPLES / name
        if source.is_file():
            shutil.copyfile(source, PDF_DIR / name)
            rows.append({"name": name, "group": group})
    write_json(LIBRARY_PATH, rows)

def uploads_from_library():
    rows = library()
    if not rows:
        raise ValueError("upload PDFs in Admin first")
    return [(row["name"], (PDF_DIR / row["name"]).read_bytes(), row["group"]) for row in rows]

def store_for(values):
    signature = (values["chunk_size"], values["chunk_overlap"], tuple((row["name"], row["group"]) for row in library()))
    if app.state.store is not None and app.state.signature == signature:
        return app.state.store
    built = rag.build_store(app.state.embedder, uploads_from_library(), values["chunk_size"], values["chunk_overlap"])
    app.state.store = built
    app.state.signature = signature
    return built

@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    rag.load_env()
    seed_samples()
    apply_settings(settings())
    app.state.embedder = rag.LocalEmbedder()

@app.get("/api/health")
def health():
    return {"ok": True, "app": "enterprise-rag"}

@app.get("/api/admin")
def admin_state():
    return {"settings": app.state.settings, "files": library()}

@app.put("/api/admin/settings")
def save_settings(body: SettingsBody):
    try:
        values = check_settings(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    apply_settings(values)
    return {"settings": values}

@app.post("/api/admin/files")
async def add_file(file: UploadFile = File(...), group: str = Form(...)):
    name = Path(file.filename or "").name
    if not name.lower().endswith(".pdf"):
        raise HTTPException(400, "upload a PDF")
    if group not in {"employee", "manager"}:
        raise HTTPException(400, "group must be employee or manager")
    data = await file.read()
    if not data or len(data) > 8_000_000:
        raise HTTPException(400, "PDF must be under 8 MB")
    (PDF_DIR / name).write_bytes(data)
    rows = [row for row in library() if row["name"] != name]
    rows.append({"name": name, "group": group})
    save_library(rows)
    return {"files": library()}

@app.patch("/api/admin/files")
def retag_file(body: GroupBody):
    if body.group not in {"employee", "manager"}:
        raise HTTPException(400, "group must be employee or manager")
    rows = library()
    if not any(row["name"] == body.name for row in rows):
        raise HTTPException(404, "file not found")
    save_library([{**row, "group": body.group} if row["name"] == body.name else row for row in rows])
    return {"files": library()}

@app.delete("/api/admin/files")
def remove_file(name: str):
    safe = Path(name).name
    rows = [row for row in library() if row["name"] != safe]
    target = PDF_DIR / safe
    if target.is_file():
        target.unlink()
    save_library(rows)
    return {"files": library()}

@app.post("/api/rag")
def ask_rag(body: Question):
    try:
        values = app.state.settings
        store = store_for(values)
        return rag.ask(app.state.llm, store, body.question, body.role, values["search_k"], values["keep"])
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
