"""Step 6 — TABLE + FIELD SELECTION: produce explicit tables, fields, joins, filters, aggregation."""

from agno.agent import Agent

from csv_agents.concurrency import run_structured
from csv_agents.llm import get_model
from csv_agents.models.query_models import FieldSelection, QuestionPlan
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.query.context import build_schema_context


async def run_selector(
    question: str,
    plan: QuestionPlan,
    cache: SchemaCache,
) -> FieldSelection:
    """Step 6: translate question plan into explicit table/field/join/filter/aggregation spec."""
    schema_ctx = build_schema_context(cache)

    sub_q_str = "\n".join(
        f"  - {sq.question} → {sq.target_table}.{sq.target_column}"
        for sq in plan.sub_questions
    )
    assumptions_str = "\n".join(f"  - {a}" for a in plan.assumptions) or "  none"
    ambiguities_str = "\n".join(f"  - {a}" for a in plan.ambiguities) or "  none"

    agent = Agent(
        model=get_model(),
        description=(
            "You are a SQL architect. Given a decomposed question plan and a database schema, "
            "produce an explicit selection spec: which tables to use, which fields, "
            "how to join them, what filters to apply, and how to aggregate."
        ),
        output_schema=FieldSelection,
    )

    prompt = (
        f"Database schema:\n{schema_ctx}\n\n"
        f"Original question: {question}\n\n"
        f"Sub-questions:\n{sub_q_str}\n\n"
        f"Assumptions already made:\n{assumptions_str}\n\n"
        f"Ambiguities (for reference):\n{ambiguities_str}\n\n"
        "Produce a FieldSelection with:\n"
        "- tables: list of table names to query\n"
        "- fields: dict mapping each table name to list of exact column names needed\n"
        "- joins: list of joins, each with join_type (INNER|LEFT|RIGHT), "
        "left ('table.\"column\"'), right ('table.\"column\"')\n"
        "- filters: list of SQL WHERE conditions as strings "
        "(e.g. [\"don_hang.\\\"Khu Vực\\\" = 'Hà Nội'\"])\n"
        "- aggregation: GROUP BY + aggregate function as a string "
        "(e.g. \"SUM(\\\"Thành Tiền (VNĐ)\\\") GROUP BY \\\"Hạng Khách Hàng\\\"\"), "
        "or empty string if no aggregation needed\n"
        "- sort: ORDER BY clause as a string (e.g. \"total_revenue DESC\"), "
        "or empty string if no sort needed\n\n"
        "Use exact Vietnamese column names from the schema. "
        "Quote column names with double quotes in filter/aggregation/sort strings."
    )

    return await run_structured(agent, prompt)
