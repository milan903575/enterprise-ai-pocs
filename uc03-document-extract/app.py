"""Read a document by sending the page images to the vision model. No Tesseract and no pdfplumber."""
import base64
import io
import json
import os
import re
import shutil
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path

import pypdfium2 as pdfium
import pytesseract
from PIL import Image

TEXT_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
VISION_MODEL = os.environ.get("GROQ_VISION_MODEL", "qwen/qwen3.8-27b")
PLACE_PROMPT = """Return one JSON object and no other text.
A purchase order includes the headings Purchase Order, PO, and Procurement Order. A tax invoice includes GST and VAT invoices.
If this is not an invoice, a tax invoice, or a purchase order, return {"is_invoice": false, "reason": "short reason"}.
If it is one of those, build the JSON from this document. Different documents have different headings, so the keys follow the labels printed on this page. Do not reuse a fixed set of fields.
Always look for the document number. It may be labeled PO number, purchase order number, PO, invoice, invoice number, invoice no, bill number, or a similar heading. Keep that label as the key and put the printed number as the value.
Include every address block that is printed, such as buyer, supplier, ship from, ship to, and bill to. Include every product row from every page, including rows in the middle of the list, with the columns that page uses. Include the totals that are printed.
Put repeated rows in a list. Put each address block under the name the page uses. Omit anything that is not printed, and omit empty keys.
Dates may be YYYY-MM-DD. Money is digits and a decimal point.
Do not include terms and conditions, disclaimers, legal notes, payment instructions, or bank details."""

MONEY = Decimal("0.01")
MIN_READABLE = 30

MONEY_FIELDS = ("taxable_value", "cgst", "sgst", "igst", "total")
INVOICE_SIGNALS = (
    r"invoice\s*(?:no\.?|number|#)",
    r"bill\s*no\.?",
    r"\bpo\s*(?:number|no\.?)\b",
    r"purchase\s*order",
    r"\b(?:seller|vendor|supplier)\b",
    r"tax\s*invoice",
)
LINE_PATTERN = re.compile(
    r"^((?:HP|SV)-\d+)\s+(.+?)\s+(\d+)\s+(\d+\.\d{2})\s+(\d+\.\d{2})\s*$"
)


def configure_tesseract():
    if shutil.which("tesseract"):
        return
    for candidate in (
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ):
        if candidate.is_file():
            pytesseract.pytesseract.tesseract_cmd = str(candidate)
            return
    raise RuntimeError("Tesseract OCR is not installed")


def money(value):
    if value is None:
        return None
    text = re.sub(r"[^0-9.\-]", "", str(value).replace(",", "")).strip()
    if text in {"", ".", "-", "-."}:
        return None
    try:
        return Decimal(text).quantize(MONEY, rounding=ROUND_HALF_UP)
    except InvalidOperation:
        return None


def money_text(value):
    parsed = money(value)
    if parsed is None:
        return ""
    return f"{parsed:.2f}"


def blank_record():
    return {
        "invoice_number": "",
        "invoice_date": "",
        "buyer_name": "",
        "buyer_address": "",
        "buyer_phone": "",
        "buyer_email": "",
        "buyer_gstin": "",
        "buyer_pan": "",
        "vendor_name": "",
        "vendor_address": "",
        "vendor_phone": "",
        "vendor_email": "",
        "vendor_gstin": "",
        "currency": "",
        "po_number": "",
        "taxable_value": "",
        "cgst": "",
        "sgst": "",
        "igst": "",
        "total": "",
        "lines": [],
    }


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


def readable_count(text):
    return len(re.sub(r"[^A-Za-z0-9]", "", text or ""))


def normalize_date(value):
    raw = re.sub(r"\s+", " ", (value or "").strip())
    raw = raw.replace(" - ", "-").replace(" / ", "/")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return ""


def grab(text, pattern):
    match = re.search(pattern, text, re.I)
    return match.group(1).strip() if match else ""


def clean_lines(raw_lines):
    cleaned = []
    for raw in raw_lines:
        line = {
            "description": re.sub(r"\s+", " ", str(raw.get("description", ""))).strip(),
            "quantity": "",
            "unit_price": money_text(raw.get("unit_price")),
            "gst_rate": money_text(raw.get("gst_rate")),
            "amount": money_text(raw.get("amount")),
        }
        qty = money(raw.get("quantity"))
        if qty is not None:
            line["quantity"] = str(qty.quantize(Decimal("1"))) if qty == qty.to_integral() else f"{qty:.2f}"
        if any(line.values()):
            cleaned.append(line)
    return cleaned


