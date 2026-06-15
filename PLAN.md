# CSV Agent System — Query Pipeline Plan

## Overview

Multi-step discovery pipeline that mimics how a human analyst approaches an unfamiliar database. Steps 1–4 run once at startup (cached). Steps 5–10 run per user question.

---

## Data

| File | Domain |
|---|---|
| `files/khach_hang.csv` | Customers |
| `files/don_hang.csv` | Orders |
| `files/doanh_thu_theo_thang.csv` | Monthly revenue aggregates |

---

## Pipeline Architecture

```
[STARTUP — run once, cache results]

Step 1: CATALOG
Step 2: SCHEMA DEEP DIVE  (parallel per table)
Step 3: VALUE PROFILING   (categorical/dimension columns only)
Step 4: RELATIONSHIP DISCOVERY

[PER QUESTION — run each time]

Step 5: QUESTION DECOMPOSITION
Step 6: TABLE + FIELD SELECTION
Step 7: SQL PLAN (pseudoSQL)
Step 8: SQL GENERATION
Step 9: EXECUTION + VALIDATION  (retry loop, max 3)
Step 10: ANALYSIS + OUTPUT
```

---

## Step-by-Step Specification

### Step 1 — CATALOG

**Tool:** `list_tables()`  
**Output:** list of table names  
**LLM task:** For each table name, infer domain from name alone.

```
"khach_hang"       → customers
"don_hang"         → orders
"doanh_thu_theo_thang" → monthly revenue aggregates
```

---

### Step 2 — SCHEMA DEEP DIVE

**Tool:** `describe_table(table_name)` → column names, types, null counts, row count  
**Run:** parallel for all tables  
**LLM task:** For each column, annotate:

- semantic role: `dimension | measure | id | date | status`
- likely join key: `yes | no`
- Vietnamese → English label

**Output example:**
```json
{
  "don_hang": {
    "Mã Đơn Hàng":       { "role": "id",        "join_key": false },
    "Mã Khách Hàng":     { "role": "id",        "join_key": true  },
    "Ngày Đặt Hàng":     { "role": "date",      "join_key": false },
    "Khu Vực":           { "role": "dimension", "join_key": false },
    "Thành Tiền (VNĐ)":  { "role": "measure",   "join_key": false },
    "Trạng Thái":        { "role": "status",    "join_key": false }
  }
}
```

---

### Step 3 — VALUE PROFILING

**Run:** only on `dimension` and `status` columns from Step 2  
**Tool per column type:**

| Column type | Query |
|---|---|
| categorical / status | `SELECT val, COUNT(*) GROUP BY val ORDER BY COUNT(*) DESC LIMIT 20` |
| numeric / measure | `SELECT MIN, MAX, AVG, STDDEV` |
| date | `SELECT MIN, MAX, COUNT(DISTINCT date)` |

**Output example:**
```
don_hang."Trạng Thái"        → ["Hoàn thành", "Đang giao", "Đã hủy"]
khach_hang."Loại Khách Hàng" → ["Doanh nghiệp", "Cá nhân"]
khach_hang."Hạng Khách Hàng" → ["Kim Cương", "Vàng", "Bạc", "Đồng"]
doanh_thu."Khu Vực"          → ["Hà Nội", "TP.HCM", "Đà Nẵng", ...]
```

This prevents LLM from hallucinating filter values ("Hanoi" vs "Hà Nội").

---

### Step 4 — RELATIONSHIP DISCOVERY

**Goal:** Find foreign keys and grouping overlaps between tables.  
**Method:** For each pair of tables, check columns with same name or overlapping value sets using a probe JOIN.

**Probe query:**
```sql
SELECT COUNT(*) as matched
FROM don_hang d
JOIN khach_hang k ON d."Mã Khách Hàng" = k."Mã Khách Hàng"
```

**Output — relationship graph:**
```
khach_hang."Mã Khách Hàng"  ←→  don_hang."Mã Khách Hàng"
  type: 1:many, match_rate: 95%

don_hang."Khu Vực"  ~  doanh_thu."Khu Vực"
  type: grouping overlap (not FK), shared dimension values
```

---

