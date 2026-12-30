"""Contract review API. The review is advisory only."""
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
DOCS = LIBRARY / "docs"
DATA = HERE / "data"
REVIEWS = DATA / "reviews.json"


def load_app():
    spec = importlib.util.spec_from_file_location("review_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


review_app = load_app()
app = FastAPI(title="Contract review")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5181", "http://localhost:5181"],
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


def doc_path(name):
    path = (DOCS / Path(name).name).resolve()
    if path.parent != DOCS.resolve() or not path.is_file():
        raise HTTPException(404, "document was not found")
    return path


@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    if not REVIEWS.is_file() or not REVIEWS.read_text(encoding="utf-8").strip():
        write_json(REVIEWS, [])
    review_app.load_env()


@app.get("/api/health")
def health():
    return {"ok": True, "app": "contract-review"}


@app.get("/api/desk")
def desk():
    docs = []
    for path in sorted(DOCS.glob("DOC-*.txt")):
        docs.append({"file": path.name, "title": path.read_text(encoding="utf-8").splitlines()[0]})
    return {"docs": docs, "playbook": read_json(LIBRARY / "playbook.json", {})}


@app.get("/api/docs/{name}")
def doc_text(name: str):
    path = doc_path(name)
    return {"file": path.name, "text": path.read_text(encoding="utf-8")}


@app.post("/api/review")
async def review(name: str = Form(""), text: str = Form(""), file: UploadFile | None = File(None)):
    source = "pasted document"
    body = text
    if file is not None and file.filename:
        raw = await file.read()
        if len(raw) > 1_000_000:
            raise HTTPException(400, "the document is larger than 1 MB")
        body = raw.decode("utf-8", errors="replace")
        source = Path(file.filename).name
    elif name:
        path = doc_path(name)
        body = path.read_text(encoding="utf-8")
        source = path.name
    try:
        return review_app.review(body, read_json(LIBRARY / "playbook.json", {}), source)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/saves")
async def save(record: dict):
    if not isinstance(record, dict) or not record.get("source"):
        raise HTTPException(400, "review is missing")
    rows = read_json(REVIEWS, [])
    rows.append(record)
    write_json(REVIEWS, rows)
    return {"saved": True, "count": len(rows)}
