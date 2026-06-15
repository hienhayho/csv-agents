"""Step 3 — VALUE PROFILING: fill sample_values / numeric stats per column (no LLM)."""

import asyncio

from csv_agents.concurrency import gather_with_progress
from csv_agents.db import get_connection
from csv_agents.models.schema_models import ColumnAnnotation, TableSchema


def _profile_column_sync(con, table: str, col: ColumnAnnotation) -> ColumnAnnotation:
    quoted = f'"{col.name}"'

    if col.role in ("dimension", "status", "id"):
        rows = con.execute(
            f"SELECT {quoted}::VARCHAR AS val, COUNT(*) AS cnt "
            f"FROM {table} "
            f"WHERE {quoted} IS NOT NULL "
            f"GROUP BY {quoted} "
            f"ORDER BY cnt DESC "
            f"LIMIT 20"
        ).fetchall()
        col.sample_values = [str(r[0]) for r in rows]

    elif col.role == "measure":
        row = con.execute(
            f"SELECT "
            f"  MIN({quoted})::VARCHAR, "
            f"  MAX({quoted})::VARCHAR, "
            f"  ROUND(AVG(TRY_CAST({quoted} AS DOUBLE)), 2)::VARCHAR "
            f"FROM {table}"
        ).fetchone()
        if row and len(row) >= 2:
            col.min_value = str(row[0]) if row[0] is not None else None
            col.max_value = str(row[1]) if row[1] is not None else None
            col.avg_value = str(row[2]) if len(row) > 2 and row[2] is not None else None

    elif col.role == "date":
        row = con.execute(
            f"SELECT MIN({quoted})::VARCHAR, MAX({quoted})::VARCHAR FROM {table}"
        ).fetchone()
        if row and len(row) >= 2:
            col.min_value = str(row[0]) if row[0] is not None else None
            col.max_value = str(row[1]) if row[1] is not None else None

    return col


def _profile_table_sync(table: TableSchema) -> TableSchema:
    """Profile all columns in one table sequentially (single DuckDB connection, no races)."""
    con = get_connection()
    table.columns = [
        _profile_column_sync(con, table.table_name, col)
        for col in table.columns
    ]
    return table


async def run_profiler(tables: list[TableSchema]) -> list[TableSchema]:
    """Step 3: profile all tables concurrently via thread executor (pure DuckDB, no LLM)."""
    loop = asyncio.get_event_loop()
    return await gather_with_progress(
        *[loop.run_in_executor(None, _profile_table_sync, t) for t in tables],
        desc="value profiling",
    )
