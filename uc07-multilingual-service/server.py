"""Multilingual app. FAQs and model settings stay in this app."""
import importlib.util
import json
import re
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SETTINGS_PATH = DATA / "settings.json"
FAQ_PATH = DATA / "faqs.json"
DEFAULTS = {"temperature": 0, "max_tokens": 400, "reasoning_effort": "low"}

def load_lang():
    spec = importlib.util.spec_from_file_location("lang_app", HERE / "app.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

lang = load_lang()
app = FastAPI(title="Multilingual")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5175", "http://localhost:5175"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class Question(BaseModel):
    question: str
    language: str = "en"

class SettingsBody(BaseModel):
    temperature: float
    max_tokens: int
    reasoning_effort: str

class FaqBody(BaseModel):
    id: str
    language: str
    question: str
    answer: str

def read_json(path, fallback):
    if not path.is_file():
        return fallback
    return json.loads(path.read_text(encoding="utf-8"))

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")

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
    app.state.llm = lang.make_llm(values["temperature"], values["max_tokens"], values["reasoning_effort"])
    write_json(SETTINGS_PATH, values)

def default_faqs():
    return [
        {
            "id": "returns-window",
            "question": {
                "en": "What is your return window?",
                "hi": "वापसी की अवधि क्या है?",
                "kn": "ಹಿಂತಿರುಗಿಸುವ ಅವಧಿ ಎಷ್ಟು?",
                "ta": "திரும்பப் பெறும் காலம் எவ்வளவு?",
                "te": "రిటర్న్ గడువు ఎంత?",
                "ml": "റിട്ടേൺ കാലാവധി എത്ര?",
            },
            "answer": {
                "en": "The return window is 7 days. Bring the receipt.",
                "hi": "वापसी की अवधि 7 दिन है। रसीद साथ रखें।",
                "kn": "ಹಿಂತಿರುಗಿಸುವ ಅವಧಿ 7 ದಿನ. ರಶೀದಿ ತನ್ನಿರಿ.",
                "ta": "திரும்பப் பெறும் காலம் 7 நாட்கள். ரசீதைக் கொண்டு வாருங்கள்.",
                "te": "రిటర్న్ గడువు 7 రోజులు. రసీదు తీసుకురండి.",
                "ml": "റിട്ടേൺ കാലാവധി 7 ദിവസം. രസീത് കൊണ്ടുവരിക.",
            },
        },
        {
            "id": "counter-hours",
            "question": {
                "en": "When is the token counter open?",
                "hi": "टोकन काउंटर कब खुला है?",
                "kn": "ಟೋಕನ್ ಕೌಂಟರ್ ಯಾವಾಗ ತೆರೆದಿರುತ್ತದೆ?",
                "ta": "டோக்கன் கவுண்டர் எப்போது திறந்திருக்கும்?",
                "te": "టోకెన్ కౌంటర్ ఎప్పుడు తెరిచి ఉంటుంది?",
                "ml": "ടോക്കൺ കൗണ്ടർ എപ്പോൾ തുറന്നിരിക്കും?",
            },
            "answer": {
                "en": "The token counter is open from 9:00 to 17:00 on weekdays.",
                "hi": "टोकन काउंटर सोमवार से शुक्रवार 9:00 से 17:00 तक खुला है।",
                "kn": "ಟೋಕನ್ ಕೌಂಟರ್ ಸೋಮವಾರದಿಂದ ಶುಕ್ರವಾರ 9:00 ರಿಂದ 17:00 ರವರೆಗೆ ತೆರೆದಿರುತ್ತದೆ.",
                "ta": "டோக்கன் கவுண்டர் வார நாட்களில் 9:00 முதல் 17:00 வரை திறந்திருக்கும்.",
                "te": "టోకెన్ కౌంటర్ వారపు రోజుల్లో 9:00 నుండి 17:00 వరకు తెరిచి ఉంటుంది.",
                "ml": "ടോക്കൺ കൗണ്ടർ പ്രവൃത്തി ദിവസങ്ങളിൽ 9:00 മുതൽ 17:00 വരെ തുറന്നിരിക്കും.",
            },
        },
        {
            "id": "late-checkout",
            "question": {
                "en": "Until when is late checkout?",
                "hi": "लेट चेकआउट कब तक है?",
                "kn": "ತಡವಾದ ಚೆಕ್‌ಔಟ್ ಯಾವಾಗದವರೆಗೆ?",
                "ta": "தாமத செக்அவுட் எதுவரை?",
                "te": "లేట్ చెక్ అవుట్ ఎప్పటి వరకు?",
                "ml": "ലേറ്റ് ചെക്കൗട്ട് എത്ര വരെ?",
            },
            "answer": {
                "en": "Late checkout is until 13:00.",
                "hi": "लेट चेकआउट 13:00 बजे तक है।",
                "kn": "ತಡವಾದ ಚೆಕ್‌ಔಟ್ 13:00 ರವರೆಗೆ.",
                "ta": "தாமத செக்அவுட் 13:00 வரை.",
                "te": "లేట్ చెక్ అవుట్ 13:00 వరకు.",
                "ml": "ലേറ്റ് ചെക്കൗട്ട് 13:00 വരെ.",
            },
        },
    ]

def faqs():
    rows = read_json(FAQ_PATH, None)
    if not isinstance(rows, list):
        rows = default_faqs()
        write_json(FAQ_PATH, rows)
    return rows

def save_faqs(rows):
    write_json(FAQ_PATH, rows)

def seed_faqs():
    if FAQ_PATH.is_file():
        return
    write_json(FAQ_PATH, default_faqs())

@app.on_event("startup")
def startup():
    DATA.mkdir(parents=True, exist_ok=True)
    lang.load_env()
    seed_faqs()
    apply_settings(settings())

@app.get("/api/health")
def health():
    return {"ok": True, "app": "multilingual"}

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

@app.get("/api/faqs")
def list_faqs():
    return {"faqs": faqs(), "languages": list(lang.LANGS)}

@app.post("/api/admin/faqs")
def add_faq(body: FaqBody):
    faq_id = body.id.strip().lower()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", faq_id):
        raise HTTPException(400, "id uses small letters, numbers, and hyphens")
    if body.language not in lang.LANGS:
        raise HTTPException(400, "language is not one of en, hi, kn, ta, te, ml")
    question = body.question.strip()
    answer = body.answer.strip()
    if not question or not answer:
        raise HTTPException(400, "question and answer are required")
    rows = faqs()
    found = next((row for row in rows if row["id"] == faq_id), None)
    if found is None:
        found = {"id": faq_id, "question": {}, "answer": {}}
        rows.append(found)
    found.setdefault("question", {})[body.language] = question
    found.setdefault("answer", {})[body.language] = answer
    save_faqs(rows)
    return {"faqs": rows}

@app.delete("/api/admin/faqs")
def remove_faq(faq_id: str):
    rows = [row for row in faqs() if row["id"] != faq_id]
    save_faqs(rows)
    return {"faqs": rows}

@app.post("/api/language")
def ask_language(body: Question):
    try:
        return lang.ask(app.state.llm, body.question, faqs(), body.language)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.post("/api/language/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    data = await file.read()
    try:
        return lang.transcribe(file.filename, data)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
