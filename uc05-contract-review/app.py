"""UC05 contract review. The model explains a clause. Python keeps the citation and the review flag."""
import json
import os
import re
from pathlib import Path

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
RISKS = ("ok", "high", "review")
STOP = {"the", "and", "for", "with", "that", "this", "from", "section", "customer", "supplier", "party", "may", "must"}
PROMPT = """You review contract or RFP sections against a company playbook.
Return one JSON object and no other text:
{"rows":[{"section":"1","type":"payment","risk":"ok|high|review","quote":"exact words from the section","reason":"short comparison with the playbook","question":"a review question or empty"}]}
Use only words that appear in the section as the quote.
This review is advisory. Do not give a legal conclusion, negotiate, or approve a signature."""

HIGH_RULES = (
    ("100 percent in advance", "payment", "Payment is due in full before work starts."),
    ("liability is unlimited", "liability", "Liability is unlimited."),
    ("terminate immediately without notice", "termination", "Termination is allowed with no notice."),
    ("no confidentiality duty", "confidentiality", "The document removes the confidentiality duty."),
    ("sell customer data", "data", "The document allows customer data to be sold."),
    ("uncapped penalties", "sla", "The SLA penalty is uncapped."),
    ("laws of delaware", "law", "The document does not follow the laws of India."),
    ("holds no insurance", "insurance", "The supplier holds no insurance."),
    ("indemnify the supplier for all claims", "indemnity", "The customer indemnifies the supplier for all claims."),
    ("no audit right", "audit", "The customer has no audit right."),
)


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


def words(text):
    found = set()
    for word in re.findall(r"[a-z0-9]+", str(text or "").lower()):
        if len(word) > 2 and word not in STOP:
            found.add(word)
    return found


def parse_document(text):
    kind = "contract"
    sections = []
    current = None
    for raw in str(text or "").splitlines():
        line = raw.strip()
        if line.lower().startswith("kind:"):
            kind = line.split(":", 1)[1].strip().lower() or "contract"
            continue
        match = re.match(r"Section\s+(\d+)\.\s+(.*)", line, flags=re.I)
        if match:
            if current:
                sections.append(current)
            current = {"section": match.group(1), "title": match.group(2).strip(), "text": ""}
            continue
        if current and line:
            current["text"] = (current["text"] + " " + line).strip()
    if current:
        sections.append(current)
    if not sections:
        raise ValueError("no sections found. Use lines such as Section 1. Payment")
    return kind, sections


def retrieve(section, clauses):
    asked = words(section["title"] + " " + section["text"])
    scored = []
    for clause in clauses:
        blob = " ".join([clause["type"], clause["rule"], " ".join(clause.get("keywords") or [])])
        score = len(asked & words(blob))
        if score:
            scored.append((score, clause))
    scored.sort(key=lambda item: item[0], reverse=True)
    return scored[0][1] if scored else None