### Step 5 — QUESTION DECOMPOSITION

**Input:** user question + catalog + schema annotations + relationship graph  
**LLM task:** Break question into sub-questions, identify which tables/columns answer each.

**Example:**
```
Q: "Which customer segment generates most revenue in Hanoi?"

→ Q1: Where is revenue? → don_hang."Thành Tiền (VNĐ)"
→ Q2: Where is customer segment? → khach_hang."Hạng Khách Hàng"
→ Q3: How to filter Hanoi? → don_hang."Khu Vực" = 'Hà Nội'
→ Q4: How to link revenue to segment? → JOIN on "Mã Khách Hàng"
```

**Also output: ambiguity flags**
```
AMBIGUITY: "revenue" could mean:
  (a) don_hang."Thành Tiền (VNĐ)"  — order-level, granular
  (b) doanh_thu."Doanh Thu (VNĐ)"  — pre-aggregated monthly
→ Resolve: pick (a), note assumption in output
```

---

### Step 6 — TABLE + FIELD SELECTION

**LLM task:** Produce explicit selection plan as structured output.

```json
{
  "tables": ["don_hang", "khach_hang"],
  "fields": {
    "don_hang": ["Mã Khách Hàng", "Khu Vực", "Thành Tiền (VNĐ)"],
    "khach_hang": ["Mã Khách Hàng", "Hạng Khách Hàng"]
  },
  "joins": [
    {
      "type": "INNER",
      "left": "don_hang.\"Mã Khách Hàng\"",
      "right": "khach_hang.\"Mã Khách Hàng\""
    }
  ],
  "filters": ["don_hang.\"Khu Vực\" = 'Hà Nội'"],
  "aggregation": "SUM(\"Thành Tiền (VNĐ)\") GROUP BY \"Hạng Khách Hàng\"",
  "sort": "total_revenue DESC"
}
```

---

### Step 7 — SQL PLAN (pseudoSQL)

**Purpose:** Validate logic before committing to exact syntax. Cheap to catch errors here.  
**LLM task:** Write intent-level SQL with English aliases.

```sql
SELECT customer_segment, SUM(order_revenue) as total_revenue
FROM orders
INNER JOIN customers ON orders.customer_id = customers.customer_id
WHERE orders.region = 'Hanoi'
GROUP BY customer_segment
ORDER BY total_revenue DESC
```

---

### Step 8 — SQL GENERATION

**Input:** pseudoSQL plan + exact column names from Step 6  
**LLM task:** Translate to valid DuckDB SQL. Quote all Vietnamese column names with double-quotes.

```sql
SELECT
    k."Hạng Khách Hàng" AS segment,
    SUM(d."Thành Tiền (VNĐ)") AS total_revenue
FROM don_hang d
INNER JOIN khach_hang k ON d."Mã Khách Hàng" = k."Mã Khách Hàng"
WHERE d."Khu Vực" = 'Hà Nội'
GROUP BY k."Hạng Khách Hàng"
ORDER BY total_revenue DESC
```

---

### Step 9 — EXECUTION + VALIDATION

**Tool:** `execute_sql(sql)` → dataframe or error

**On error:** feed `(sql, error_message)` back to Step 8, retry max 3 times.

**Rule-based validation (not LLM):**

| Check | Signal | Likely cause |
|---|---|---|
| 0 rows returned | Wrong filter value | Check Step 3 profiled values |
| Revenue < 0 | Wrong column | Using cost column instead of revenue |
| Expected categories missing | JOIN type issue | Try LEFT JOIN instead of INNER |
| Row count = total table size | Missing GROUP BY | Logic error in Step 7 |

**On validation failure:** return to Step 5 with failure context.

---

### Step 10a — ANALYSIS (Text Agent)

**Input:** question + SQL + result dataframe (truncated to 50 rows if larger)  
**Output:** markdown text — direct answer + 3–5 key insights

### Step 10b — CHARTS (Text Agent)

**Input:** question + result dataframe schema + sample rows  
**Output:** executable Plotly Python code (string). Caller `exec()`s it.

### Step 10c — FOLLOW-UP QUESTIONS (Structured Agent)

