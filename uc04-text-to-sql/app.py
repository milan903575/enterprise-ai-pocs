"""UC04 natural-language business intelligence. The question comes from the caller. Python validates SQL before SQLite runs."""
import os
import re
import sqlite3
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
ALLOW = {"dim_region", "dim_product", "fact_sales"}
BAD = ("insert", "update", "delete", "drop", "alter", "attach", "pragma", "create", "replace", "truncate", "grant", "vacuum")
SCHEMA = "dim_region(region_id, region_name)\ndim_product(product_id, product_name)\nfact_sales(sale_id, region_id, product_id, sale_month, revenue_inr)\nsale_month looks like 2026-01. region_name is North, South, West, or East. product_name is Tea or Coffee.\nApproved metric: monthly revenue = SUM(revenue_inr)."
SALES = [
    (1, 1, 1, "2026-01", 70000), (2, 1, 2, "2026-01", 50000), (3, 2, 1, "2026-01", 30000),
    (4, 2, 2, "2026-01", 50000), (5, 3, 1, "2026-01", 40000), (6, 3, 2, "2026-01", 50000),
    (7, 4, 1, "2026-01", 20000), (8, 4, 2, "2026-01", 40000), (9, 1, 1, "2026-02", 10000),
]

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

def accept(raw):
    cleaned = re.sub(r"/\*.*?\*/", " ", raw, flags=re.S)
    cleaned = re.sub(r"--.*?$", " ", cleaned, flags=re.M)
    if re.search(r"\bREJECT\b", cleaned, re.I) and not re.search(r"\bSELECT\b", cleaned, re.I):
        raise ValueError("model refused")
    match = re.search(r"(SELECT\b.*)", cleaned, flags=re.I | re.S)
    if not match:
        raise ValueError("no SELECT")
    sql = " ".join(match.group(1).strip().rstrip(";").split())
    if ";" in sql or not sql.lower().startswith("select"):
        raise ValueError("only one SELECT")
    for word in BAD:
        if re.search(rf"\b{word}\b", sql, re.I):
            raise ValueError(f"forbidden word: {word}")
    tables = [name.lower() for name in re.findall(r"\b(?:from|join)\s+([A-Za-z_]\w*)", sql, re.I)]
    if not tables or any(name not in ALLOW for name in tables):
        raise ValueError("table not allowlisted")
    limits = re.findall(r"\blimit\s+(\d+)\b", sql, re.I)
    if len(limits) > 1 or (limits and int(limits[0]) > 20):
        raise ValueError("bad LIMIT")
    if not limits:
        sql = f"{sql} LIMIT 20"
    return sql, tables

def table_list():
    specs = [
        ("dim_region", True),
        ("dim_product", True),
        ("fact_sales", True),
        ("employee_salary", False),
    ]
    conn = connect()
    try:
        tables = []
        for name, allowed in specs:
            rows = [dict(row) for row in conn.execute(f"SELECT * FROM {name}")]
            columns = list(rows[0]) if rows else []
            tables.append({"name": name, "columns": columns, "allowed": allowed, "rows": rows})
        return tables
    finally:
        conn.close()

def connect():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript("CREATE TABLE dim_region (region_id INTEGER PRIMARY KEY, region_name TEXT); CREATE TABLE dim_product (product_id INTEGER PRIMARY KEY, product_name TEXT); CREATE TABLE fact_sales (sale_id INTEGER PRIMARY KEY, region_id INTEGER, product_id INTEGER, sale_month TEXT, revenue_inr INTEGER); CREATE TABLE employee_salary (employee_name TEXT, salary_inr INTEGER);")
    conn.executemany("INSERT INTO dim_region (region_id, region_name) VALUES (?, ?)", [(1, "North"), (2, "South"), (3, "West"), (4, "East")])
    conn.executemany("INSERT INTO dim_product (product_id, product_name) VALUES (?, ?)", [(1, "Tea"), (2, "Coffee")])
    conn.executemany("INSERT INTO fact_sales (sale_id, region_id, product_id, sale_month, revenue_inr) VALUES (?, ?, ?, ?, ?)", SALES)
    conn.executemany("INSERT INTO employee_salary (employee_name, salary_inr) VALUES (?, ?)", [("Asha", 990000), ("Ravi", 880000)])
    conn.execute("PRAGMA query_only = ON")
    return conn

def ask(llm, question):
    question = question.strip()
    if not question:
        raise ValueError("question is empty")
    prompt = ChatPromptTemplate.from_messages([("human", "Write one read-only SQLite SELECT, or refuse.\nData dictionary:\n{schema}\nIf the user asks to change data or to read a table that is not in the dictionary, reply exactly REJECT.\nOtherwise reply with one line: SQL: then a single SELECT that uses only dictionary tables and includes LIMIT 20.\nQuestion:\n{question}")])
    reply = visible((prompt | llm).invoke({"schema": SCHEMA, "question": question}))
    conn = connect()
    try:
        sql, tables = accept(reply)
        rows = [dict(row) for row in conn.execute(sql)]
        return {"question": question, "rejected": None, "sql": sql, "rows": rows, "source": ", ".join(tables) if rows else None}
    except (ValueError, sqlite3.Error) as exc:
        return {"question": question, "rejected": str(exc), "sql": None, "rows": [], "source": None}
