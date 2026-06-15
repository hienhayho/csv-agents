"""Pydantic models for Steps 5–10 (per-question pipeline)."""

from typing import Literal

from pydantic import BaseModel, Field


class SubQuestion(BaseModel):
    question: str
    target_table: str
    target_column: str


class QuestionPlan(BaseModel):
    sub_questions: list[SubQuestion]
    ambiguities: list[str]
    assumptions: list[str]


class JoinSpec(BaseModel):
    join_type: str = Field(description="INNER | LEFT | RIGHT")
    left: str = Field(description="table.column")
    right: str = Field(description="table.column")


class FieldSelection(BaseModel):
    tables: list[str]
    fields: dict[str, list[str]]
    joins: list[JoinSpec]
    filters: list[str]
    aggregation: str
    sort: str


class SqlPlan(BaseModel):
    pseudosql: str
    explanation: str


class SqlQuery(BaseModel):
    sql: str
    explanation: str


class FollowUpQuestions(BaseModel):
    questions: list[str]


class ChartDataKeys(BaseModel):
    x: str = Field(description="Column name to use as X axis / category key")
    y: list[str] = Field(description="Column name(s) to use as Y axis / value keys")


CHART_TYPE = Literal["bar", "line", "pie", "area", "scatter", "radar"]


class ChartSpec(BaseModel):
    type: CHART_TYPE = Field(description="Recharts chart type")
    title: str
    description: str = Field(description="One sentence explaining what this chart shows")
    data: list[dict] = Field(
        description="Array of data objects in Recharts format, e.g. [{month: 'Jan', revenue: 100}]"
    )
    dataKeys: ChartDataKeys
    normalized: bool = Field(default=False, description="True when numeric values are 0-100 normalized (radar)")


class ChartsResult(BaseModel):
    charts: list[ChartSpec]


class ChartTypeRecommendation(BaseModel):
    chart_type: CHART_TYPE
    reason: str = Field(description="One sentence: why this chart type fits the data")


class ChartDetectionResult(BaseModel):
    recommendations: list[ChartTypeRecommendation]
