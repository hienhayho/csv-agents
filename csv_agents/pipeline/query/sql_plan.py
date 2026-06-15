"""Step 7 — SQL PLAN: generate pseudoSQL to validate logic before real SQL."""

from agno.agent import Agent

from csv_agents.concurrency import run_structured
from csv_agents.llm import get_model
from csv_agents.models.query_models import FieldSelection, SqlPlan
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.query.context import build_schema_context


async def run_sql_plan(
    question: str,
    selection: FieldSelection,
    cache: SchemaCache,
) -> SqlPlan:
    """Step 7: produce pseudoSQL with English aliases to validate join/aggregation logic."""
    schema_ctx = build_schema_context(cache)

    joins_str = "\n".join(
        f"  {j.join_type} JOIN on {j.left} = {j.right}"
        for j in selection.joins
    ) or "  none"

    fields_str = "\n".join(
        f"  {table}: {', '.join(cols)}"
        for table, cols in selection.fields.items()
    )

    agent = Agent(
        model=get_model(),
        description=(
            "You are a SQL architect. Write a pseudoSQL query using plain English aliases "
            "to express the intent of a data question before converting to real SQL. "
            "Focus on logical correctness of joins, filters, and aggregations."
        ),
        output_schema=SqlPlan,
    )

    prompt = (
        f"Database schema:\n{schema_ctx}\n\n"
        f"Question: {question}\n\n"
        f"Selected tables and fields:\n{fields_str}\n\n"
        f"Joins:\n{joins_str}\n\n"
        f"Filters: {selection.filters}\n"
        f"Aggregation: {selection.aggregation}\n"
        f"Sort: {selection.sort}\n\n"
        "Write a pseudoSQL query using short English aliases (e.g. 'customer_segment', "
        "'total_revenue', 'region') instead of exact Vietnamese column names. "
        "The pseudoSQL should clearly show: SELECT, FROM, JOIN, WHERE, GROUP BY, ORDER BY. "
        "Also write a one-sentence explanation of the logic."
    )

    return await run_structured(agent, prompt)
