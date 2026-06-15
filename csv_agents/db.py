"""DuckDB connection with CSV files registered as views at runtime."""

import duckdb
from pathlib import Path

_con: duckdb.DuckDBPyConnection | None = None
_registered_tables: dict[str, Path] = {}


def init_connection(csv_files: list[Path]) -> duckdb.DuckDBPyConnection:
    """Register each CSV file as a DuckDB view. Table name = stem of filename."""
    global _con, _registered_tables
    _con = duckdb.connect()
    _registered_tables = {}
    for path in csv_files:
        name = path.stem
        _con.execute(
            f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_csv_auto('{path.resolve()}')"
        )
        _registered_tables[name] = path
    return _con


def get_connection() -> duckdb.DuckDBPyConnection:
    if _con is None:
        raise RuntimeError("Call init_connection() first.")
    return _con


def list_table_names() -> list[str]:
    return list(_registered_tables.keys())