def lines_from_table(table):
    if not table or len(table) < 2:
        return []
    header = [re.sub(r"\s+", " ", (cell or "")).strip().lower() for cell in table[0]]
    wanted = ["item", "description", "qty", "unit price", "amount"]
    if header[:5] != wanted:
        return []
    found = []
    for row in table[1:]:
        cells = [(cell or "").strip() for cell in row]
        if len(cells) < 5 or not any(cells):
            continue
        found.append({
            "description": f"{cells[0]} {cells[1]}".strip(),
            "quantity": cells[2],
            "unit_price": cells[3],
            "gst_rate": "",
            "amount": cells[4],
        })
    return found


def lines_from_text(text):
    found = []
    for raw in text.splitlines():
        match = LINE_PATTERN.match(re.sub(r"\s+", " ", raw).strip())
        if not match:
            continue
        found.append({
            "description": f"{match.group(1)} {match.group(2)}".strip(),
            "quantity": match.group(3),
            "unit_price": match.group(4),
            "gst_rate": "",
            "amount": match.group(5),
        })
    return found


def general_parse(text, tables):
    record = blank_record()
    record["invoice_number"] = grab(text, r"(?:invoice|bill)\s*(?:no\.?|number|#)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-/]*)")
    record["po_number"] = grab(text, r"(?:purchase\s*order|po\s*(?:number|no\.?)|p\.?o\.?\s*#?)\s*[:\-]?\s*([A-Za-z0-9][A-Za-z0-9\-/]*)")
    record["vendor_name"] = grab(text, r"(?:seller|vendor|supplier)\s*[:\-]\s*([A-Za-z0-9][^\n]{1,80})")
    record["vendor_gstin"] = grab(text, r"gstin\s*[:\-]?\s*([0-9A-Z]{15})")
    record["invoice_date"] = normalize_date(grab(text, r"(?:invoice\s*date|issue\s*date|bill\s*date|date\s*of\s*invoice)\s*[:\-]?\s*([0-9]{4}-[0-9]{2}-[0-9]{2}|[0-9]{1,2}[/.-][0-9]{1,2}[/.-][0-9]{2,4}|[0-9]{1,2}\s+[A-Za-z]{3,9}\s+[0-9]{4})"))
    totals = re.findall(r"(?<!sub)total(?:\s+due)?\s*[:\-]?\s*[^\d\n]{0,12}([0-9,]+\.[0-9]{2})", text, re.I)
    record["total"] = money_text(totals[-1]) if totals else ""
    record["taxable_value"] = money_text(grab(text, r"(?:sub\s*total|taxable(?:\s*value)?)\s*[:\-]?\s*[^\d\n]{0,12}([0-9,]+\.[0-9]{2})"))
    for table in tables:
        record["lines"].extend(lines_from_table(table))
    if record["lines"]:
        record["lines"] = clean_lines(record["lines"])
    reasons = []
    for name in ("invoice_number", "invoice_date", "vendor_name", "total"):
        if not record[name]:
            reasons.append(f"{name.replace('_', ' ')} is empty")
    reasons.extend(arithmetic_reasons(record))
    return record, reasons


def parse_template(text, tables):
    record = blank_record()
    reasons = []
    if readable_count(text) < MIN_READABLE:
        reasons.append("This file has almost no readable characters")
        return record, reasons
    if not re.search(r"invoice\s+no\.?", text, re.I) or not re.search(r"total\s+due", text, re.I):
        return general_parse(text, tables)
    first = text.splitlines()[0]
    vendor = re.match(r"(.+?)\s+INVOICE\b", first, re.I)
    record["vendor_name"] = vendor.group(1).strip() if vendor else ""
    record["invoice_number"] = grab(text, r"invoice\s+no\.?\s+([A-Z0-9-]+)")
    record["invoice_date"] = normalize_date(grab(text, r"issue\s+date\s+([0-9]{4}-[0-9]{2}-[0-9]{2})"))
    record["po_number"] = grab(text, r"PO\s+number\s+([A-Z0-9-]+)")
    record["currency"] = grab(text, r"total\s+due\s*\(([A-Z]{3})\)")
    record["taxable_value"] = money_text(grab(text, r"subtotal\s+([0-9,]+\.[0-9]{2})"))
    record["igst"] = money_text(grab(text, r"tax\s*\([0-9.]+%\)\s+([0-9,]+\.[0-9]{2})"))
    record["total"] = money_text(grab(text, r"total\s+due\s*\([A-Z]{3}\)\s+([0-9,]+\.[0-9]{2})"))
    for table in tables:
        record["lines"].extend(lines_from_table(table))
    if not record["lines"]:
        record["lines"] = clean_lines(lines_from_text(text))
    else:
        record["lines"] = clean_lines(record["lines"])
    for name in ("invoice_number", "invoice_date", "vendor_name", "total"):
        if not record[name]:
            reasons.append(f"{name.replace('_', ' ')} is empty")
    if not record["igst"] and money(record["total"]) not in (None, Decimal("0.00")):
        reasons.append("Tax is empty")
    reasons.extend(arithmetic_reasons(record))
    return record, reasons


