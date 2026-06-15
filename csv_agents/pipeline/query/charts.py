"""Step 10b — CHARTS: structured agent → Recharts-compatible ChartSpec list."""

import re
import unicodedata
from typing import Literal

import pandas as pd
from agno.agent import Agent
from pydantic import BaseModel

from csv_agents.concurrency import run_structured
from csv_agents.llm import get_model
from csv_agents.models.query_models import (
    CHART_TYPE,
    ChartDataKeys,
    ChartDetectionResult,
    ChartSpec,
    ChartsResult,
)
from csv_agents.pipeline.query.executor import ExecutionResult


class _LLMChartSpec(BaseModel):
    type: CHART_TYPE
    title: str
    description: str
    dataKeys: ChartDataKeys


class _LLMChartsResult(BaseModel):
    charts: list[_LLMChartSpec]


def _to_safe_key(name: str) -> str:
    nfkd = unicodedata.normalize("NFKD", name)
    ascii_str = nfkd.encode("ascii", "ignore").decode("ascii")
    safe = re.sub(r"[^a-zA-Z0-9]+", "_", ascii_str).strip("_").lower()
    return safe or "col"


def _build_alias_map(columns: list[str]) -> dict[str, str]:
    seen: dict[str, int] = {}
    result: dict[str, str] = {}
    for col in columns:
        alias = _to_safe_key(col)
        if alias in seen:
            seen[alias] += 1
            alias = f"{alias}_{seen[alias]}"
        else:
            seen[alias] = 0
        result[col] = alias
    return result


def _ensure_unique_x(
    records: list[dict], x_key: str, cat_aliases: list[str]
) -> list[dict]:
    """If x_key has duplicate values, combine all categorical columns into a composite label.

    Returns records with x_key values replaced by '<cat1> / <cat2> / ...' strings.
    """
    x_vals = [r.get(x_key) for r in records]
    if len(x_vals) == len(set(str(v) for v in x_vals)):
        return records  # already unique, no change

    # Build composite label from all categorical columns
    other_cats = [c for c in cat_aliases if c != x_key]
    if not other_cats:
        return records  # can't improve

    new_records = []
    for row in records:
        parts = [str(row.get(x_key, ""))] + [str(row.get(c, "")) for c in other_cats]
        composite = " / ".join(p for p in parts if p)
        new_records.append({**row, x_key: composite})
    return new_records


def _try_pivot(df: pd.DataFrame) -> pd.DataFrame | None:
    """If data is long-format (2 categorical + 1 numeric), pivot to wide for grouped bar.

    The column with FEWER unique values becomes the pivot series (columns).
    The column with MORE unique values becomes the row index (x-axis).
    Returns wide DataFrame or None if not applicable.
    """
    dtypes = {col: str(df[col].dtype) for col in df.columns}
    numeric_cols = [c for c, d in dtypes.items() if "int" in d or "float" in d]
    cat_cols = [c for c in df.columns if c not in numeric_cols]

    if len(cat_cols) != 2 or len(numeric_cols) != 1:
        return None

    val_col = numeric_cols[0]
    n0, n1 = df[cat_cols[0]].nunique(), df[cat_cols[1]].nunique()

    # group_col = fewer unique values (becomes column headers / series)
    # row_col   = more unique values (becomes x-axis labels)
    if n0 <= n1:
        group_col, row_col = cat_cols[0], cat_cols[1]
        n_groups, n_rows = n0, n1
    else:
        group_col, row_col = cat_cols[1], cat_cols[0]
        n_groups, n_rows = n1, n0

    # Only pivot if groups are few (≤8) and rows are meaningful (≥2)
    if n_groups > 8 or n_rows < 2:
        return None

    try:
        wide = df.pivot_table(index=row_col, columns=group_col, values=val_col, aggfunc="sum").reset_index()
        wide.columns.name = None
        wide.columns = [str(c) for c in wide.columns]
        return wide
    except Exception:
        return None


