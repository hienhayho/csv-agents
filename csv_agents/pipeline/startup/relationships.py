"""Step 4 — RELATIONSHIP DISCOVERY: find foreign keys and grouping overlaps between tables."""

import asyncio
import itertools

from agno.agent import Agent
from pydantic import BaseModel, Field

from csv_agents.concurrency import run_structured
from csv_agents.db import get_connection, list_table_names
from csv_agents.llm import get_model
from csv_agents.models.schema_models import RelationshipEdge, TableSchema


class _RelationshipBatch(BaseModel):
    relationships: list[RelationshipEdge]


def _probe_join_sync(
    left_table: str,
    left_col: str,
    right_table: str,
    right_col: str,
) -> float:
    """Probe match rate: fraction of left rows that find a match in right."""
    con = get_connection()
    lq = f'"{left_col}"'
    rq = f'"{right_col}"'
    total = con.execute(f"SELECT COUNT(*) FROM {left_table}").fetchone()[0]
    if total == 0:
        return 0.0
    matched = con.execute(
        f"SELECT COUNT(*) FROM {left_table} l "
        f"INNER JOIN {right_table} r ON l.{lq} = r.{rq}"
    ).fetchone()[0]
    return round(matched / total, 4)


async def _find_candidate_pairs(
    tables: list[TableSchema],
) -> list[tuple[str, str, str, str]]:
    """Find column pairs across table pairs that share the same name."""
    candidates = []
    for t1, t2 in itertools.combinations(tables, 2):
        names1 = {c.name for c in t1.columns}
        names2 = {c.name for c in t2.columns}
        shared = names1 & names2
        for col in shared:
            candidates.append((t1.table_name, col, t2.table_name, col))
    return candidates


async def _discover_relationships_with_llm(
    tables: list[TableSchema],
    probed: list[tuple[str, str, str, str, float]],
) -> list[RelationshipEdge]:
    """Ask LLM to classify probed pairs as foreign_key or grouping_overlap."""

    schema_summary = "\n".join(
        f"- {t.table_name} ({t.domain}): "
        + ", ".join(f"{c.name} [{c.role}]" for c in t.columns)
        for t in tables
    )

    probed_summary = "\n".join(
        f"  {left_t}.{left_c} <-> {right_t}.{right_c}: match_rate={rate}"
        for left_t, left_c, right_t, right_c, rate in probed
    )

    agent = Agent(
        model=get_model(),
        description=(
            "You are a data engineer. Classify column relationships between database tables."
        ),
        output_schema=_RelationshipBatch,
    )

    prompt = (
        "Given these tables and their columns:\n"
        f"{schema_summary}\n\n"
        "These column pairs were probed for overlap (match_rate = fraction of left rows matching right):\n"
        f"{probed_summary}\n\n"
        "For each pair, classify the relationship_type as:\n"
        "- 'foreign_key': one side is a primary key, the other references it (match_rate usually high)\n"
        "- 'grouping_overlap': both columns are dimension values used for grouping (e.g. region), not a true FK\n"
        "Only include pairs with match_rate > 0.0. Set match_rate to the value shown."
    )

    result: _RelationshipBatch = await run_structured(agent, prompt)
    return result.relationships


async def run_relationships(tables: list[TableSchema]) -> list[RelationshipEdge]:
    """Step 4: discover relationships between tables."""
    candidates = await _find_candidate_pairs(tables)

    # Probe all candidate pairs sequentially (single DuckDB connection, no races)
    loop = asyncio.get_event_loop()
    def _probe_all():
        return [_probe_join_sync(lt, lc, rt, rc) for lt, lc, rt, rc in candidates]
    rates = await loop.run_in_executor(None, _probe_all)

    probed = [
        (lt, lc, rt, rc, rate)
        for (lt, lc, rt, rc), rate in zip(candidates, rates)
        if rate > 0.0
    ]

    if not probed:
        return []

    return await _discover_relationships_with_llm(tables, probed)
