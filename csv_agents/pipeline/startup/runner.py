"""Startup pipeline runner: Steps 1–4 with optional cache."""

from pathlib import Path

from csv_agents.db import list_table_names
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.startup.catalog import run_catalog
from csv_agents.pipeline.startup.profiler import run_profiler
from csv_agents.pipeline.startup.relationships import run_relationships
from csv_agents.pipeline.startup.schema import run_schema


async def run_startup(cache_file: Path | None = None) -> SchemaCache:
    """Run Steps 1–4. Load from cache_file if it exists, else run and save."""
    if cache_file and cache_file.exists():
        print(f"[startup] Loading schema cache from {cache_file}")
        return SchemaCache.model_validate_json(cache_file.read_text())

    print("[startup] Step 1: catalog")
    catalog = await run_catalog()
    domain_map = {t.table_name: t.domain for t in catalog.tables}

    print("[startup] Step 2: schema annotation")
    tables = await run_schema(domain_map)

    print("[startup] Step 3: value profiling")
    tables = await run_profiler(tables)

    print("[startup] Step 4: relationship discovery")
    relationships = await run_relationships(tables)

    cache = SchemaCache(tables=tables, relationships=relationships)

    if cache_file:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(cache.model_dump_json(indent=2))
        print(f"[startup] Schema cache saved to {cache_file}")

    return cache
