"""Build compact schema context string for LLM prompts."""

from csv_agents.models.schema_models import SchemaCache


def build_schema_context(cache: SchemaCache) -> str:
    lines = []

    for t in cache.tables:
        lines.append(f"Table: {t.table_name} (domain: {t.domain}, {t.row_count} rows)")
        for c in t.columns:
            extras = []
            if c.sample_values:
                extras.append(f"values: {', '.join(c.sample_values[:8])}")
            if c.min_value is not None:
                extras.append(f"min={c.min_value} max={c.max_value} avg={c.avg_value}")
            extra_str = f" [{'; '.join(extras)}]" if extras else ""
            join_flag = " [JOIN KEY]" if c.is_join_key else ""
            lines.append(
                f"  - {c.name} ({c.dtype}) [{c.role}]{join_flag}"
                f" → {c.english_label}{extra_str}"
            )
        lines.append("")

    if cache.relationships:
        lines.append("Relationships:")
        for r in cache.relationships:
            lines.append(
                f"  {r.left_table}.{r.left_column} <-> {r.right_table}.{r.right_column}"
                f" [{r.relationship_type}, match_rate={r.match_rate}]"
            )

    return "\n".join(lines)
