"""Step 10a — ANALYSIS: text agent → direct answer + key insights."""

from agno.agent import Agent

from csv_agents.concurrency import run_text
from csv_agents.llm import get_model
from csv_agents.pipeline.query.executor import ExecutionResult


async def run_analysis(question: str, result: ExecutionResult, history_ctx: str = "") -> str:
    """Step 10a: answer the question and surface key insights from query result."""
    df_str = result.df.to_string(index=False)
    truncation_note = (
        f"\n(Result truncated to first {len(result.df)} rows)" if result.truncated else ""
    )

    agent = Agent(
        model=get_model(),
        description=(
            "You are a business data analyst. Answer the user's question directly and concisely "
            "based on the query result. Surface 3–5 key insights."
        ),
        markdown=True,
    )

    history_section = f"{history_ctx}\n\n" if history_ctx else ""

    prompt = (
        f"{history_section}"
        f"Current question: {question}\n\n"
        f"SQL used:\n{result.sql}\n\n"
        f"Result:{truncation_note}\n{df_str}\n\n"
        "Write:\n"
        "1. A direct 1–2 sentence answer to the question\n"
        "2. 3–5 key insights as bullet points (numbers, comparisons, notable patterns)\n"
        "Be concise. Use the actual values from the result.\n"
        "IMPORTANT: Respond in the SAME language as the question."
    )

    return await run_text(agent, prompt)