**Input:** question + answer summary  
**Output:** `FollowUpQuestions` — list of 3–5 next questions

```python
class FollowUpQuestions(BaseModel):
    questions: list[str]
```

---

## Key Design Principles

| Principle | Reason |
|---|---|
| Steps 1–4 cached at startup | Discovery is expensive; reuse across all questions |
| Step 3 profiles actual values | Prevents LLM hallucinating filter values ("Hanoi" vs "Hà Nội") |
| Step 5 surfaces ambiguity explicitly | Don't silently pick wrong column |
| Step 7 pseudoSQL before real SQL | Catch join/grouping logic errors before syntax errors |
| Step 9 validation is rule-based | LLM bad at catching its own numeric errors |
| Step 9 retry feeds error back to Step 8 | SQL gen fails ~30% first try on complex queries |
| Result truncation | If >50 rows, pass summary stats + sample to Step 10 LLM, not full dataframe |

---

## Agent Types

| Step | Agent | Output type |
|---|---|---|
| 1–4 (startup) | Structured | Schema cache JSON |
| 5 — Decompose | Structured (`QuestionPlan`) | sub-questions + ambiguities |
| 6 — Select | Structured (`FieldSelection`) | tables + fields + joins |
| 7 — SQL Plan | Structured (`SqlPlan`) | pseudoSQL |
| 8 — SQL Gen | Structured (`SqlQuery`) | real DuckDB SQL |
| 9 — Validate | Rule-based (no LLM) | pass/fail |
| 10a — Analysis | Text Agent | answer + insights (markdown) |
| 10b — Charts | Text Agent | executable Plotly Python code |
| 10c — Follow-ups | Structured (`FollowUpQuestions`) | list of questions |

---

## LLM Model

Use `agno.models.openai.like.OpenAILike` with config from `.env`:

```
OPENAI_BASE_URL=...
OPENAI_API_KEY=...
OPENAI_MODEL_NAME=...
OPENAI_EXTRA_BODY=...   # optional JSON string
```

Loaded via `python-dotenv`. `OPENAI_EXTRA_BODY` parsed as JSON dict if set.

```python
from agno.models.openai.like import OpenAILike
import os, json
from dotenv import load_dotenv

load_dotenv()

def get_model():
    extra_body = os.getenv("OPENAI_EXTRA_BODY")
    return OpenAILike(
        id=os.getenv("OPENAI_MODEL_NAME"),
        base_url=os.getenv("OPENAI_BASE_URL"),
        api_key=os.getenv("OPENAI_API_KEY"),
        request_params=json.loads(extra_body) if extra_body else {},
    )
```

---

## Module Structure

```
csv-agents/
├── .env                          # OPENAI_BASE_URL, OPENAI_API_KEY, OPENAI_MODEL_NAME, OPENAI_EXTRA_BODY
├── files/
│   ├── khach_hang.csv
│   ├── don_hang.csv
│   └── doanh_thu_theo_thang.csv
│
├── models/
│   ├── schema_models.py          # ColumnAnnotation, TableSchema, RelationshipGraph
│   └── query_models.py           # QuestionPlan, FieldSelection, SqlPlan, SqlQuery, FollowUpQuestions
│
├── pipeline/
│   ├── startup/
│   │   ├── catalog.py            # Step 1
│   │   ├── schema.py             # Step 2
│   │   ├── profiler.py           # Step 3
│   │   └── relationships.py      # Step 4
│   └── query/
│       ├── decompose.py          # Step 5
│       ├── selector.py           # Step 6
│       ├── sql_plan.py           # Step 7
│       ├── sql_gen.py            # Step 8
│       ├── executor.py           # Step 9 (no LLM)
│       ├── analysis.py           # Step 10a — text Agent
│       ├── charts.py             # Step 10b — text Agent
│       └── followups.py          # Step 10c — structured Agent
│
├── cache/
│   └── schema_cache.json         # persisted Steps 1–4
│
├── db.py                         # DuckDB connection + CSV registration
├── llm.py                        # get_model() factory using .env
└── main.py                       # entry point
```

---

## Dependencies (uv add)

```
uv add agno duckdb python-dotenv pydantic plotly
```
