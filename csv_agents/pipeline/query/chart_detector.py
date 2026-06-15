"""Step 10b-pre — CHART DETECTOR: analyze result shape → recommend chart types."""

from agno.agent import Agent

from csv_agents.concurrency import run_structured
from csv_agents.llm import get_model
from csv_agents.models.query_models import ChartDetectionResult, ChartTypeRecommendation
from csv_agents.pipeline.query.executor import ExecutionResult


def _scale_ratio(df, numeric_cols: list[str]) -> float:
    """Return ratio of largest max to smallest max across numeric cols (ignoring zeros)."""
    maxes = []
    for c in numeric_cols:
        m = df[c].abs().max()
        if m and m > 0:
            maxes.append(float(m))
    if len(maxes) < 2:
        return 1.0
    return max(maxes) / min(maxes)


def _hard_rules(result: ExecutionResult, recs: list[ChartTypeRecommendation]) -> list[ChartTypeRecommendation]:
    """Apply Python-enforced guardrails after LLM recommendation."""
    row_count = len(result.df)
    dtypes = {col: str(result.df[col].dtype) for col in result.df.columns}
    numeric_cols = [c for c, d in dtypes.items() if "int" in d or "float" in d]

    filtered = []
    for r in recs:
        # Pie with too many slices → replace with bar
        if r.chart_type == "pie" and row_count > 8:
            filtered.append(ChartTypeRecommendation(
                chart_type="bar",
                reason=f"Too many categories ({row_count}) for pie; bar chart used instead.",
            ))
            continue
        # Radar needs ≥2 numeric cols
        if r.chart_type == "radar" and len(numeric_cols) < 2:
            continue
        # Radar with wildly different scales (>100x) → drop
        if r.chart_type == "radar" and _scale_ratio(result.df, numeric_cols) > 100:
            continue
        # Bar with >15 rows and long labels → switch to horizontal bar (handled in frontend)
        # but keep as bar type; frontend auto-switches layout
        filtered.append(r)

    # Deduplicate by chart_type, preserve order
    seen: set[str] = set()
    result_recs: list[ChartTypeRecommendation] = []
    for r in filtered:
        if r.chart_type not in seen:
            seen.add(r.chart_type)
            result_recs.append(r)

    return result_recs


async def run_chart_detector(question: str, result: ExecutionResult) -> ChartDetectionResult:
    """Inspect query result shape and recommend 1–3 chart types before generation."""
    columns = list(result.df.columns)
    dtypes = {col: str(result.df[col].dtype) for col in columns}
    row_count = len(result.df)
    sample = result.df.head(5).to_dict(orient="records")

    numeric_cols = [c for c, d in dtypes.items() if "int" in d or "float" in d]
    categorical_cols = [c for c in columns if c not in numeric_cols]

    agent = Agent(
        model=get_model(),
        description=(
            "You are a data visualization expert. Analyze query result shape "
            "and recommend the best chart types to visualize it."
        ),
        output_schema=ChartDetectionResult,
    )

    prompt = (
        f"Question: {question}\n\n"
        f"Result shape: {row_count} rows × {len(columns)} columns\n"
        f"Columns: {columns}\n"
        f"Dtypes: {dtypes}\n"
        f"Numeric columns: {numeric_cols}\n"
        f"Categorical columns: {categorical_cols}\n"
        f"Sample (first 5 rows): {sample}\n\n"
        "Recommend 1–3 chart types from: bar, line, pie, area, scatter, radar.\n\n"
        "Rules:\n"
        "- bar: compare values across categories; also use for GROUPED comparison "
        "(e.g. product × city) — data will be pivoted automatically\n"
        "- line: time-series or ordered sequence trends\n"
        "- pie: proportions/share/ratio — when ≤8 rows; works even with multiple numeric cols "
        "(LLM will pick the most relevant one as y); "
        "STRONGLY prefer pie when question contains words like: "
        "tỷ trọng, tỷ lệ, proportion, share, percentage, chiếm, phân bổ\n"
        "- area: cumulative or stacked trends over time\n"
        "- scatter: correlation between exactly 2 numeric columns\n"
        "- radar: multi-metric comparison across a few categories (2+ numeric cols, ≤10 rows)\n\n"
        "Hard rules:\n"
        "- 1 row → return empty list (no chart)\n"
        "- date/time column present → prefer line or area\n"
        "- >8 rows → never recommend pie\n"
        "- question asks proportion/share/tỷ trọng + ≤8 rows → pie is best even with multiple numeric cols\n"
        "- 2 categorical + 1 numeric → grouped bar (data will be pivoted to wide format)\n"
        "- 2+ numeric cols + categories, no proportion intent → consider bar + radar\n"
        "Give a brief reason for each recommendation."
    )

    llm_result = await run_structured(agent, prompt)
    filtered = _hard_rules(result, llm_result.recommendations)
    return ChartDetectionResult(recommendations=filtered)
