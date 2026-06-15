"""Step 9 — EXECUTION + VALIDATION: run SQL, validate result, retry on failure."""

import asyncio
from dataclasses import dataclass

import pandas as pd

from csv_agents.db import get_connection
from csv_agents.models.query_models import FieldSelection, SqlPlan, SqlQuery
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.query.sql_gen import run_sql_gen

MAX_RETRIES = 3
MAX_ROWS_TO_ANALYSIS = 50


@dataclass
class ExecutionResult:
    sql: str
    df: pd.DataFrame
    truncated: bool


class ExecutionError(Exception):
    pass


def _validate(df: pd.DataFrame, selection: FieldSelection) -> str | None:
    """Rule-based validation. Returns error string if invalid, None if ok."""
    if df.empty:
        return (
            "Query returned 0 rows. Possible causes: filter value mismatch "
            "(check exact string values from profiled data), or wrong join type. "
            "Try relaxing filters or switching INNER JOIN to LEFT JOIN."
        )

    if selection.aggregation:
        total_rows_per_table = None
        # If ungrouped row count equals a full table scan, GROUP BY likely missing
        # (heuristic: aggregation specified but result has suspiciously many rows)
        if len(df) > 500:
            return (
                f"Aggregation query returned {len(df)} rows which seems too many. "
                "Check that GROUP BY is present and correct."
            )

    for col in df.columns:
        if pd.api.types.is_numeric_dtype(df[col]):
            if (df[col] < 0).any():
                return (
                    f"Column '{col}' contains negative values. "
                    "Possible wrong column selected (e.g. cost instead of revenue)."
                )

    return None


def _execute_sync(sql: str) -> pd.DataFrame:
    con = get_connection()
    return con.execute(sql).df()


async def run_executor(
    question: str,
    selection: FieldSelection,
    plan: SqlPlan,
    sql_query: SqlQuery,
    cache: SchemaCache,
) -> ExecutionResult:
    """Step 9: execute SQL, validate, retry up to MAX_RETRIES on error or bad result."""
    loop = asyncio.get_event_loop()
    current_sql = sql_query

    last_error: str | None = None

    for attempt in range(1, MAX_RETRIES + 1):
        # Execute in thread (DuckDB not async-native)
        try:
            df: pd.DataFrame = await loop.run_in_executor(
                None, _execute_sync, current_sql.sql
            )
        except Exception as e:
            last_error = f"SQL execution error: {e}"
            print(f"  [executor] attempt {attempt} failed: {last_error}")
            if attempt < MAX_RETRIES:
                current_sql = await run_sql_gen(
                    question, selection, plan, cache, error_feedback=last_error
                )
            continue

        # Validate result
        validation_error = _validate(df, selection)
        if validation_error:
            last_error = validation_error
            print(f"  [executor] attempt {attempt} validation failed: {last_error}")
            if attempt < MAX_RETRIES:
                current_sql = await run_sql_gen(
                    question, selection, plan, cache, error_feedback=last_error
                )
            continue

        # Success
        truncated = len(df) > MAX_ROWS_TO_ANALYSIS
        return ExecutionResult(
            sql=current_sql.sql,
            df=df.head(MAX_ROWS_TO_ANALYSIS) if truncated else df,
            truncated=truncated,
        )

    raise ExecutionError(
        f"SQL execution failed after {MAX_RETRIES} attempts. Last error: {last_error}"
    )
