"""FastAPI application — /upload, /chat, serves Vite build."""

import asyncio
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import Cookie, FastAPI, HTTPException, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from csv_agents.concurrency import init_semaphore
from csv_agents.db import init_connection
from csv_agents.models.query_models import ChartSpec, ChartsResult
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.query.analysis import run_analysis
from csv_agents.pipeline.query.chart_detector import run_chart_detector
from csv_agents.pipeline.query.charts import run_charts
from csv_agents.pipeline.query.decompose import run_decompose
from csv_agents.pipeline.query.executor import ExecutionError, run_executor
from csv_agents.pipeline.query.followups import run_followups
from csv_agents.pipeline.query.selector import run_selector
from csv_agents.pipeline.query.sql_gen import run_sql_gen
from csv_agents.pipeline.query.sql_plan import run_sql_plan
from csv_agents.pipeline.startup.runner import run_startup

UPLOADS_DIR = Path(__file__).parent.parent / "uploads"
DIST_DIR = Path(__file__).parent.parent / "frontend" / "dist"


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

@dataclass
class SessionState:
    file_paths: list[Path] = field(default_factory=list)
    schema_cache: SchemaCache | None = None


_sessions: dict[str, SessionState] = {}


def _get_session(session_id: str) -> SessionState:
    if session_id not in _sessions:
        _sessions[session_id] = SessionState()
    return _sessions[session_id]


# ---------------------------------------------------------------------------
# App lifecycle
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_semaphore(5)
    UPLOADS_DIR.mkdir(exist_ok=True)
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
    allow_credentials=True,
)


# ---------------------------------------------------------------------------
# Request / response models
# ---------------------------------------------------------------------------

class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str


class ChatRequest(BaseModel):
    question: str
    file_paths: list[str]
    chat_history: list[ChatMessage] = []


class ChatResponse(BaseModel):
    answer: str
    charts: list[ChartSpec]
    follow_up_questions: list[str]
    sql: str


def _format_history(history: list[ChatMessage]) -> str:
    user_msgs = [m for m in history if m.role == "user"]
    if not user_msgs:
        return ""
    lines = ["Previous user questions (oldest first):"]
    for msg in user_msgs:
        lines.append(f"  - {msg.content}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.post("/upload")
async def upload_files(
    files: list[UploadFile],
    response: Response,
    session_id: str | None = Cookie(default=None),
):
    if not session_id:
        session_id = str(uuid.uuid4())
        response.set_cookie("session_id", session_id, samesite="lax")

    session = _get_session(session_id)
    session_dir = UPLOADS_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)

    saved: list[str] = []
    for f in files:
        if not f.filename or not f.filename.endswith(".csv"):
            raise HTTPException(400, f"Only .csv files accepted, got: {f.filename}")
        dest = session_dir / f.filename
        dest.write_bytes(await f.read())
        saved.append(str(dest))

    # New upload → reset schema cache so it gets rebuilt
    session.file_paths = [Path(p) for p in saved]
    session.schema_cache = None

    return {"file_paths": saved, "session_id": session_id}


@app.post("/chat", response_model=ChatResponse)
async def chat(
    req: ChatRequest,
    response: Response,
    session_id: str | None = Cookie(default=None),
):
    if not session_id:
        session_id = str(uuid.uuid4())
        response.set_cookie("session_id", session_id, samesite="lax")

    session = _get_session(session_id)

    file_paths = [Path(p) for p in req.file_paths]
    if not file_paths:
        raise HTTPException(400, "No file_paths provided.")

    # Re-register DuckDB views (idempotent)
    init_connection(file_paths)

    # Build schema cache once per session / file set
    if session.schema_cache is None:
        try:
            session.schema_cache = await asyncio.wait_for(
                run_startup(cache_file=None), timeout=180
            )
        except asyncio.TimeoutError:
            raise HTTPException(504, "Schema analysis timed out.")

    cache = session.schema_cache
    history_ctx = _format_history(req.chat_history)

    def _log(step: str, detail: str = "") -> None:
        print(f"\n{'='*60}\n[{step}] {detail}\n{'='*60}")

    _log("STEP 5 – DECOMPOSE", f"question: {req.question}")
    try:
        plan = await run_decompose(req.question, cache, history_ctx)
        _log("STEP 5 result", f"sub_questions: {[sq.question for sq in plan.sub_questions]}\nassumptions: {plan.assumptions}\nambiguities: {plan.ambiguities}")

        _log("STEP 6 – SELECTOR")
        selection = await run_selector(req.question, plan, cache)
        _log("STEP 6 result", f"tables: {selection.tables}\nfields: {selection.fields}\njoins: {[(j.join_type, j.left, j.right) for j in selection.joins]}\nfilters: {selection.filters}\naggregation: {selection.aggregation}\nsort: {selection.sort}")

        _log("STEP 7 – SQL PLAN")
        sql_plan = await run_sql_plan(req.question, selection, cache)
        _log("STEP 7 result", f"pseudosql:\n{sql_plan.pseudosql}\nexplanation: {sql_plan.explanation}")

        _log("STEP 8 – SQL GEN")
        sql_query = await run_sql_gen(req.question, selection, sql_plan, cache)
        _log("STEP 8 result", f"sql:\n{sql_query.sql}\nexplanation: {sql_query.explanation}")

        _log("STEP 9 – EXECUTOR")
        result = await run_executor(req.question, selection, sql_plan, sql_query, cache)
        _log("STEP 9 result", f"shape: {result.df.shape}, truncated: {result.truncated}\n{result.df.head(5).to_string()}")

    except ExecutionError as e:
        raise HTTPException(500, str(e))

    _log("STEP 10b-pre – CHART DETECTOR")
    detection = await run_chart_detector(req.question, result)
    _log("STEP 10b-pre result", f"recommendations: {[(r.chart_type, r.reason) for r in detection.recommendations]}")

    _log("STEP 10 – ANALYSIS + CHARTS + FOLLOWUPS (parallel)")
    analysis, charts_result, followups = await asyncio.gather(
        run_analysis(req.question, result, history_ctx),
        run_charts(req.question, result, detection),
        run_followups(req.question, result, "", cache, history_ctx),
    )
    _log("STEP 10a result", f"answer (first 200 chars): {analysis[:200]}")
    _log("STEP 10b result", f"charts: {[(c.type, c.dataKeys.x, c.dataKeys.y) for c in charts_result.charts]}")
    _log("STEP 10c result", f"followups: {followups.questions}")

    return ChatResponse(
        answer=analysis,
        charts=charts_result.charts,
        follow_up_questions=followups.questions,
        sql=result.sql,
    )


# ---------------------------------------------------------------------------
# Serve Vite build
# ---------------------------------------------------------------------------

if DIST_DIR.exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        return FileResponse(DIST_DIR / "index.html")
