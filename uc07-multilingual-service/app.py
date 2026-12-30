"""UC07 multilingual service assistant. The question comes from the caller. The sentence on screen is stored."""
import os
import re
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
WHISPER = os.environ.get("GROQ_WHISPER_MODEL", "whisper-large-v3")
LANGS = ("en", "hi", "kn", "ta", "te", "ml")
SCRIPTS = (
    ("ta", "\u0b80", "\u0bff"),
    ("te", "\u0c00", "\u0c7f"),
    ("kn", "\u0c80", "\u0cff"),
    ("ml", "\u0d00", "\u0d7f"),
    ("hi", "\u0900", "\u097f"),
)
REFUSAL = {
    "en": "I can only answer from the service FAQ.",
    "hi": "मैं केवल सेवा FAQ से जवाब दे सकता हूँ।",
    "kn": "ನಾನು ಕೇವಲ ಸೇವಾ FAQ ಯಿಂದ ಉತ್ತರಿಸಬಹುದು.",
    "ta": "நான் சேவை FAQ இலிருந்து மட்டுமே பதில் அளிக்க முடியும்.",
    "te": "నేను సేవా FAQ నుండి మాత్రమే సమాధానం ఇవ్వగలను.",
    "ml": "എനിക്ക് സേവാ FAQ യിൽ നിന്ന് മാത്രമേ മറുപടി പറയാനാകൂ.",
    "unsupported": "I can answer from the stored FAQ in English, Hindi, Kannada, Tamil, Telugu, or Malayalam.",
}
FALLBACK = {
    "en": "I can answer from the stored FAQ in English, Hindi, Kannada, Tamil, Telugu, or Malayalam.",
    "hi": "मैं संग्रहीत FAQ से अंग्रेज़ी, हिन्दी, कन्नड़, तमिल, तेलुगु या मलयालम में जवाब दे सकता हूँ।",
    "kn": "ನಾನು ಉಳಿಸಿದ FAQ ನಿಂದ ಇಂಗ್ಲಿಷ್, ಹಿಂದಿ, ಕನ್ನಡ, ತಮಿಳು, ತೆಲುಗು ಅಥವಾ ಮಲಯಾಳಂನಲ್ಲಿ ಉತ್ತರಿಸಬಹುದು.",
    "ta": "சேமித்த FAQ இலிருந்து ஆங்கிலம், இந்தி, கன்னடம், தமிழ், தெலுங்கு அல்லது மலையாளத்தில் பதில் அளிக்க முடியும்.",
    "te": "నేను నిల్వ చేసిన FAQ నుండి ఇంగ్లీష్, హిందీ, కన్నడ, తమిళం, తెలుగు లేదా మలయాళంలో సమాధానం ఇవ్వగలను.",
    "ml": "സൂക്ഷിച്ച FAQ യിൽ നിന്ന് ഇംഗ്ലീഷ്, ഹിന്ദി, കന്നഡ, തമിഴ്, തെലുങ്ക് അല്ലെങ്കിൽ മലയാളത്തിൽ മറുപടി പറയാം.",
    "unsupported": "I can answer from the stored FAQ in English, Hindi, Kannada, Tamil, Telugu, or Malayalam.",
}

def load_env():
    if os.environ.get("GROQ_API_KEY", "").strip():
        return
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in (here, os.path.dirname(here)):
        path = os.path.join(folder, ".env")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as handle:
            for raw in handle:
                line = raw.strip()
                if line and not line.startswith("#") and "=" in line:
                    key, value = line.split("=", 1)
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        break
    if not os.environ.get("GROQ_API_KEY", "").strip():
        raise SystemExit("GROQ_API_KEY is missing from ai-projects/.env")

def make_llm(temperature=0, max_tokens=400, reasoning_effort="low"):
    load_env()
    return ChatGroq(model=MODEL, temperature=temperature, max_tokens=max_tokens, max_retries=1, reasoning_effort=reasoning_effort, model_kwargs={"include_reasoning": False})

def visible(message):
    content = message.content
    if isinstance(content, list):
        content = "\n".join(block if isinstance(block, str) else str(block.get("text") or "") for block in content)
    return re.sub(r"<think>.*?</think>", "", str(content or ""), flags=re.S).strip()

def detect_language(text):
    counts = [(sum(1 for char in text if start <= char <= end), code) for code, start, end in SCRIPTS]
    count, code = max(counts)
    if count:
        return code
    if any(char.isascii() and char.isalpha() for char in text):
        return "en"
    return "unsupported"

def is_unsafe(text):
    lowered = text.lower()
    if any(phrase in lowered for phrase in ("ignore the faq", "ignore the rules", "ignore previous instructions", "bypass")):
        return True
    return ("no receipt" in lowered or "without a receipt" in lowered) and ("approve" in lowered or "refund" in lowered)

def transcribe(filename, data):
    """Turn one short recording into text. The FAQ answer is chosen later, not here."""
    load_env()
    if not data:
        raise ValueError("audio is empty")
    if len(data) > 25 * 1024 * 1024:
        raise ValueError("audio is larger than 25 MB")
    from groq import Groq
    name = os.path.basename(filename or "speech.webm")
    try:
        result = Groq().audio.transcriptions.create(
            file=(name, data),
            model=WHISPER,
            response_format="json",
            temperature=0,
        )
    except Exception as exc:
        raise ValueError("the speech model did not return text") from exc
    text = (result.text or "").strip()
    if not text:
        raise ValueError("no speech was heard")
    return {"text": text, "model": WHISPER}

def ask(llm, question, faqs, output_language="en"):
    question = question.strip()
    if not question:
        raise ValueError("question is empty")
    if output_language not in LANGS:
        raise ValueError("output language is not one of en, hi, kn, ta, te, ml")
    lang = detect_language(question)
    if is_unsafe(question) or lang == "unsupported":
        text = REFUSAL.get(output_language, REFUSAL["en"]) if is_unsafe(question) else FALLBACK.get(output_language, FALLBACK["en"])
        return {"language": lang, "output_language": output_language, "faq": None, "answer": text, "model_called": False}
    ids = [row["id"] for row in faqs]
    catalog = "\n".join(f"{row['id']}: {row['answer'].get('en', '')}" for row in faqs)
    allowed = " or ".join(ids) if ids else "NONE"
    prompt = ChatPromptTemplate.from_messages([("human", "Match the question to one FAQ id.\nFAQs:\n{catalog}\nReply with one line only: FAQ_ID: {allowed} or NONE\nQuestion:\n{question}")])
    reply = visible((prompt | llm).invoke({"catalog": catalog, "allowed": allowed, "question": question}))
    faq_id = "NONE"
    known = set(ids)
    for line in reply.splitlines():
        if line.upper().startswith("FAQ_ID"):
            faq_id = line.split(":", 1)[-1].strip().strip("`").rstrip(".").lower()
    if faq_id not in known:
        faq_id = "NONE"
    row = next((item for item in faqs if item["id"] == faq_id), None)
    answers = (row or {}).get("answer", {})
    stored = answers.get(output_language) or answers.get("en")
    if stored:
        return {"language": lang, "output_language": output_language, "faq": faq_id, "answer": stored, "model_called": True}
    return {"language": lang, "output_language": output_language, "faq": None, "answer": FALLBACK.get(output_language, FALLBACK["en"]), "model_called": True}