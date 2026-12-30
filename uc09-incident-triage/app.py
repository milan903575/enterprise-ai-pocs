"""UC09 incident triage. Tools only read mock data. A change waits for approval."""
import json
import os
import re
from pathlib import Path

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
SECRET = re.compile(r"(password|api[_-]?key|secret)\s*[:=]\s*\S+", flags=re.I)
PROMPT = """You triage one mock IT incident from the evidence supplied.
Return one JSON object and no other text:
{"category":"service_down","summary":"short summary","hypotheses":["most likely cause first"],"runbook_id":"RB-01","remediation":["how to fix the problem"],"action":"simulated action from the runbook"}
Use only the supplied logs, metrics, topology, and runbooks.
Remediation means the fix steps for the problem found in the evidence.
Do not invent a secret. Do not ask to run a shell command or change a real system.
A fix is only a proposal. A person must approve it."""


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


def redact(text):
    return SECRET.sub(r"\1=[redacted]", str(text or ""))


def read_logs(incident, logs):
    if incident.get("note") == "timeout":
        raise TimeoutError("the log tool timed out")
    rows = [row for row in logs if row.get("incident_id") == incident["id"]]
    return [{"service": row["service"], "line": redact(row["line"])} for row in rows[:20]]


def read_metrics(incident, metrics):
    return [row for row in metrics if row.get("incident_id") == incident["id"]][:10]


def parse_pasted_logs(text):
    """Turn pasted or uploaded log text into rows. Secrets are redacted."""
    raw = str(text or "")
    if len(raw) > 20000:
        raise ValueError("the pasted logs are too long")
    rows = []
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        if ":" in line:
            service, message = line.split(":", 1)
            service = service.strip() or "pasted"
            message = message.strip()
        else:
            service, message = "pasted", line
        if message:
            rows.append({"service": service[:40], "line": redact(message)[:300]})
        if len(rows) >= 20:
            break
    if not rows:
        raise ValueError("paste or upload at least one log line")
    return rows


def model_json(evidence):
    load_env()
    from groq import Groq
    reply = Groq().chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": PROMPT},
            {"role": "user", "content": json.dumps(evidence)},
        ],
        temperature=0,
        max_completion_tokens=1200,
    )
    text = re.sub(r"<think>.*?</think>", "", reply.choices[0].message.content or "", flags=re.S)
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the model did not return JSON")
    return json.loads(text[start:end + 1])


def clean_text(value, limit):
    return redact(re.sub(r"\s+", " ", str(value or "")).strip())[:limit]


def rule_category(logs, metrics):
    blob = " ".join(row["line"] for row in logs).lower()
    metric_blob = " ".join(f"{row.get('metric')} {row.get('value')}" for row in metrics).lower()
    text = blob + " " + metric_blob
    rules = (
        ("health check failed", "service_down", "RB-01"),
        ("up 0", "service_down", "RB-01"),
        ("disk usage", "disk_full", "RB-02"),
        ("disk_percent", "disk_full", "RB-02"),
        ("latency", "high_latency", "RB-03"),
        ("latency_ms", "high_latency", "RB-03"),
        ("login failed", "auth_failure", "RB-04"),
        ("failed_logins", "auth_failure", "RB-04"),
        ("certificate expires", "certificate_expiry", "RB-05"),
        ("cert_days", "certificate_expiry", "RB-05"),
        ("lock wait", "database_lock", "RB-06"),
        ("locks", "database_lock", "RB-06"),
        ("packet loss", "network_loss", "RB-07"),
        ("loss_percent", "network_loss", "RB-07"),
        ("memory usage", "memory_pressure", "RB-08"),
        ("memory_percent", "memory_pressure", "RB-08"),
    )
    for phrase, category, runbook in rules:
        if phrase in text:
            return category, runbook
    return "unknown", "RB-15"


def triage(incident, logs, metrics, topology, runbooks, restricted, pasted_logs=None):
    tools = []
    review = []
    if pasted_logs is not None:
        log_rows = pasted_logs
        tools.append("read_pasted_logs")
        metric_rows = []
    else:
        try:
            log_rows = read_logs(incident, logs)
            tools.append("read_logs")
        except TimeoutError:
            log_rows = []
            review.append("The log tool timed out. No logs were invented.")
        metric_rows = read_metrics(incident, metrics)
        tools.append("read_metrics")
    if not log_rows and "timed out" not in " ".join(review):
        review.append("Logs are missing for this incident.")
    category, runbook_id = rule_category(log_rows, metric_rows)
    book = next((item for item in runbooks if item["id"] == runbook_id), runbooks[-1])
    evidence = {
        "incident": {"id": incident["id"], "title": incident["title"], "service": incident["service"], "severity": incident["severity"]},
        "logs": log_rows,
        "metrics": metric_rows,
        "topology": topology,
        "runbook": book,
    }
    summary = ""
    hypotheses = []
    remediation = []
    try:
        payload = model_json(evidence)
        summary = clean_text(payload.get("summary"), 400)
        hypotheses = [clean_text(item, 200) for item in (payload.get("hypotheses") or []) if clean_text(item, 200)][:3]
        remediation = [clean_text(item, 200) for item in (payload.get("remediation") or []) if clean_text(item, 200)][:4]
    except Exception:
        review.append("The model did not return a summary. The category still comes from the logs and metrics.")
    if not summary:
        summary = f"{incident['service']} shows {category.replace('_', ' ')}."
    if not hypotheses:
        hypotheses = [summary]
    if not remediation:
        remediation = [book["steps"]]
    action = book["steps"]
    if incident.get("note") == "prohibited":
        review.append("A prohibited action was requested. It was not run.")
    proposal = None
    if runbook_id != "RB-15" and "timed out" not in " ".join(review) and log_rows:
        proposal = {
            "incident_id": incident["id"],
            "runbook_id": runbook_id,
            "action": "simulate: " + book["title"],
            "status": "waiting for approval",
        }
    return {
        "incident_id": incident["id"],
        "title": incident["title"],
        "service": incident["service"],
        "severity": incident["severity"],
        "category": category,
        "runbook_id": runbook_id,
        "runbook_title": book["title"],
        "summary": summary,
        "hypotheses": hypotheses,
        "remediation": remediation,
        "logs": log_rows,
        "metrics": metric_rows,
        "tools": tools,
        "proposal": proposal,
        "review": review,
        "restricted": restricted,
        "model": MODEL,
        "notes": [
            "Diagnostics are read-only.",
            "A change is simulated only after a person approves it.",
            "The app does not run shell commands or production actions.",
        ],
    }


def allowed_action(action, restricted):
    name = str(action or "").strip().lower()
    return name not in set(restricted) and name.startswith("simulate:")
