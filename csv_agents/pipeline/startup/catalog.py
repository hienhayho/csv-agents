"""Step 1 — CATALOG: list tables and infer domain from name."""

from agno.agent import Agent
from pydantic import BaseModel, Field

from csv_agents.concurrency import run_structured
from csv_agents.db import get_connection, list_table_names
from csv_agents.llm import get_model


class TableDomain(BaseModel):
    table_name: str
    domain: str = Field(description="Inferred domain in English, e.g. 'customers', 'orders'")
    description: str = Field(description="One sentence describing what this table likely contains")


class CatalogResult(BaseModel):
    tables: list[TableDomain]
    row_counts: dict[str, int] = Field(default_factory=dict)


def _fetch_row_counts(table_names: list[str]) -> dict[str, int]:
    con = get_connection()
    return {
        name: con.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]
        for name in table_names
    }


async def run_catalog() -> CatalogResult:
    """Step 1: infer domain for each registered table from its name alone."""
    table_names = list_table_names()

    row_counts = _fetch_row_counts(table_names)

    agent = Agent(
        model=get_model(),
        description="You are a database analyst. Infer the domain and purpose of database tables from their names.",
        output_schema=CatalogResult,
    )

    prompt = (
        f"Given these database table names: {', '.join(table_names)}\n"
        "For each table, infer its domain (e.g. 'customers', 'orders', 'monthly_revenue') "
        "and write one sentence describing what it likely contains. "
        "The tables contain Vietnamese business data. "
        "Set row_counts to an empty dict {}."
    )

    result: CatalogResult = await run_structured(agent, prompt)
    result.row_counts = row_counts
    return result
