"""Step 5 — QUESTION DECOMPOSITION: break question into sub-questions mapped to tables/columns."""

from agno.agent import Agent

from csv_agents.concurrency import run_structured
from csv_agents.llm import get_model
from csv_agents.models.query_models import QuestionPlan
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.query.context import build_schema_context


async def run_decompose(question: str, cache: SchemaCache, history_ctx: str = "") -> QuestionPlan:
    """Step 5: decompose user question into sub-questions, surface ambiguities."""
    schema_ctx = build_schema_context(cache)

    agent = Agent(
        model=get_model(),
        description=(
            "You are a data analyst. Break down a user's business question into atomic "
            "sub-questions, each mapped to a specific table and column in the database. "
            "Identify ambiguities where multiple columns could answer the same need, "
            "and state your assumptions when you resolve them."
        ),
        output_schema=QuestionPlan,
    )

    history_section = f"{history_ctx}\n\n" if history_ctx else ""

    prompt = (
        f"{history_section}"
        f"Database schema:\n{schema_ctx}\n\n"
        f"Current question: {question}\n\n"
        "Decompose the question into sub-questions. For each sub-question:\n"
        "- question: the atomic question\n"
        "- target_table: exact table name from schema\n"
        "- target_column: exact column name from schema\n\n"
        "Also list:\n"
        "- ambiguities: cases where multiple columns/tables could answer the same need "
        "(e.g. 'revenue' could be don_hang.\"Thành Tiền (VNĐ)\" OR doanh_thu.\"Doanh Thu (VNĐ)\")\n"
        "- assumptions: which ambiguity you resolved and why "
        "(e.g. 'Using order-level revenue for granularity')\n\n"
        "Use conversation history to resolve pronouns or references to prior answers "
        "(e.g. 'that product', 'those customers', 'the same region'). "
        "Use exact Vietnamese column names from the schema."
    )

    return await run_structured(agent, prompt)
