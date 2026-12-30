"""Visual inspection API. The model cannot reject a parcel."""
import importlib.util
import json
import sys
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

PHOTOS = HERE / "photos"
IMAGES = PHOTOS / "images"
IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
DATA = HERE / "data"
RECORDS = DATA / "records.json"


def load_inspect():
    spec = importlib.util.spec_from_file_location("inspect_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


inspect_app = load_inspect()
app = FastAPI(title="Visual inspect")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5179", "http://localhost:5179"],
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


def sample_rows():
    rows = read_json(PHOTOS / "labels.json", [])
    known = {row.get("file") for row in rows}
    if IMAGES.is_dir():
        for path in sorted(IMAGES.iterdir()):
            if path.suffix.lower() in IMAGE_TYPES and path.name not in known:
                rows.append({"file": path.name, "label": "uploaded", "quality": "ok"})
    return rows


def sample_path(name):
    path = (IMAGES / Path(name).name).resolve()
    if path.parent != IMAGES.resolve() or not path.is_file():
        raise HTTPException(404, "sample photo was not found")
    return path


def save_upload(filename, data):
    """Keep the uploaded photo in photos/images. A name already in use gets a number."""
    name = Path(filename or "photo.jpg").name
    suffix = Path(name).suffix.lower()
    if suffix not in IMAGE_TYPES:
        raise ValueError("upload a JPG or PNG photo")
    stem = Path(name).stem or "photo"
    candidate = IMAGES / f"{stem}{suffix}"
    number = 2
    while candidate.exists():
        candidate = IMAGES / f"{stem}-{number}{suffix}"
        number += 1
    IMAGES.mkdir(parents=True, exist_ok=True)
    candidate.write_bytes(data)
    return candidate.name


@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    if not RECORDS.is_file() or not RECORDS.read_text(encoding="utf-8").strip():
        write_json(RECORDS, [])
    inspect_app.load_env()


@app.get("/api/health")
def health():
    return {"ok": True, "app": "visual-inspect"}


@app.get("/api/samples")
def samples():
    return {"samples": sample_rows(), "checklist": read_json(PHOTOS / "checklist.json", {})}


@app.get("/api/samples/{name}")
def sample_file(name: str):
    return FileResponse(sample_path(name))


@app.get("/api/queue")
def queue():
    rows = read_json(RECORDS, [])
    return {"records": rows, "review": [row for row in rows if row.get("review")]}


@app.post("/api/inspect")
async def inspect(file: UploadFile = File(...), expected_code: str = Form("")):
    data = await file.read()
    try:
        inspect_app.open_image(file.filename, data)
        saved = save_upload(file.filename, data)
        return inspect_app.inspect(saved, data, expected_code)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/inspect-sample")
async def inspect_sample(name: str = Form(...), expected_code: str = Form("")):
    path = sample_path(name)
    try:
        return inspect_app.inspect(path.name, path.read_bytes(), expected_code)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/saves")
async def save(record: dict):
    if not isinstance(record, dict) or not record.get("filename"):
        raise HTTPException(400, "inspection record is missing")
    rows = read_json(RECORDS, [])
    rows.append(record)
    write_json(RECORDS, rows)
    return {"saved": True, "count": len(rows)}