async def run_charts(
    question: str,
    result: ExecutionResult,
    detection: ChartDetectionResult | None = None,
) -> ChartsResult:
    """Step 10b: generate Recharts-compatible chart specs from query result."""
    if detection is not None and not detection.recommendations:
        return ChartsResult(charts=[])

    df = result.df.copy()

    # Attempt pivot for grouped bar/radar scenarios
    pivoted_df = _try_pivot(df)
    if pivoted_df is not None:
        df = pivoted_df

    columns = list(df.columns)
    dtypes = {col: str(df[col].dtype) for col in columns}

    alias_map = _build_alias_map(columns)
    safe_df = df.rename(columns=alias_map)
    data_records = safe_df.to_dict(orient="records")

    alias_info = "\n".join(f"  {orig!r} → {alias!r}" for orig, alias in alias_map.items())

    numeric_aliases = [
        alias_map[c] for c in columns
        if "int" in dtypes[c] or "float" in dtypes[c]
    ]
    categorical_aliases = [alias_map[c] for c in columns if alias_map[c] not in numeric_aliases]

    agent = Agent(
        model=get_model(),
        description=(
            "You are a data visualization expert. Generate Recharts chart specs "
            "to visualize a query result."
        ),
        output_schema=_LLMChartsResult,
    )

    if detection is not None:
        detected_types = ", ".join(r.chart_type for r in detection.recommendations)
        detection_context = (
            f"\nChart type analysis recommends: {detected_types}\n"
            + "\n".join(f"  - {r.chart_type}: {r.reason}" for r in detection.recommendations)
            + "\nGenerate one ChartSpec per recommended type.\n"
        )
    else:
        detected_types = "bar, line, pie, area, scatter, radar"
        detection_context = "Generate 1–3 ChartSpec objects.\n"

    prompt = (
        f"Question: {question}\n\n"
        f"Original columns → safe alias mapping:\n{alias_info}\n\n"
        f"Column dtypes (safe alias names): { {alias_map[c]: dtypes[c] for c in columns} }\n"
        f"Categorical aliases: {categorical_aliases}\n"
        f"Numeric aliases: {numeric_aliases}\n\n"
        f"Data records (using safe alias keys, {len(data_records)} rows):\n{data_records[:20]}\n\n"
        f"{detection_context}"
        "For each ChartSpec:\n"
        f"- type: choose from [{detected_types}]\n"
        "- dataKeys.x: safe alias for the category/label/x-axis column\n"
        "  * IMPORTANT: x values must be UNIQUE across all data rows. "
        "If the chosen x column has duplicate values (multiple rows share the same x), "
        "pick a different categorical column with unique values, or the system will "
        "auto-combine all categorical columns into a composite label.\n"
        "- dataKeys.y: list of safe alias(es) for numeric value column(s)\n"
        "  * For grouped bar: list ALL numeric aliases as y (one per group/series)\n"
        "  * For radar: list ALL numeric aliases as y\n"
        "  * For pie: list exactly ONE numeric alias as y\n"
        "  * For line/area: list numeric alias(es) as y\n"
        "- title and description: use the SAME language as the question\n"
        "IMPORTANT: dataKeys must use safe alias names (right side of mapping), "
        "NOT the original Vietnamese column names."
    )

    llm_result: _LLMChartsResult = await run_structured(agent, prompt)

    charts = []
    for c in llm_result.charts:
        # Ensure x-axis has unique labels (composite if needed)
        chart_data = _ensure_unique_x(data_records, c.dataKeys.x, categorical_aliases)
        is_normalized = False

        if c.type == "radar" and len(c.dataKeys.y) > 1:
            # Normalize each y column to 0–100 so different-scale metrics are comparable
            maxes = {}
            for key in c.dataKeys.y:
                vals = [row.get(key, 0) for row in chart_data]
                m = max((abs(float(v)) for v in vals if v is not None), default=1)
                maxes[key] = m or 1
            if max(maxes.values()) / min(maxes.values()) > 10:
                chart_data = [
                    {
                        **{k: v for k, v in row.items() if k not in c.dataKeys.y},
                        **{key: round(float(row.get(key, 0)) / maxes[key] * 100, 1) for key in c.dataKeys.y},
                    }
                    for row in chart_data
                ]
                is_normalized = True

        charts.append(ChartSpec(
            type=c.type,
            title=c.title,
            description=c.description,
            data=chart_data,
            dataKeys=c.dataKeys,
            normalized=is_normalized,
        ))

    return ChartsResult(charts=charts)
