"""Step 2 — SCHEMA DEEP DIVE: describe + annotate columns for all tables (parallel LLM calls)."""

import asyncio

from agno.agent import Agent
from pydantic import BaseModel

from csv_agents.concurrency import gather_with_progress, run_structured
from csv_agents.db import get_connection, list_table_names
from csv_agents.llm import get_model
from csv_agents.models.schema_models import ColumnAnnotation, TableSchema


class _ColumnAnnotationBatch(BaseModel):
    columns: list[ColumnAnnotation]


def _fetch_all_raw_schemas() -> dict[str, tuple[str, str, int]]:
    """Fetch DESCRIBE + sample + row_count for all tables in main thread (DuckDB not thread-safe)."""
    con = get_connection()
    result = {}
    for name in list_table_names():
        cols = con.execute(f"DESCRIBE {name}").df().to_string(index=False)
        sample = con.execute(f"SELECT * FROM {name} LIMIT 3").df().to_string(index=False)
        row_count = con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        result[name] = (cols, sample, row_count)
    return result


async def _annotate_table(
    table_name: str,
    domain: str,
    cols_text: str,
    sample_text: str,
    row_count: int,
) -> TableSchema:
    agent = Agent(
        model=get_model(),
        description=(
            "You are a data analyst. Annotate database table columns with their semantic role, "
            "whether they are join keys, and an English label. The data is Vietnamese business data."
        ),
        output_schema=_ColumnAnnotationBatch,
    )

    prompt = (
        f"Table: {table_name} (domain: {domain}, {row_count} rows)\n\n"
        f"Columns:\n{cols_text}\n\n"
        f"Sample rows:\n{sample_text}\n\n"
        "For each column annotate:\n"
        "- name: exact column name as shown\n"
        "- dtype: data type as shown\n"
        "- role: one of dimension | measure | id | date | status\n"
        "- is_join_key: true if this column is likely used to join tables\n"
        "- english_label: short English translation of the column name\n"
        "- sample_values: leave as empty list []\n"
        "- min_value, max_value, avg_value: leave as null\n"
    )

    batch: _ColumnAnnotationBatch = await run_structured(agent, prompt)
    return TableSchema(
        table_name=table_name,
        row_count=row_count,
        domain=domain,
        columns=batch.columns,
    )


async def run_schema(catalog_domains: dict[str, str]) -> list[TableSchema]:
    """Step 2: fetch schemas synchronously, then annotate all tables concurrently via LLM."""
    raw_schemas = _fetch_all_raw_schemas()

    tasks = [
        _annotate_table(
            name,
            catalog_domains.get(name, name),
            *raw_schemas[name],
        )
        for name in list_table_names()
    ]
    return await gather_with_progress(*tasks, desc="schema annotation")
