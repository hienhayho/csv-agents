"""Shared async semaphore pool, tqdm progress tracking, and agent runner helpers."""

import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar

from agno.agent import Agent
from pydantic import BaseModel
from tqdm.asyncio import tqdm

T = TypeVar("T")

_semaphore: asyncio.Semaphore | None = None


def init_semaphore(max_concurrency: int = 5) -> None:
    global _semaphore
    _semaphore = asyncio.Semaphore(max_concurrency)


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(5)
    return _semaphore


async def gather_with_progress(
    *coros: Coroutine[Any, Any, T],
    desc: str = "LLM calls",
) -> list[T]:
    """Run coroutines concurrently and show a tqdm bar that ticks on each completion."""
    async def _tracked(coro: Coroutine[Any, Any, T], bar: tqdm) -> T:
        result = await coro
        bar.update(1)
        return result

    with tqdm(total=len(coros), desc=desc, unit="call", dynamic_ncols=True) as bar:
        return list(await asyncio.gather(*[_tracked(c, bar) for c in coros]))


async def run_structured(agent: Agent, prompt: str) -> BaseModel:
    """Run structured-output agent under shared semaphore."""
    async with _get_semaphore():
        run = await agent.arun(prompt)
    return run.content


async def run_text(agent: Agent, prompt: str) -> str:
    """Run text agent under shared semaphore."""
    async with _get_semaphore():
        run = await agent.arun(prompt)
    return run.content