def arithmetic_reasons(record):
    reasons = []
    taxable = Decimal("0.00")
    counted = 0
    for line in record.get("lines") or []:
        qty = money(line.get("quantity"))
        price = money(line.get("unit_price"))
        amount = money(line.get("amount"))
        name = line.get("description") or line.get("sku") or "A line"
        if qty is not None and price is not None and amount is not None:
            expected = (qty * price).quantize(MONEY, rounding=ROUND_HALF_UP)
            if abs(expected - amount) > MONEY:
                reasons.append(f"{name}: quantity times unit price is {expected:.2f} and the line amount is {amount:.2f}")
            taxable += expected
            counted += 1
        elif amount is not None:
            taxable += amount
            counted += 1
    printed_taxable = money(record.get("taxable_value"))
    if counted and printed_taxable is not None and abs(printed_taxable - taxable) > MONEY:
        reasons.append(f"Taxable value is {printed_taxable:.2f} and the line amounts add to {taxable:.2f}")
    printed_tax = sum((money(record.get(name)) or Decimal("0.00")) for name in ("cgst", "sgst", "igst", "tax"))
    tax_printed = any(record.get(name) for name in ("cgst", "sgst", "igst", "tax"))
    total = money(record.get("total"))
    if counted and total is not None and tax_printed and abs((taxable + printed_tax) - total) > MONEY:
        reasons.append(f"Total is {total:.2f} and taxable value plus tax is {(taxable + printed_tax):.2f}")
    return reasons


def is_invoice(text):
    return any(re.search(pattern, text or "", re.I) for pattern in INVOICE_SIGNALS)


def render_pdf(data):
    pdf = pdfium.PdfDocument(data)
    images = []
    for index in range(len(pdf)):
        images.append(pdf[index].render(scale=2).to_pil().convert("RGB"))
    pdf.close()
    return images


def ocr_image(image):
    configure_tesseract()
    return pytesseract.image_to_string(image, config="--psm 4")


def open_pages(filename, data):
    suffix = Path(filename or "").suffix.lower()
    if suffix in {".png", ".jpg", ".jpeg"}:
        return [Image.open(io.BytesIO(data)).convert("RGB")]
    if suffix == ".pdf":
        return render_pdf(data)
    raise ValueError("Upload a PDF, PNG, or JPG")


def ocr_pages(images):
    pages = []
    for index, image in enumerate(images, start=1):
        pages.append(f"--- page {index} ---\n{ocr_image(image)}")
    return "\n".join(pages)


def image_bytes(image):
    copy = image.convert("RGB")
    copy.thumbnail((1600, 1600))
    buffer = io.BytesIO()
    copy.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def model_text(content, model):
    load_env()
    from groq import Groq
    kwargs = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "temperature": 0,
        "max_completion_tokens": 4000,
    }
    if model == TEXT_MODEL:
        kwargs["reasoning_effort"] = "low"
    reply = Groq().chat.completions.create(**kwargs)
    return reply.choices[0].message.content or ""


def json_from_model(raw):
    text = re.sub(r"<think>.*?</think>", "", raw or "", flags=re.S).strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.I | re.M).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("model did not return JSON")
    return json.loads(text[start:end + 1])


def prune(value):
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            label = str(key).strip()
            if any(word in label.lower() for word in ("bank", "ifsc", "iban", "swift", "account")):
                continue
            kept = prune(item)
            if kept in ("", None, [], {}):
                continue
            cleaned[label] = kept
        return cleaned
    if isinstance(value, list):
        return [item for item in (prune(row) for row in value) if item not in ("", None, [], {})]
    if isinstance(value, str):
        return re.sub(r"\s+", " ", value).strip()
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    return value


def record_from_model(payload):
    record = prune(payload)
    if not isinstance(record, dict):
        return {}
    record.pop("is_invoice", None)
    record.pop("reason", None)
    return record


def longest_row_list(node):
    best = 0
    if isinstance(node, dict):
        for item in node.values():
            best = max(best, longest_row_list(item))
    elif isinstance(node, list):
        best = max(best, sum(isinstance(item, dict) for item in node))
        for item in node:
            best = max(best, longest_row_list(item))
    return best