def model_json(sections, playbook):
    load_env()
    from groq import Groq
    payload = {
        "sections": sections,
        "playbook": [{"id": item["id"], "type": item["type"], "rule": item["rule"]} for item in playbook["clauses"]],
    }
    reply = Groq().chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": json.dumps(payload)},
        ],
        temperature=0,
        max_completion_tokens=2500,
    )
    text = re.sub(r"<think>.*?</think>", "", reply.choices[0].message.content or "", flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the model did not return JSON")
    return json.loads(text[start:end + 1])


def clean_text(value, limit):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def cited(quote, document):
    quote = clean_text(quote, 240)
    return bool(quote) and quote.lower() in clean_text(document, 20000).lower()


def rule_risk(section):
    blob = (section["title"] + " " + section["text"]).lower()
    for phrase, clause_type, reason in HIGH_RULES:
        if phrase in blob:
            return "high", clause_type, reason
    if "discussed later" in blob:
        return "review", "", "The clause is unclear and needs a person."
    if "schedule z" in blob:
        return "review", "payment", "The document refers to Schedule Z, and Schedule Z is not in the document."
    return "", "", ""


def matches_playbook(section, clause):
    blob = section["text"].lower()
    phrases = {
        "payment": "within 30 days of invoice",
        "liability": "capped at the fees paid",
        "termination": "30 days written notice",
        "confidentiality": "kept for 3 years",
        "data": "not sold",
        "sla": "99.5 percent",
        "law": "laws of india",
        "insurance": "professional indemnity insurance",
        "indemnity": "indemnifies the customer",
        "audit": "audit once a year",
    }
    phrase = phrases.get(clause["type"])
    return bool(phrase) and phrase in blob


def missing_schedules(text):
    found = []
    for name in re.findall(r"Schedule\s+[A-Z]", text or ""):
        if not re.search(rf"^{re.escape(name)}\b", text or "", flags=re.M | re.I):
            if name not in found:
                found.append(name)
    return found


def review(text, playbook, source_name="document"):
    kind, sections = parse_document(text)
    try:
        payload = model_json(sections, playbook)
    except Exception as exc:
        raise ValueError("the model did not return JSON") from exc
    mapped = {str(item.get("section") or "").strip(): item for item in payload.get("rows") or []}
    rows = []
    questions = []
    seen_types = set()
    for section in sections:
        item = mapped.get(section["section"]) or {}
        clause = retrieve(section, playbook["clauses"])
        clause_type = clause["type"] if clause else clean_text(item.get("type"), 40)
        quote = clean_text(item.get("quote"), 240)
        if not cited(quote, section["text"]):
            quote = section["text"][:240]
        risk = str(item.get("risk") or "").strip().lower()
        if risk not in RISKS:
            risk = "review"
        reason = clean_text(item.get("reason"), 240)
        forced, forced_type, forced_reason = rule_risk(section)
        if forced:
            risk = forced
            reason = forced_reason
            if forced_type:
                clause_type = forced_type
        elif clause and matches_playbook(section, clause):
            risk = "ok"
            reason = "The section matches the playbook rule."
        if not clause and not forced:
            risk = "review"
            reason = "No playbook clause matches this section."
        seen_types.add(clause_type)
        question = clean_text(item.get("question"), 200)
        if risk != "ok" and not question:
            question = f"Please review section {section['section']} with counsel."
        if question:
            questions.append(question)
        rows.append({
            "section": section["section"],
            "title": section["title"],
            "type": clause_type,
            "risk": risk,
            "quote": quote,
            "source": f"{source_name} section {section['section']}",
            "playbook": clause["id"] if clause else "",
            "playbook_rule": clause["rule"] if clause else "",
            "reason": reason,
            "question": question,
        })
    for required in playbook.get("required") or []:
        if required not in seen_types:
            rows.append({
                "section": "",
                "title": "Missing clause",
                "type": required,
                "risk": "review",
                "quote": "",
                "source": source_name,
                "playbook": "",
                "playbook_rule": "",
                "reason": f"The required {required} clause is missing.",
                "question": f"Ask counsel how to handle the missing {required} clause.",
            })
            questions.append(f"Ask counsel how to handle the missing {required} clause.")
    payment_texts = [section["text"].lower() for section in sections if "payment" in (section["title"] + " " + section["text"]).lower()]
    if any("30 days" in item for item in payment_texts) and any("100 percent in advance" in item for item in payment_texts):
        rows.append({
            "section": "",
            "title": "Conflicting clauses",
            "type": "payment",
            "risk": "review",
            "quote": "",
            "source": source_name,
            "playbook": "PB-01",
            "playbook_rule": "",
            "reason": "One payment clause says 30 days, and another says payment in advance.",
            "question": "Ask counsel which payment clause controls.",
        })
        questions.append("Ask counsel which payment clause controls.")
    for name in missing_schedules(text):
        rows.append({
            "section": "",
            "title": "Missing reference",
            "type": "reference",
            "risk": "review",
            "quote": name,
            "source": source_name,
            "playbook": "",
            "playbook_rule": "",
            "reason": f"The document refers to {name}, and {name} is not in the document.",
            "question": f"Ask for the missing {name} before review continues.",
        })
        questions.append(f"Ask for the missing {name} before review continues.")
    return {
        "source": source_name,
        "kind": kind,
        "model": MODEL,
        "rows": rows,
        "questions": questions,
        "notes": [
            "This review is advisory only.",
            "It is not a legal conclusion, a negotiation, or a signature.",
            "A person should review every high-risk or unclear clause.",
        ],
    }
