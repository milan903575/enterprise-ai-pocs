"""UC08 visual inspection. The vision model describes a parcel photo. A person reviews the result."""
import base64
import io
import json
import os
import re
from pathlib import Path

from PIL import Image

VISION_MODEL = os.environ.get("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
DEFECTS = ("crush", "puncture", "tear", "open flap", "wet")
CONDITIONS = ("normal", "damaged", "ambiguous")
REVIEW_BELOW = 0.6
PROMPT = """You inspect one parcel photo. This is assistive triage only. Do not reject the parcel.
Return one JSON object and no other text:
{"condition":"normal|damaged|ambiguous","defects":["crush|puncture|tear|open flap|wet"],"evidence":"what is visible","code":"printed tracking or barcode text, or empty","confidence":0.0}
Use damaged only when a crush, hole, tear, open flap, or wet patch is clearly visible.
Use ambiguous when the photo is too unclear, or a mark is too small to be sure.
Use normal when the box looks closed and no defect is clearly visible.
confidence is from 0 to 1. Do not invent a code that is not printed."""


def load_env():
    if os.environ.get("GROQ_API_KEY", "").strip():
        return
    here = Path(__file__).resolve().parent
    for folder in (here, here.parent):
        path = folder / ".env"
        if not path.is_file():
            continue
        for raw in path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
        break
    if not os.environ.get("GROQ_API_KEY", "").strip():
        raise RuntimeError("GROQ_API_KEY is missing from ai-projects/.env")


def open_image(filename, data):
    suffix = Path(filename or "").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        raise ValueError("upload a JPG or PNG photo")
    if not data or len(data) > 12 * 1024 * 1024:
        raise ValueError("the photo is empty or larger than 12 MB")
    try:
        image = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception as exc:
        raise ValueError("that file is not a readable photo") from exc
    if min(image.size) < 80:
        raise ValueError("the photo is too small")
    return image


def poor_quality(image):
    """Dark or blurry photos are not clear enough for a defect call."""
    small = image.convert("L").resize((200, 200))
    pixels = small.load()
    total = 0
    count = 0
    brightness = 0
    for y in range(200):
        for x in range(200):
            brightness += pixels[x, y]
    brightness /= 40000
    for y in range(1, 199):
        for x in range(1, 199):
            value = 4 * pixels[x, y] - pixels[x - 1, y] - pixels[x + 1, y] - pixels[x, y - 1] - pixels[x, y + 1]
            total += value * value
            count += 1
    return brightness < 45 or (total / count) < 120


def image_bytes(image):
    copy = image.copy()
    copy.thumbnail((1600, 1600))
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def model_json(image):
    load_env()
    from groq import Groq
    content = [
        {"type": "text", "text": PROMPT},
        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{image_bytes(image)}"}},
    ]
    reply = Groq().chat.completions.create(
        model=VISION_MODEL,
        messages=[{"role": "user", "content": content}],
        temperature=0,
        max_completion_tokens=800,
    )
    text = re.sub(r"<think>.*?</think>", "", reply.choices[0].message.content or "", flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the vision model did not return JSON")
    return json.loads(text[start:end + 1])


def clean_code(value):
    return re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()


def review_reasons(record, expected_code, quality):
    reasons = []
    if quality == "poor":
        reasons.append("The photo is blurry or dark, so a person should look at it.")
    if record["condition"] == "ambiguous":
        reasons.append("The visible damage is unclear.")
    if record["confidence"] < REVIEW_BELOW:
        reasons.append("The model confidence is below 0.60.")
    expected = clean_code(expected_code)
    seen = clean_code(record["code"])
    if expected and seen and expected != seen:
        reasons.append(f"The printed code {record['code']} does not match the expected code.")
    if expected and not seen:
        reasons.append("The expected code was not readable in the photo.")
    return reasons


def inspect(filename, data, expected_code=""):
    image = open_image(filename, data)
    quality = "poor" if poor_quality(image) else "ok"
    try:
        payload = model_json(image)
    except Exception as exc:
        raise ValueError("the vision model did not return JSON") from exc
    condition = str(payload.get("condition") or "").strip().lower()
    if condition not in CONDITIONS:
        condition = "ambiguous"
    defects = []
    for item in payload.get("defects") or []:
        name = str(item).strip().lower()
        if name in DEFECTS and name not in defects:
            defects.append(name)
    try:
        confidence = float(payload.get("confidence") or 0)
    except (TypeError, ValueError):
        confidence = 0
    confidence = max(0, min(1, confidence))
    record = {
        "filename": Path(filename or "photo.jpg").name,
        "quality": quality,
        "condition": condition,
        "defects": defects,
        "evidence": re.sub(r"\s+", " ", str(payload.get("evidence") or "")).strip()[:500],
        "code": re.sub(r"\s+", " ", str(payload.get("code") or "")).strip()[:80],
        "confidence": round(confidence, 2),
        "model": VISION_MODEL,
    }
    reasons = review_reasons(record, expected_code, quality)
    record["review"] = bool(reasons)
    record["reasons"] = reasons
    return record
