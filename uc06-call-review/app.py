"""UC06 call review. Whisper transcribes a finished recording. PII is masked before review."""
import json
import os
import re
from pathlib import Path

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
WHISPER = os.environ.get("GROQ_WHISPER_MODEL", "whisper-large-v3")
HERE = Path(__file__).resolve().parent
DISPOSITIONS = ("resolved", "follow_up", "escalate", "callback")
PHONE = re.compile(r"\b(?:\+?\d[\d\-\s]{5,}\d)\b")
EMAIL = re.compile(r"\b[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}\b", flags=re.I)
SPOKEN_EMAIL = re.compile(r"\b[A-Z0-9._%+\-]+\s+at\s+[A-Z0-9.\-]+(?:\.[A-Z]{2,}|\s+dot\s+[A-Z]{2,})\b", flags=re.I)
ACCOUNT = re.compile(r"\bACCT[-\s]?\d+\b", flags=re.I)
PROMPT = """You review one finished recording.
Return one compact JSON object on one line and no other text:
{"call_kind":"support","speakers":["System"],"summary":"short summary","disposition":"resolved","actions":["one action"],"qa_flags":["one flag"]}
First read every transcript segment. Then decide what kind of call it is. Then label each speaker, in order.
call_kind is support when one person is helping a caller. call_kind is conference for any other call with more than one person, such as a meeting, panel, or group discussion.
Use System for a recorded announcement. Examples: "this call is now being recorded", "your call may be recorded", a hold message, or a menu prompt. Never label that announcement as a person.
On a support call, the person helping is Agent. One caller is Customer. If more than one caller speaks, you must use Customer 1, Customer 2, and Customer 3. Do not label two different callers as Customer. A greeting such as "how may I help you" is Agent.
On a conference, use each person's name when the transcript shows it, such as Tom or Sameer. If a name is not known, use Speaker 1, Speaker 2, and Speaker 3. Do not force Agent and Customer onto a meeting.
Keep the same label for the same person for the whole call. speakers must contain exactly one label for every segment, in the same order. Count the segments and match that count.
A conference is not limited to a fixed set of phrases.
disposition must be one of resolved, follow_up, escalate, callback.
Use only the masked transcript. Do not restore a phone number, email, or account number.
This is a review aid. A person checks the result."""
SPEAKERS = ("System", "Agent", "Customer", "Customer 1", "Customer 2", "Customer 3", "Speaker 1", "Speaker 2", "Speaker 3")
NAME_RE = re.compile(r"^[A-Za-z][A-Za-z .'-]{0,24}$")
SYSTEM_RE = re.compile(
    r"call.{0,40}recorded|recorded.{0,40}call|please hold|your call is important|press \d|for quality(?: and training)?|automated (?:message|system)|this is (?:a |an )?(?:recording|recorded)",
    flags=re.I,
)


def load_env():
    for folder in (HERE, HERE.parent):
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


def clean_text(value, limit):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def redact(text):
    value = str(text or "")
    value = EMAIL.sub("[email]", value)
    value = SPOKEN_EMAIL.sub("[email]", value)
    value = ACCOUNT.sub("[account]", value)
    value = PHONE.sub("[phone]", value)
    return value


def parse_json(text):
    raw = re.sub(r"<think>.*?</think>", "", str(text or ""), flags=re.S)
    start, end = raw.find("{"), raw.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the model did not return JSON")
    return json.loads(raw[start:end + 1])


def transcribe(filename, data):
    load_env()
    if not data:
        raise ValueError("audio is empty")
    if len(data) > 25 * 1024 * 1024:
        raise ValueError("audio is larger than 25 MB")
    from groq import Groq
    name = os.path.basename(filename or "call.wav")
    try:
        result = Groq().audio.transcriptions.create(
            file=(name, data),
            model=WHISPER,
            response_format="verbose_json",
            temperature=0,
        )
    except Exception as exc:
        raise ValueError("the speech model did not return text") from exc
    payload = result.model_dump() if hasattr(result, "model_dump") else dict(result)
    segments = []
    for row in payload.get("segments") or []:
        text = redact(clean_text(row.get("text"), 300))
        if not text:
            continue
        segments.append({
            "start": round(float(row.get("start") or 0), 2),
            "end": round(float(row.get("end") or 0), 2),
            "text": text,
            "speaker": "Speaker",
        })
    if not segments:
        text = redact(clean_text(payload.get("text"), 1000))
        if not text:
            raise ValueError("no speech was heard")
        segments = [{"start": 0, "end": round(float(payload.get("duration") or 0), 2), "text": text, "speaker": "Speaker"}]
    return {
        "text": redact(clean_text(payload.get("text"), 2000)),
        "duration": round(float(payload.get("duration") or 0), 2),
        "segments": segments,
        "whisper": WHISPER,
    }


def is_system(text):
    return bool(SYSTEM_RE.search(str(text or "")))


AGENT_RE = re.compile(
    r"how may i help|how can i help|thank you for calling|thanks for calling|what can i do for you",
    flags=re.I,
)


def is_agent_line(text):
    lowered = str(text or "").lower()
    return bool(AGENT_RE.search(lowered)) or lowered.startswith("northline")


def valid_speaker(label):
    return label in SPEAKERS or bool(NAME_RE.match(label or ""))


def looks_like_meeting(text):
    lowered = str(text or "").lower()
    intros = len(re.findall(r"my name is|this is [a-z]+|hello everyone", lowered))
    support = bool(re.search(r"how may i help|how can i help|thank you for calling", lowered))
    return intros >= 2 and not support


def clean_speaker(value):
    label = clean_text(value, 24)
    return label if valid_speaker(label) else ""


REQUEST_RE = re.compile(r"\b(i need|i want|i also want|please change|please send)\b", flags=re.I)


