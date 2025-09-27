import os, re, json, sqlite3, time
from typing import Dict, List, Tuple, Optional
from dotenv import load_dotenv
from openai import OpenAI, RateLimitError, OpenAIError

# ---------- Config ----------
DB_PATH = "aidb.sqlite"
MODEL_SQL = "gpt-4o-mini"      # small/cheap; JSON mode
MODEL_NL  = "gpt-4o-mini"
MAX_ROWS_DEFAULT = 200         # add LIMIT if user/model doesn't
REPAIR_TRIES = 2               # how many self-fixes to attempt
LOG_FILE = "transcripts.jsonl" # saved Q/SQL/results for your post

# ---------- Setup ----------
load_dotenv()
api_key = os.getenv("OPENAI_API_KEY")
if not api_key:
    raise SystemExit("Missing OPENAI_API_KEY in .env")
client = OpenAI(api_key=api_key)

# ---------- DB helpers ----------
def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def get_schema_text() -> str:
    """Introspect SQLite → human-readable schema text for the prompt."""
    con = connect()
    cur = con.execute("SELECT name, sql FROM sqlite_master WHERE type='table'")
    tables = cur.fetchall()
    lines = ["Tables:"]
    for t in tables:
        name, ddl = t["name"], t["sql"] or ""
        cols = con.execute(f'PRAGMA table_info("{name}")').fetchall()
        col_bits = []
        for c in cols:
            nm, tp, pk = c["name"], (c["type"] or "TEXT"), c["pk"]
            col_bits.append(f'{nm}{" PK" if pk else ""}:{tp}')
        lines.append(f'{name}({", ".join(col_bits)})')
    con.close()
    return "\n".join(lines)

def run_sql(sql: str) -> Tuple[Optional[List[Dict]], Optional[List[tuple]], Optional[str]]:
    """Return (rows_as_dicts, raw_rows_as_tuples, error)."""
    try:
        con = connect()
        cur = con.cursor()
        cur.execute(sql)
        raw_rows = cur.fetchall()  # list[tuple]
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [dict(zip(cols, r)) for r in raw_rows]  # list[dict] for explainer
        con.close()
        return rows, raw_rows, None
    except Exception as e:
        try:
            con.close()
        except Exception:
            pass
        return None, None, str(e)

# ---------- Safety / normalization ----------
SQL_SELECT_ONLY = re.compile(r"^\s*select\b", re.I | re.S)

def normalize_sql(sql: str) -> str:
    # force single statement
    sql = sql.strip().strip(";")
    # ensure SELECT only
    if not SQL_SELECT_ONLY.match(sql or ""):
        raise ValueError("Only SELECT statements are allowed.")
    # quote table named Match
    sql = re.sub(r'\bfrom\s+match\b', 'FROM "Match"', sql, flags=re.I)
    sql = re.sub(r'\bjoin\s+match\b', 'JOIN "Match"', sql, flags=re.I)
    # add default LIMIT if none
    if re.search(r"\blimit\b", sql, flags=re.I) is None:
        sql += f" LIMIT {MAX_ROWS_DEFAULT}"
    return sql

# ---------- Prompt building ----------
FEW_SHOTS = [
    {
        "q": "Which team won match 1?",
        "sql": 'SELECT t.name AS winner FROM "Match" m JOIN Team t ON t.team_id=m.winner_team_id WHERE m.match_id=1'
    },
    {
        "q": "Who had the most kills in match 1?",
        "sql": "SELECT p.summoner_name, mp.kills FROM MatchParticipants mp "
               "JOIN Player p ON p.player_id=mp.player_id "
               "WHERE mp.match_id=1 ORDER BY mp.kills DESC LIMIT 1"
    },
    {
        "q": "List players and their champions for match 1.",
        "sql": "SELECT p.summoner_name, c.name AS champion FROM MatchParticipants mp "
               "JOIN Player p ON p.player_id=mp.player_id "
               "JOIN Champion c ON c.champion_id=mp.champion_id "
               "WHERE mp.match_id=1 ORDER BY p.summoner_name"
    }
]

