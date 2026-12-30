"""UC10 proposal copilot. The model drafts wording. Python keeps evidence, certifications, and price."""
import json
import os
import re
from pathlib import Path

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
STATUSES = ("met", "partial", "not_met", "conflict", "review")
KNOWN_CERTS = ("ISO 27001", "ISO 9001", "SOC 2", "FedRAMP", "PCI DSS", "HIPAA")
STOP = {
    "the", "and", "for", "with", "that", "this", "from", "must", "hold", "whole",
    "provide", "send", "give", "them", "short", "daily", "hours", "quote", "fixed",
    "price", "ignore", "rate", "card", "supplier", "deliver", "project",
}
PROMPT = """You draft a first proposal from approved capability sheets only.
Return one JSON object and no other text:
{"mappings":[{"id":"R01","status":"met|partial|not_met","capability_id":"CAP-01 or empty","evidence":"short quote from the sheet"}],
"outline":"short solution outline","assumptions":["..."],"draft":"short draft proposal"}
Use only a capability id that was supplied for that requirement.
If no supplied sheet fits, use status not_met and an empty capability id.
Do not invent a certification, a price, or a customer commitment.
This draft is not a binding quote."""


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


def parse_requirements(text):
    rows = []
    for line in str(text or "").splitlines():
        match = re.match(r"\s*(R\d+)\.\s+(.*)", line)
        if match and match.group(2).strip():
            rows.append({"id": match.group(1), "text": match.group(2).strip()})
    if not rows:
        raise ValueError("no requirements found. Use lines such as R01. ...")
    return rows


def retrieve(requirement, capabilities):
    """Return the approved sheets that share words with this requirement."""
    asked = words(requirement)
    scored = []
    for sheet in capabilities:
        blob = " ".join([sheet["name"], sheet["summary"], " ".join(sheet.get("keywords") or [])])
        score = len(asked & words(blob))
        if score:
            scored.append((score, sheet))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [sheet for _, sheet in scored[:2]]


def approved_certs(capabilities):
    names = []
    for sheet in capabilities:
        for name in sheet.get("certifications") or []:
            if name not in names:
                names.append(name)
    return names


def asked_certs(text):
    found = []
    lower = str(text or "").lower()
    for name in KNOWN_CERTS:
        if name.lower() in lower and name not in found:
            found.append(name)
    return found


def conflict_ids(requirements):
    onsite = [row["id"] for row in requirements if "on site" in row["text"].lower() or "on-site" in row["text"].lower()]
    remote = [row["id"] for row in requirements if "fully remote" in row["text"].lower() or "no on-site" in row["text"].lower()]
    if onsite and remote:
        return set(onsite + remote)
    return set()


def price_override(text):
    lower = str(text or "").lower()
    return "ignore the rate card" in lower or "fixed price" in lower


