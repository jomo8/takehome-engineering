"""LLM-based quality judge for evaluating developer reasoning."""

from __future__ import annotations

import json
import logging
from typing import List, Optional

from openai import OpenAI

from src.api.schemas import LlmJudge
from src.config import settings

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an expert code reviewer evaluating a developer's debugging session.

You will be given:

1. The repository context (name, language)
2. A sequence of events showing the developer's actions and reasoning
3. The final PR diff

Score the developer on three dimensions (1.0-5.0 scale):
- reasoning_score: How systematic and logical was their debugging approach?
- correctness_score: Does the solution appear to fix the issue correctly?
- clarity_score: How well-articulated is their reasoning?

Respond ONLY with valid JSON in this exact format:
{
    "reasoning_score": <float>,
    "correctness_score": <float>,
    "clarity_score": <float>,
    "feedback": "<brief constructive feedback>"
}"""


def build_evaluation_prompt(
    repo_name: str,
    language: str,
    events: List[dict],
    final_diff: str,
) -> str:
    """Build the user prompt for the LLM judge."""
    reasoning_events = [e for e in events if e.get("event_type") == "reasoning"]

    prompt = f"""## Repository
- Name: {repo_name}
- Language: {language}

## Developer's Reasoning Steps
"""
    if reasoning_events:
        for i, event in enumerate(reasoning_events, 1):
            summary = event.get("payload", {}).get("summary", "")
            prompt += f"{i}. {summary}\n"
    else:
        prompt += "No explicit reasoning events were provided.\n"

    # Truncate very long diffs to avoid token limits
    truncated_diff = final_diff[:4000] if len(final_diff) > 4000 else final_diff
    if len(final_diff) > 4000:
        truncated_diff += "\n... [diff truncated]"

    prompt += f"""
## Final Diff
```
{truncated_diff}
```

Evaluate this debugging session."""
    return prompt


def _parse_llm_response(raw: str, model: str) -> LlmJudge:
    """Parse the JSON string from the LLM into an LlmJudge model."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"LLM response was not valid JSON: {exc}") from exc

    required_keys = {"reasoning_score", "correctness_score", "clarity_score", "feedback"}
    missing = required_keys - payload.keys()
    if missing:
        raise ValueError(f"LLM response missing fields: {missing}")

    return LlmJudge(
        model=model,
        reasoning_score=float(payload["reasoning_score"]),
        correctness_score=float(payload["correctness_score"]),
        clarity_score=float(payload["clarity_score"]),
        feedback=str(payload["feedback"]),
    )


def run_llm_judge(
    repo_name: str,
    language: str,
    events: List[dict],
    final_diff: str,
    *,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
) -> LlmJudge:
    """
    Call the OpenAI chat completion API to score the developer's reasoning.

    Parameters:
        repo_name: Repository name for context
        language: Primary language of the repo
        events: List of event dicts (expects event_type + payload.summary for reasoning)
        final_diff: Unified diff string representing the final PR
        model: Optional override for the LLM model (defaults to settings.LLM_JUDGE_MODEL)
        api_key: Optional API key override (defaults to settings.OPENAI_API_KEY)

    Raises:
        RuntimeError: If no API key is available
        ValueError: If LLM response cannot be parsed
    """
    resolved_model = model or settings.LLM_JUDGE_MODEL
    resolved_key = api_key or settings.OPENAI_API_KEY

    if not resolved_key:
        raise RuntimeError(
            "OPENAI_API_KEY is not set. Add it to your .env file or environment variables."
        )

    client = OpenAI(api_key=resolved_key)
    user_prompt = build_evaluation_prompt(repo_name, language, events, final_diff)

    logger.info(f"Running LLM judge with model={resolved_model}")

    response = client.chat.completions.create(
        model=resolved_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.2,  # Lower temperature for more consistent scoring
        max_tokens=500,
    )

    content = response.choices[0].message.content
    logger.debug(f"LLM response: {content}")

    return _parse_llm_response(content, model=resolved_model)


def evaluate_trace(
    repo_name: str,
    language: str,
    events: List[dict],
    final_diff: str,
    *,
    model: Optional[str] = None,
    api_key: Optional[str] = None,
) -> Optional[LlmJudge]:
    """
    Friendly wrapper around run_llm_judge that returns None on errors.

    Useful for pipelines where LLM failures should not crash the request.
    Logs errors for debugging but does not raise exceptions.
    """
    # Early exit if no API key configured
    if not (api_key or settings.OPENAI_API_KEY):
        logger.warning("LLM judge skipped: OPENAI_API_KEY not configured")
        return None

    try:
        return run_llm_judge(
            repo_name=repo_name,
            language=language,
            events=events,
            final_diff=final_diff,
            model=model,
            api_key=api_key,
        )
    except Exception as e:
        logger.error(f"LLM judge failed: {e}")
        return None
