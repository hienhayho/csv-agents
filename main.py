"""Entry point — CLI with --files, --cache-file, --question flags."""

import asyncio
import argparse
import json
from pathlib import Path

from csv_agents.concurrency import init_semaphore, gather_with_progress
from csv_agents.db import init_connection
from csv_agents.pipeline.startup.runner import run_startup
from csv_agents.pipeline.query.decompose import run_decompose
from csv_agents.pipeline.query.selector import run_selector
from csv_agents.pipeline.query.sql_plan import run_sql_plan
from csv_agents.pipeline.query.sql_gen import run_sql_gen
from csv_agents.pipeline.query.executor import run_executor, ExecutionError
from csv_agents.pipeline.query.analysis import run_analysis
from csv_agents.pipeline.query.charts import run_charts, save_chart
from csv_agents.pipeline.query.followups import run_followups


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="CSV Agent System")
    p.add_argument("--files", nargs="+", required=True, type=Path)
    p.add_argument("--cache-file", type=Path, default=None)
    p.add_argument("--max-concurrency", type=int, default=5)
    p.add_argument("--question", type=str, default=None)
    p.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="Directory to save chart PNGs (default: output/)",
    )
    return p.parse_args()


async def main() -> None:
    args = parse_args()

    init_semaphore(args.max_concurrency)
    init_connection(args.files)

    schema_cache = await run_startup(cache_file=args.cache_file)

    print("\n[ready] Schema cache loaded:")
    for t in schema_cache.tables:
        print(f"  {t.table_name} ({t.domain}) — {t.row_count} rows, {len(t.columns)} columns")
    print(f"  {len(schema_cache.relationships)} relationships discovered")

    if not args.question:
        return

    print(f"\n[step 5] Decomposing: {args.question!r}")
    plan = await run_decompose(args.question, schema_cache)
    print(f"  sub-questions: {len(plan.sub_questions)}")
    for sq in plan.sub_questions:
        print(f"    - {sq.question} → {sq.target_table}.{sq.target_column}")
    if plan.ambiguities:
        print("  ambiguities:")
        for a in plan.ambiguities:
            print(f"    ! {a}")
    if plan.assumptions:
        print("  assumptions:")
        for a in plan.assumptions:
            print(f"    ✓ {a}")

    print(f"\n[step 6] Selecting fields...")
    selection = await run_selector(args.question, plan, schema_cache)
    print(f"  tables: {selection.tables}")
    print(f"  fields: {json.dumps(selection.fields, ensure_ascii=False, indent=4)}")
    if selection.joins:
        print("  joins:")
        for j in selection.joins:
            print(f"    {j.join_type}: {j.left} = {j.right}")
    if selection.filters:
        print(f"  filters: {selection.filters}")
    if selection.aggregation:
        print(f"  aggregation: {selection.aggregation}")
    if selection.sort:
        print(f"  sort: {selection.sort}")

    print(f"\n[step 7] Generating SQL plan...")
    sql_plan = await run_sql_plan(args.question, selection, schema_cache)
    print(f"  {sql_plan.explanation}")
    print(f"  pseudoSQL:\n{sql_plan.pseudosql}")

    print(f"\n[step 8] Generating DuckDB SQL...")
    sql_query = await run_sql_gen(args.question, selection, sql_plan, schema_cache)
    print(f"  {sql_query.explanation}")
    print(f"  SQL:\n{sql_query.sql}")

    print(f"\n[step 9] Executing SQL...")
    try:
        result = await run_executor(args.question, selection, sql_plan, sql_query, schema_cache)
        print(f"  rows: {len(result.df)}{' (truncated)' if result.truncated else ''}")
        print(f"\n{result.df.to_string(index=False)}")
    except ExecutionError as e:
        print(f"  FAILED: {e}")
        return

    print(f"\n[step 10] Analysis, charts, follow-ups (parallel)...")
    analysis, chart_code, followups = await gather_with_progress(
        run_analysis(args.question, result),
        run_charts(args.question, result),
        run_followups(args.question, result, "", schema_cache),
        desc="step 10",
    )

    print(f"\n--- ANSWER ---\n{analysis}")

    print(f"\n--- CHART CODE ---\n{chart_code}")

    try:
        import re
        slug = re.sub(r"[^\w]+", "_", args.question[:50]).strip("_").lower()
        png_path = args.output_dir / f"{slug}.png"
        saved = save_chart(chart_code, png_path)
        print(f"\n[chart] Saved → {saved}")
    except Exception as e:
        print(f"\n[chart] PNG export failed: {e}")

    print(f"\n--- FOLLOW-UP QUESTIONS ---")
    for i, q in enumerate(followups.questions, 1):
        print(f"  {i}. {q}")


if __name__ == "__main__":
    asyncio.run(main())