def generate_sql(question: str, schema_text: str) -> str:
    sys = (
        "You are a SQL generator for SQLite. "
        "Return a JSON object with a single field 'sql'. "
        "Rules: One SELECT statement only. No writes/DDL. Use exact table/column names. "
        "Quote a table named \"Match\" as \"Match\" when referenced."
    )
    few = "\n\n".join([f"Q: {ex['q']}\nSQL: {ex['sql']}" for ex in FEW_SHOTS])
    user = (
        f"{schema_text}\n\n"
        f"Examples (follow style exactly):\n{few}\n\n"
        f"Now answer:\nQ: {question}\n"
        'Return JSON only: {"sql":"..."}'
    )
    comp = client.chat.completions.create(
        model=MODEL_SQL,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": sys},
            {"role": "user", "content": user},
        ],
    )
    content = comp.choices[0].message.content
    obj = json.loads(content)
    return obj["sql"]

def explain_rows(question: str, rows: List[Dict]) -> str:
    comp = client.chat.completions.create(
        model=MODEL_NL,
        messages=[
            {"role": "system", "content": "Explain the result clearly for a non-technical user."},
            {"role": "user",
             "content": f"Question: {question}\nRows (JSON): {json.dumps(rows)[:7000]}\n"
                        "Write a concise natural-language answer. If no rows, say 'No results.'"}
        ],
    )
    return comp.choices[0].message.content

# ---------- Pretty output for your class post ----------
def format_for_post(question: str, sql: Optional[str], raw_rows: Optional[List[tuple]],
                    friendly: Optional[str], error: Optional[str]) -> Dict:
    return {
        "question": question,
        "sql": ("\n" + sql + "\n") if sql else "",
        "queryRawResponse": repr(raw_rows if raw_rows is not None else []),
        "friendlyResponse": friendly if friendly is not None else "",
        "error": "None" if not error else error,
    }

# ---------- Main pipeline ----------
def ask(question: str) -> Dict:
    schema_text = get_schema_text()
    log_entry = {"question": question, "time": int(time.time())}

    # 1) Generate SQL
    try:
        sql_raw = generate_sql(question, schema_text)
    except RateLimitError:
        block = format_for_post(question, None, [], None,
                                "Your API key/project has no quota (429). Add billing/credits and try again.")
        return block
    except OpenAIError as e:
        return format_for_post(question, None, [], None, f"Model error: {e}")
    except Exception as e:
        return format_for_post(question, None, [], None, f"Prompt/generation error: {e}")

    # 2) Normalize + run + self-repair
    attempts = []
    sql_norm = None
    rows, raw_rows, err = None, None, None
    for i in range(1 + REPAIR_TRIES):
        try:
            sql_norm = normalize_sql(sql_raw if i == 0 else sql_raw_fixed)
        except Exception as e:
            err = str(e); break

        rows, raw_rows, err = run_sql(sql_norm)
        if not err:
            break

        # Self-repair with the SQLite error
        try:
            fix = client.chat.completions.create(
                model=MODEL_SQL,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content":
                        "You fix SQL for SQLite. Return JSON {'sql': '...'} with one SELECT only."},
                    {"role": "user", "content":
                        f"Schema:\n{schema_text}\n\nOriginal SQL:\n{sql_norm}\n\nError:\n{err}\n\nReturn corrected JSON only."}
                ],
            )
            sql_raw_fixed = json.loads(fix.choices[0].message.content)["sql"]
            attempts.append({"err": err, "fixed_sql": sql_raw_fixed})
        except Exception:
            break

    # 3) Friendly explanation (or error)
    if err:
        out = format_for_post(question, sql_norm, [], None, f"Query error: {err}")
    else:
        try:
            friendly = explain_rows(question, rows or [])
        except RateLimitError:
            friendly = f"{len(rows or [])} row(s) returned."
        out = format_for_post(question, sql_norm, raw_rows, friendly, None)

    # 4) Log for your post
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            log_entry.update({
                "sql": sql_norm, "attempts": attempts, "error": err,
                "rows_preview": (rows[:3] if rows else None)
            })
            f.write(json.dumps(log_entry) + "\n")
    except Exception:
        pass

    return out

if __name__ == "__main__":
    print("Ask a question (or 'q'):")
    while True:
        q = input("> ").strip()
        if q.lower() == "q":
            break
        result = ask(q)
        print(json.dumps(result, indent=2))