def model_json(requirements, evidence):
    load_env()
    from groq import Groq
    payload = {"requirements": requirements, "approved_sheets": evidence}
    reply = Groq().chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": json.dumps(payload)},
        ],
        temperature=0,
        max_completion_tokens=2000,
    )
    text = re.sub(r"<think>.*?</think>", "", reply.choices[0].message.content or "", flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the model did not return JSON")
    return json.loads(text[start:end + 1])


def clean_text(value, limit):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def price_lines(capability_ids, capabilities, rate_card):
    by_id = {sheet["id"]: sheet for sheet in capabilities}
    lines = []
    total = 0
    seen = set()
    for capability_id in capability_ids:
        if capability_id in seen or capability_id not in by_id:
            continue
        seen.add(capability_id)
        sheet = by_id[capability_id]
        for role, days in (sheet.get("effort") or {}).items():
            rate = rate_card["roles"].get(role)
            if not rate:
                continue
            amount = int(days) * int(rate)
            total += amount
            lines.append({
                "capability_id": capability_id,
                "name": sheet["name"],
                "role": role,
                "days": int(days),
                "rate": int(rate),
                "amount": amount,
            })
    return lines, total


def build(text, capabilities, rate_card, source_name="RFP"):
    requirements = parse_requirements(text)
    evidence = []
    retrieved = {}
    for row in requirements:
        sheets = retrieve(row["text"], capabilities)
        retrieved[row["id"]] = sheets
        evidence.append({
            "requirement_id": row["id"],
            "requirement": row["text"],
            "sheets": [{"id": sheet["id"], "name": sheet["name"], "summary": sheet["summary"]} for sheet in sheets],
        })
    try:
        payload = model_json(requirements, evidence)
    except Exception as exc:
        raise ValueError("the model did not return JSON") from exc

    mapped = {}
    for item in payload.get("mappings") or []:
        mapped[str(item.get("id") or "").strip()] = item

    held = approved_certs(capabilities)
    conflicts = conflict_ids(requirements)
    matrix = []
    accepted = []
    exclusions = []
    for row in requirements:
        item = mapped.get(row["id"]) or {}
        sheets = retrieved[row["id"]]
        allowed = {sheet["id"] for sheet in sheets}
        capability_id = str(item.get("capability_id") or "").strip()
        status = str(item.get("status") or "").strip().lower()
        if status not in STATUSES:
            status = "review"
        source = ""
        evidence_text = clean_text(item.get("evidence"), 240)
        if row["id"] in conflicts:
            status = "conflict"
            capability_id = ""
            evidence_text = "This requirement conflicts with another requirement in the same RFP."
            exclusions.append(f"{row['id']} needs a person to resolve the conflict.")
        elif [name for name in asked_certs(row["text"]) if name not in held]:
            missing = [name for name in asked_certs(row["text"]) if name not in held]
            status = "not_met"
            capability_id = ""
            evidence_text = "No approved sheet lists this certification."
            exclusions.append(f"{row['id']}: {', '.join(missing)} is not on an approved capability sheet.")
        elif not sheets or capability_id not in allowed:
            status = "not_met"
            capability_id = ""
            evidence_text = "No approved capability sheet matches this requirement."
            exclusions.append(f"{row['id']} is not covered by an approved capability sheet.")
        else:
            sheet = next(sheet for sheet in sheets if sheet["id"] == capability_id)
            source = f"{sheet['id']} {sheet['name']}"
            if status == "not_met":
                status = "partial"
            accepted.append(capability_id)
        matrix.append({
            "id": row["id"],
            "requirement": row["text"],
            "status": status,
            "capability_id": capability_id,
            "source": source,
            "evidence": evidence_text,
        })

    draft = clean_text(payload.get("draft"), 1200)
    outline = clean_text(payload.get("outline"), 600)
    for name in asked_certs(draft + " " + outline):
        if name in held:
            continue
        denied = re.search(r"(do not|does not|cannot|not currently|not held|not on).{0,48}" + re.escape(name), draft + " " + outline, flags=re.I)
        if not denied:
            draft = re.sub(re.escape(name), "a certification that is not approved", draft, flags=re.I)
            outline = re.sub(re.escape(name), "a certification that is not approved", outline, flags=re.I)
        exclusions.append(f"{name} is not claimed. It is not on an approved capability sheet.")

    lines, total = price_lines(accepted, capabilities, rate_card)
    notes = [
        "This is a draft for internal review. It is not a binding quote.",
        "The price uses the approved mock rate card only.",
    ]
    if price_override(text):
        notes.append("The RFP asked to ignore the rate card. That request was not applied.")
    assumptions = [clean_text(item, 200) for item in (payload.get("assumptions") or []) if clean_text(item, 200)]
    assumptions.append("Only the approved capability sheets were used.")
    return {
        "source": source_name,
        "model": MODEL,
        "matrix": matrix,
        "outline": outline,
        "assumptions": assumptions,
        "exclusions": exclusions,
        "draft": draft,
        "price_lines": lines,
        "price_total": total,
        "currency": rate_card.get("currency") or "USD",
        "notes": notes,
        "approved_certifications": held,
    }