def split_support_callers(segments, speakers):
    fixed = ["Customer" if str(item).startswith("Customer") else item for item in speakers]
    request_pair = any(
        fixed[index] == "Customer"
        and fixed[index - 1] == "Customer"
        and REQUEST_RE.search(segments[index]["text"])
        and REQUEST_RE.search(segments[index - 1]["text"])
        for index in range(1, len(fixed))
    )
    if not request_pair:
        return fixed
    for index, row in enumerate(segments):
        if index == 0 or fixed[index] != "Agent" or is_agent_line(row["text"]):
            continue
        if fixed[index - 1] == "Customer" and not row["text"].lower().startswith(("i can", "the delivery", "thank you")):
            fixed[index] = "Customer"
    numbered = []
    current = 1
    previous_customer = False
    for speaker in fixed:
        if speaker == "Customer":
            if previous_customer:
                current = 2 if current == 1 else 1
            numbered.append(f"Customer {current}")
            previous_customer = True
        else:
            numbered.append(speaker)
            previous_customer = False
            current = 1
    return numbered


def fallback_speakers(segments):
    speakers = []
    for row in segments:
        speakers.append("System" if is_system(row["text"]) else "Speaker 1")
    return speakers


def model_review(segments):
    load_env()
    from groq import Groq
    reply = Groq().chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": json.dumps({"segment_count": len(segments), "segments": [{"start": row["start"], "text": row["text"]} for row in segments]})},
        ],
        temperature=0,
        max_completion_tokens=6000,
        reasoning_effort="low",
    )
    return parse_json(reply.choices[0].message.content)


def review_call(call_id, title, filename, data, use_model=True):
    heard = transcribe(filename, data)
    review = []
    speakers = []
    summary = ""
    disposition = "follow_up"
    actions = []
    qa_flags = []
    call_kind = "support"
    if use_model:
        try:
            payload = model_review(heard["segments"])
            speakers = [clean_speaker(item) for item in (payload.get("speakers") or [])]
            summary = redact(clean_text(payload.get("summary"), 400))
            disposition = clean_text(payload.get("disposition"), 20)
            actions = [redact(clean_text(item, 160)) for item in (payload.get("actions") or []) if clean_text(item, 160)][:4]
            qa_flags = [redact(clean_text(item, 160)) for item in (payload.get("qa_flags") or []) if clean_text(item, 160)][:4]
            call_kind = clean_text(payload.get("call_kind"), 20)
        except Exception:
            review.append("The model did not return a review. The masked transcript is still shown.")
    for _ in range(3):
        if len(speakers) == len(heard["segments"]) and all(speakers):
            break
        try:
            payload = model_review(heard["segments"])
            speakers = [clean_speaker(item) for item in (payload.get("speakers") or [])]
            if not summary:
                summary = redact(clean_text(payload.get("summary"), 400))
            call_kind = clean_text(payload.get("call_kind"), 20) or call_kind
        except Exception:
            speakers = []
    if len(speakers) != len(heard["segments"]) or any(not item for item in speakers):
        speakers = fallback_speakers(heard["segments"])
        review.append("Speaker labels need a person to check them.")
    if looks_like_meeting(heard["text"]) and set(speakers) <= {"System", "Agent", "Customer", "Customer 1", "Customer 2", "Customer 3"}:
        try:
            payload = model_review(heard["segments"])
            retry = [clean_speaker(item) for item in (payload.get("speakers") or [])]
            if len(retry) == len(heard["segments"]) and all(retry) and not set(retry) <= {"System", "Agent", "Customer", "Customer 1", "Customer 2", "Customer 3"}:
                speakers = retry
                call_kind = "conference"
        except Exception:
            pass
    fixed = []
    for row, speaker in zip(heard["segments"], speakers):
        if is_system(row["text"]):
            fixed.append("System")
        elif call_kind != "conference" and is_agent_line(row["text"]):
            fixed.append("Agent")
        else:
            fixed.append(speaker)
    if call_kind != "conference":
        fixed = split_support_callers(heard["segments"], fixed)
    speakers = fixed
    for row, speaker in zip(heard["segments"], speakers):
        row["speaker"] = speaker
    lowered = heard["text"].lower()
    if any(phrase in lowered for phrase in ("escalate", "speak to a supervisor", "talk to a supervisor", "claims team")):
        disposition = "escalate"
    elif "call me back" in lowered or "call back" in lowered:
        disposition = "callback"
    elif disposition not in DISPOSITIONS:
        disposition = "follow_up"
    if not summary:
        summary = heard["text"]
    if not actions:
        actions = ["Review the call"]
    masked = heard["text"]
    if "[phone]" in masked or "[email]" in masked or "[account]" in masked:
        qa_flags.append("Personal details were masked before review.")
    if heard["duration"] < 2:
        qa_flags.append("The recording is very short.")
    return {
        "call_id": call_id,
        "title": title,
        "summary": summary,
        "disposition": disposition,
        "actions": actions,
        "qa_flags": qa_flags,
        "transcript": heard["segments"],
        "duration": heard["duration"],
        "review": review,
        "model": MODEL,
        "whisper": heard["whisper"],
        "notes": [
            "This review uses a finished recording. It does not listen to a live call.",
            "The transcript is read first. A recording announcement is marked System. A support call uses Agent and Customer. Any other conference uses the speaker names, or Speaker 1, Speaker 2, and Speaker 3.",
            "Phone numbers, emails, and account numbers are masked before review.",
            "A person should check the summary and actions.",
        ],
    }


def allowed_audio(filename):
    name = str(filename or "").lower()
    return name.endswith((".wav", ".mp3", ".webm", ".m4a", ".ogg"))
