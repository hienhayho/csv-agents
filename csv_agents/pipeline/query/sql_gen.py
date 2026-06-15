"""Step 8 — SQL GENERATION: translate pseudoSQL + field selection into real DuckDB SQL."""

from agno.agent import Agent

from csv_agents.concurrency import run_structured
from csv_agents.llm import get_model
from csv_agents.models.query_models import FieldSelection, SqlPlan, SqlQuery
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.query.context import build_schema_context


async def run_sql_gen(
    question: str,
    selection: FieldSelection,
    plan: SqlPlan,
    cache: SchemaCache,
    error_feedback: str | None = None,
) -> SqlQuery:
    """Step 8: generate real DuckDB SQL from pseudoSQL plan and field selection.

    error_feedback: previous execution error string, passed on retry.
    """
    schema_ctx = build_schema_context(cache)

    fields_str = "\n".join(
        f"  {table}: {', '.join(cols)}"
        for table, cols in selection.fields.items()
    )

    joins_str = "\n".join(
        f"  {j.join_type} JOIN on {j.left} = {j.right}"
        for j in selection.joins
    ) or "  none"

    # Build explicit alias → column ownership map to prevent misattribution
    alias_map_lines = []
    for table, cols in selection.fields.items():
        alias = table[0]  # first letter as alias
        for col in cols:
            alias_map_lines.append(f'  {alias}."{col}"  ← from table {table}')
    alias_ownership = "\n".join(alias_map_lines)

    retry_block = (
        f"\n\nPrevious SQL failed with this error:\n{error_feedback}\n\n"
        "Fix instructions:\n"
        "- If 'Referenced column X not found in FROM clause': "
        "you used X without a table alias prefix, or X belongs to a different table. "
        "Check the schema above for which table owns that column and prefix it with the correct alias.\n"
        "- If 'syntax error' or 'UNION': rewrite using JOIN, not UNION.\n"
        "- If 'no such table': check exact table names from the schema.\n"
        "Rewrite the ENTIRE SQL from scratch — do not patch the old one.\n"
        if error_feedback
        else ""
    )

    agent = Agent(
        model=get_model(),
        description=(
            "You are a DuckDB SQL expert. Translate a pseudoSQL plan into valid, "
            "executable DuckDB SQL using exact Vietnamese column names from the schema."
        ),
        output_schema=SqlQuery,
    )

    prompt = (
        f"Database schema:\n{schema_ctx}\n\n"
        f"Question: {question}\n\n"
        f"PseudoSQL plan:\n{plan.pseudosql}\n\n"
        f"Selected tables and fields:\n{fields_str}\n\n"
        f"Column ownership (use EXACT alias prefix shown):\n{alias_ownership}\n\n"
        f"Joins:\n{joins_str}\n\n"
        f"Filters: {selection.filters}\n"
        f"Aggregation: {selection.aggregation}\n"
        f"Sort: {selection.sort}\n"
        f"{retry_block}\n\n"
        "Rules — follow EXACTLY:\n"
        "1. Use exact Vietnamese column names from the schema (check schema above for spelling)\n"
        "2. Wrap ALL column names in double quotes: alias.\"column name\"\n"
        "3. ALWAYS qualify every column with its table alias — never write bare \"column name\" "
        "without alias prefix, even in SELECT and GROUP BY\n"
        "4. Use short table aliases (first letter of table name, e.g. k for khach_hang, "
        "d for don_hang, s for san_pham)\n"
        "5. Never use UNION or UNION ALL — use JOIN instead\n"
        "6. When joining, make sure every column in SELECT/WHERE/GROUP BY "
        "exists in the table it is aliased to (check schema)\n"
        "7. Add LIMIT 100 unless the query has GROUP BY aggregation\n"
        "8. Output only the sql field and a brief explanation\n"
        "9. The sql must run in DuckDB with no modifications\n"
    )

    return await run_structured(agent, prompt)
