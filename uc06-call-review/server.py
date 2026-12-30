"""Call review API. Sample calls stay in the calls folder."""
import importlib.util
import json
import sys
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

CALLS = HERE / "calls"
UPLOADS = CALLS / "uploads"
LIBRARY = HERE / "library"
DATA = HERE / "data"
REVIEWS = DATA / "reviews.json"


def load_app():
    spec = importlib.util.spec_from_file_location("call_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


call_app = load_app()
app = FastAPI(title="Call review")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5184", "http://localhost:5184"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ReviewBody(BaseModel):
    call_id: str


class SaveBody(BaseModel):
    call_id: str
    title: str | None = None
    summary: str
    disposition: str
    transcript: list | None = None
    actions: list | None = None
    qa_flags: list | None = None
    duration: float | None = None
    saved_as: str | None = None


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


def list_calls():
    rows = []
    for path in sorted(CALLS.iterdir()):
        if path.is_file() and call_app.allowed_audio(path.name) and path.stem.startswith("CALL-"):
            rows.append({"id": path.stem, "title": path.stem, "file": path.name})
    return rows


def call_by_id(call_id):
    for row in list_calls():
        if row.get("id") == call_id:
            return row
    raise HTTPException(404, "call was not found")


def save_review(result):
    rows = read_json(REVIEWS, [])
    transcript = []
    for item in result.get("transcript") or []:
        transcript.append({
            "start": item.get("start"),
            "end": item.get("end"),
            "speaker": call_app.clean_text(item.get("speaker"), 24),
            "text": call_app.redact(call_app.clean_text(item.get("text"), 300)),
        })
    record = {
        "call_id": result.get("call_id"),
        "title": call_app.clean_text(result.get("title"), 80),
        "summary": call_app.redact(result.get("summary")),
        "disposition": result.get("disposition"),
        "duration": result.get("duration"),
        "transcript": transcript,
        "actions": [call_app.redact(call_app.clean_text(item, 160)) for item in (result.get("actions") or [])],
        "qa_flags": [call_app.redact(call_app.clean_text(item, 160)) for item in (result.get("qa_flags") or [])],
    }
    if result.get("saved_as"):
        record["saved_as"] = result.get("saved_as")
    rows.append(record)
    write_json(REVIEWS, rows)
    return rows


@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    UPLOADS.mkdir(parents=True, exist_ok=True)
    if not REVIEWS.is_file() or not REVIEWS.read_text(encoding="utf-8").strip():
        write_json(REVIEWS, [])
    call_app.load_env()


@app.get("/api/health")
def health():
    return {"ok": True, "app": "call-review"}


@app.get("/api/desk")
def desk():
    return {
        "calls": list_calls(),
        "policy": read_json(LIBRARY / "policy.json", {}),
        "reviews": read_json(REVIEWS, []),
    }


@app.post("/api/review")
def review(body: ReviewBody):
    row = call_by_id(body.call_id)
    path = CALLS / row["file"]
    if not path.is_file():
        raise HTTPException(404, "call audio was not found")
    try:
        result = call_app.review_call(row["id"], row["title"], path.name, path.read_bytes())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    result["reviews"] = save_review(result)
    return result


@app.post("/api/review-upload")
async def review_upload(file: UploadFile = File(...)):
    if not call_app.allowed_audio(file.filename):
        raise HTTPException(400, "upload a wav, mp3, webm, m4a, or ogg file")
    raw = await file.read()
    safe = "".join(ch for ch in Path(file.filename or "upload.wav").name if ch.isalnum() or ch in ".-_") or "upload.wav"
    dest = UPLOADS / safe
    if dest.exists():
        dest = UPLOADS / f"{dest.stem}-2{dest.suffix}"
    dest.write_bytes(raw)
    try:
        result = call_app.review_call("UPLOAD", safe, dest.name, raw)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    result["saved_as"] = f"calls/uploads/{dest.name}"
    result["reviews"] = save_review(result)
    return result


@app.post("/api/saves")
def save(body: SaveBody):
    rows = save_review(body.model_dump())
    return {"saved": True, "count": len(rows), "reviews": rows}