def is_product_list(node):
    if not isinstance(node, list) or not node or not all(isinstance(item, dict) for item in node):
        return False
    sample = " ".join(str(key) for key in node[0]).lower()
    return any(word in sample for word in ("sku", "qty", "quantity", "description", "unit price", "line total", "amount"))


def walk_text(node, key=""):
    if isinstance(node, dict):
        for name, item in node.items():
            if is_product_list(item):
                continue
            yield from walk_text(item, str(name))
    elif isinstance(node, list):
        if is_product_list(node):
            return
        for item in node:
            yield from walk_text(item, key)
    elif isinstance(node, str) and node.strip():
        yield key, node.strip()


def document_numbers(record):
    found = []
    seen = set()
    for key, value in walk_text(record):
        label = key.lower().replace("_", " ")
        if re.search(r"date|gstin|gst |pan\b|phone|email|total|tax|qty|quantity|price|amount|sku|address|name|contact", label):
            continue
        looks_like_id = re.search(r"invoice|bill|\bpo\b|purchase order|procurement order|document", label)
        numbered = re.search(r"no\b|number|#", label)
        if not (looks_like_id and (numbered or re.search(r"invoice|bill|\bpo\b|purchase order|procurement order", label))):
            continue
        token = norm_id(value)
        if len(token) < 4 or token in seen:
            continue
        if token.isdigit() and len(token) < 5:
            continue
        seen.add(token)
        found.append((key, value, token))
    return found


def place_from_text(text):
    return json_from_model(model_text(PLACE_PROMPT + "\n\nINVOICE TEXT:\n" + (text or "")[:50000], TEXT_MODEL))


def page_count_from_ocr(text):
    return len(re.findall(r"--- page \d+ ---", text or "", re.I))


def needs_vision(record, payload, text):
    if readable_count(text) < MIN_READABLE or payload is None:
        return True
    if not accepted(payload):
        return False
    return not record or len(record) < 2


def place_from_images(images):
    content = [{"type": "text", "text": PLACE_PROMPT}]
    for image in images[:3]:
        content.append({
            "type": "image_url",
            "image_url": {"url": f"data:image/jpeg;base64,{image_bytes(image)}"},
        })
    return json_from_model(model_text(content, VISION_MODEL))


def accepted(payload):
    if not isinstance(payload, dict):
        return False
    kind = str(payload.get("document_type") or "").lower()
    if payload.get("is_invoice") is False and not any(word in kind for word in ("invoice", "tax", "purchase")):
        return False
    return True


def norm_id(value):
    return re.sub(r"[^A-Za-z0-9]", "", str(value or "")).upper()


def saved_row(entry):
    if not isinstance(entry, dict):
        return {}
    if isinstance(entry.get("extract"), dict):
        return entry["extract"]
    return entry


def duplicate_note(record, saved):
    current = document_numbers(record)
    current_keys = {token for _, _, token in current}
    if not current_keys:
        return ""
    for entry in saved or []:
        old = saved_row(entry)
        for key, _value, token in document_numbers(old):
            if token not in current_keys:
                continue
            shown = next(value for _key, value, item in current if item == token)
            label = "Purchase order number" if re.search(r"po|purchase|procurement", key, re.I) else "Invoice number"
            if re.search(r"invoice|bill", key, re.I):
                label = "Invoice number"
            return f"{label} {shown} is already saved"
    return ""


def result_from_record(filename, reader, record, reasons, saved):
    body = {"filename": Path(filename).name, "reader": reader, "is_invoice": True}
    body.update(record)
    if reasons:
        body["reasons"] = reasons
    note = duplicate_note(body, saved)
    return {"duplicate": bool(note), "message": note, "extract": body}


def rejected(filename, reader, reason):
    return {
        "duplicate": False,
        "message": "",
        "extract": {
            "filename": Path(filename).name,
            "reader": reader,
            "is_invoice": False,
            "reason": reason,
        },
    }


def extract(filename, data, saved=None):
    images = open_pages(filename, data)
    try:
        payload = place_from_images(images)
    except Exception as error:
        return rejected(filename, "vision", f"The vision model did not return JSON: {error}")
    record = record_from_model(payload) if accepted(payload) else None
    if record is None:
        reason = "This file is not an invoice, a tax invoice, or a purchase order"
        if isinstance(payload, dict) and payload.get("reason"):
            reason = str(payload.get("reason")).strip()
        return rejected(filename, "vision", reason)
    return result_from_record(filename, "vision", record, arithmetic_reasons(record), saved)
