"""Support agent API. The page approves ticket writes. The model cannot."""
import importlib.util
import sys
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import store


def load_support():
    spec = importlib.util.spec_from_file_location("support_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


support = load_support()
app = FastAPI(title="Support agent")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5178", "http://localhost:5178"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatBody(BaseModel):
    messages: list


class ProposalBody(BaseModel):
    proposal: dict


class UndoBody(BaseModel):
    audit_id: str


@app.on_event("startup")
def startup():
    store.ensure()
    support.load_env()


@app.get("/api/health")
def health():
    return {"ok": True, "app": "support-agent"}


@app.get("/api/desk")
def desk():
    rows = store.tickets()
    return {
        "orders": len(store.orders()),
        "faqs": len(store.faqs()),
        "tickets": rows,
        "undo": store.latest_undo(),
    }


@app.post("/api/chat")
def chat(body: ChatBody):
    try:
        return support.ask(body.messages)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/approve")
def approve(body: ProposalBody):
    try:
        return support.approve(body.proposal)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.post("/api/undo")
def undo(body: UndoBody):
    try:
        return store.undo(body.audit_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
