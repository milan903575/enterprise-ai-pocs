"""Text to SQL app. Model settings stay in this app."""
import importlib.util
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SETTINGS_PATH = DATA / "settings.json"
DEFAULTS = {"temperature": 0, "max_tokens": 400, "reasoning_effort": "low"}

def load_sql():
    spec = importlib.util.spec_from_file_location("sql_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

sql = load_sql()
app = FastAPI(title="Text to SQL")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5174", "http://localhost:5174"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class Question(BaseModel):
    question: str

class SettingsBody(BaseModel):
    temperature: float
    max_tokens: int
    reasoning_effort: str

def read_json(path, fallback):
    if not path.is_file():
        return fallback
    return json.loads(path.read_text(encoding="utf-8"))

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2), encoding="utf-8")

def check_settings(raw):
    temperature = float(raw["temperature"])
    max_tokens = int(raw["max_tokens"])
    reasoning = str(raw["reasoning_effort"])
    if not 0 <= temperature <= 2:
        raise ValueError("temperature must be from 0 to 2")
    if not 50 <= max_tokens <= 2000:
        raise ValueError("max tokens must be from 50 to 2000")
    if reasoning not in {"low", "medium", "high"}:
        raise ValueError("reasoning effort must be low, medium, or high")
    return {"temperature": temperature, "max_tokens": max_tokens, "reasoning_effort": reasoning}

def settings():
    saved = read_json(SETTINGS_PATH, {})
    merged = dict(DEFAULTS)
    merged.update({key: saved[key] for key in DEFAULTS if key in saved})
    return check_settings(merged)

def apply_settings(values):
    app.state.settings = values
    app.state.llm = sql.make_llm(values["temperature"], values["max_tokens"], values["reasoning_effort"])
    write_json(SETTINGS_PATH, values)

@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    sql.load_env()
    apply_settings(settings())

@app.get("/api/health")
def health():
    return {"ok": True, "app": "text-to-sql"}

@app.get("/api/admin")
def admin_state():
    return {"settings": app.state.settings}

@app.put("/api/admin/settings")
def save_settings(body: SettingsBody):
    try:
        values = check_settings(body.model_dump())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    apply_settings(values)
    return {"settings": values}

@app.get("/api/sql/tables")
def sql_tables():
    return {"tables": sql.table_list()}

@app.post("/api/sql")
def ask_sql(body: Question):
    try:
        return sql.ask(app.state.llm, body.question)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
