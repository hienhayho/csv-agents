"""Pydantic models for Steps 1–4 (startup discovery)."""

from pydantic import BaseModel, Field


class ColumnAnnotation(BaseModel):
    name: str
    dtype: str
    role: str = Field(
        description="One of: dimension | measure | id | date | status"
    )
    is_join_key: bool
    english_label: str
    sample_values: list[str] = Field(default_factory=list)
    min_value: str | None = Field(default=None, coerce_numbers_to_str=True)
    max_value: str | None = Field(default=None, coerce_numbers_to_str=True)
    avg_value: str | None = Field(default=None, coerce_numbers_to_str=True)


class TableSchema(BaseModel):
    table_name: str
    row_count: int
    domain: str = Field(description="Inferred domain, e.g. 'customers', 'orders'")
    columns: list[ColumnAnnotation]


class RelationshipEdge(BaseModel):
    left_table: str
    left_column: str
    right_table: str
    right_column: str
    relationship_type: str = Field(description="One of: foreign_key | grouping_overlap")
    match_rate: float = Field(description="Fraction of left rows that match right, 0.0–1.0")


class SchemaCache(BaseModel):
    tables: list[TableSchema]
    relationships: list[RelationshipEdge]
