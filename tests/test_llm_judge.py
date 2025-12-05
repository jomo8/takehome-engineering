"""Tests for LLM Judge service."""

import json
from unittest.mock import MagicMock, patch

import pytest

from src.services.llm_judge import (
    LlmJudge,
    build_evaluation_prompt,
    evaluate_trace,
    run_llm_judge,
    _parse_llm_response,
)


class TestBuildEvaluationPrompt:
    """Test prompt building (no API calls needed)."""

    def test_builds_prompt_with_reasoning_events(self):
        events = [
            {"event_type": "reasoning", "payload": {"summary": "Found the bug in utils.py"}},
            {"event_type": "edit", "payload": {"file_path": "utils.py", "diff": "..."}},
            {"event_type": "reasoning", "payload": {"summary": "Fixed by adding null check"}},
        ]

        prompt = build_evaluation_prompt(
            repo_name="myorg/myrepo",
            language="python",
            events=events,
            final_diff="--- a/utils.py\n+++ b/utils.py",
        )

        assert "myorg/myrepo" in prompt
        assert "python" in prompt
        assert "Found the bug in utils.py" in prompt
        assert "Fixed by adding null check" in prompt
        assert "utils.py" in prompt

    def test_handles_empty_events(self):
        prompt = build_evaluation_prompt(
            repo_name="test/repo",
            language="javascript",
            events=[],
            final_diff="",
        )
        assert "test/repo" in prompt
        assert "javascript" in prompt
        assert "No explicit reasoning events" in prompt

    def test_truncates_long_diffs(self):
        long_diff = "x" * 5000
        prompt = build_evaluation_prompt(
            repo_name="test/repo",
            language="python",
            events=[],
            final_diff=long_diff,
        )
        assert "[diff truncated]" in prompt
        assert len(prompt) < len(long_diff) + 1000  # Prompt should be shorter


class TestParseLlmResponse:
    """Test JSON parsing of LLM responses."""

    def test_parses_valid_response(self):
        raw = json.dumps({
            "reasoning_score": 4.5,
            "correctness_score": 4.0,
            "clarity_score": 4.2,
            "feedback": "Great work!",
        })
        result = _parse_llm_response(raw, model="gpt-4.1-nano")

        assert result.reasoning_score == 4.5
        assert result.correctness_score == 4.0
        assert result.clarity_score == 4.2
        assert result.feedback == "Great work!"
        assert result.model == "gpt-4.1-nano"

    def test_raises_on_invalid_json(self):
        with pytest.raises(ValueError, match="not valid JSON"):
            _parse_llm_response("not json", model="gpt-4.1-nano")

    def test_raises_on_missing_fields(self):
        raw = json.dumps({"reasoning_score": 4.0})  # Missing other fields
        with pytest.raises(ValueError, match="missing fields"):
            _parse_llm_response(raw, model="gpt-4.1-nano")


class TestRunLlmJudge:
    """Test the core LLM judge function."""

    def test_raises_without_api_key(self):
        with patch("src.services.llm_judge.settings") as mock_settings:
            mock_settings.OPENAI_API_KEY = None
            mock_settings.LLM_JUDGE_MODEL = "gpt-4.1-nano"

            with pytest.raises(RuntimeError, match="OPENAI_API_KEY is not set"):
                run_llm_judge(
                    repo_name="test/repo",
                    language="python",
                    events=[],
                    final_diff="",
                )


class TestEvaluateTrace:
    """Test LLM evaluation with mocked API."""

    @patch("src.services.llm_judge.settings")
    @patch("src.services.llm_judge.OpenAI")
    def test_successful_evaluation(self, mock_openai_class, mock_settings):
        # Setup settings mock
        mock_settings.OPENAI_API_KEY = "test-key"
        mock_settings.LLM_JUDGE_MODEL = "gpt-4.1-nano"

        # Setup OpenAI mock
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = json.dumps({
            "reasoning_score": 4.5,
            "correctness_score": 4.0,
            "clarity_score": 4.2,
            "feedback": "Good systematic approach.",
        })
        mock_client.chat.completions.create.return_value = mock_response

        # Test
        result = evaluate_trace(
            repo_name="test/repo",
            language="python",
            events=[{"event_type": "reasoning", "payload": {"summary": "test"}}],
            final_diff="diff",
        )

        assert result is not None
        assert isinstance(result, LlmJudge)
        assert result.reasoning_score == 4.5
        assert result.correctness_score == 4.0
        assert result.clarity_score == 4.2
        assert "Good systematic approach" in result.feedback
        assert result.model == "gpt-4.1-nano"

        # Verify OpenAI was called correctly
        mock_client.chat.completions.create.assert_called_once()
        call_kwargs = mock_client.chat.completions.create.call_args.kwargs
        assert call_kwargs["model"] == "gpt-4.1-nano"
        assert call_kwargs["temperature"] == 0.2

    @patch("src.services.llm_judge.settings")
    @patch("src.services.llm_judge.OpenAI")
    def test_handles_api_error_gracefully(self, mock_openai_class, mock_settings):
        mock_settings.OPENAI_API_KEY = "test-key"
        mock_settings.LLM_JUDGE_MODEL = "gpt-4.1-nano"

        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        mock_client.chat.completions.create.side_effect = Exception("API Error")

        result = evaluate_trace(
            repo_name="test/repo",
            language="python",
            events=[],
            final_diff="",
        )

        # Should return None, not crash
        assert result is None

    @patch("src.services.llm_judge.settings")
    def test_returns_none_when_no_api_key(self, mock_settings):
        mock_settings.OPENAI_API_KEY = None

        result = evaluate_trace(
            repo_name="test/repo",
            language="python",
            events=[],
            final_diff="",
        )

        assert result is None

    @patch("src.services.llm_judge.settings")
    @patch("src.services.llm_judge.OpenAI")
    def test_uses_custom_model_override(self, mock_openai_class, mock_settings):
        mock_settings.OPENAI_API_KEY = "test-key"
        mock_settings.LLM_JUDGE_MODEL = "gpt-4.1-nano"

        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client

        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = json.dumps({
            "reasoning_score": 4.0,
            "correctness_score": 4.0,
            "clarity_score": 4.0,
            "feedback": "OK",
        })
        mock_client.chat.completions.create.return_value = mock_response

        result = evaluate_trace(
            repo_name="test/repo",
            language="python",
            events=[],
            final_diff="",
            model="gpt-4o",  # Override
        )

        assert result is not None
        assert result.model == "gpt-4o"
        call_kwargs = mock_client.chat.completions.create.call_args.kwargs
        assert call_kwargs["model"] == "gpt-4o"
