"""Step 10c — FOLLOW-UP QUESTIONS: structured agent → next questions to explore."""

from agno.agent import Agent

from csv_agents.concurrency import run_structured
from csv_agents.llm import get_model
from csv_agents.models.query_models import FollowUpQuestions
from csv_agents.models.schema_models import SchemaCache
from csv_agents.pipeline.query.context import build_schema_context
from csv_agents.pipeline.query.executor import ExecutionResult


async def run_followups(
    question: str,
    result: ExecutionResult,
    analysis: str,
    cache: SchemaCache,
    history_ctx: str = "",
) -> FollowUpQuestions:
    """Step 10c: suggest 3–5 follow-up questions based on result and schema."""
    schema_ctx = build_schema_context(cache)
    df_str = result.df.to_string(index=False)

    agent = Agent(
        model=get_model(),
        description=(
            "You are a business analyst. Suggest follow-up questions that would deepen "
            "understanding of the data, based on the current result and available schema."
        ),
        output_schema=FollowUpQuestions,
    )

    history_section = f"{history_ctx}\n\n" if history_ctx else ""

    prompt = (
        f"{history_section}"
        f"Current question: {question}\n\n"
        f"Result summary:\n{df_str}\n\n"
        f"Analysis:\n{analysis}\n\n"
        f"Available schema:\n{schema_ctx}\n\n"
        "Suggest 3–5 short follow-up questions.\n"
        "Rules:\n"
        "- Max 12 words per question\n"
        "- No filler phrases ('Bạn có muốn', 'Hãy khám phá', 'Would you like to')\n"
        "- Start directly with the topic (e.g. 'Top 5 sản phẩm theo doanh thu tháng 12?')\n"
        "- Drill deeper, compare dimensions, or surface anomalies\n"
        "- Avoid repeating questions already asked\n"
        "- Each must be answerable from the available tables\n"
        "IMPORTANT: Respond in the SAME language as the current question."
    )

    return await run_structured(agent, prompt)
