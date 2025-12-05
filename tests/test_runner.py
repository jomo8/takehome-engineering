"""Tests for Docker test runner service."""
import pytest
from unittest.mock import MagicMock, patch
from dataclasses import asdict

from src.services.test_runner import run_tests_in_container, TestResult


class TestTestResult:
    """Test the TestResult dataclass."""
    
    def test_passed_result(self):
        result = TestResult(
            passed=True,
            runtime_seconds=5.2,
            stdout="All tests passed",
            stderr="",
            exit_code=0,
        )
        assert result.passed is True
        assert result.exit_code == 0
    
    def test_failed_result(self):
        result = TestResult(
            passed=False,
            runtime_seconds=3.1,
            stdout="",
            stderr="AssertionError",
            exit_code=1,
        )
        assert result.passed is False


class TestRunTestsInContainer:
    """Test container execution with mocked Docker client."""
    
    @patch("src.services.test_runner.docker")
    def test_successful_test_run(self, mock_docker):
        # Setup mock
        mock_client = MagicMock()
        mock_docker.from_env.return_value = mock_client
        
        mock_container = MagicMock()
        mock_client.containers.run.return_value = mock_container
        mock_container.wait.return_value = {"StatusCode": 0}
        mock_container.logs.side_effect = [
            b"5 passed in 2.3s",  # stdout
            b"",  # stderr
        ]
        
        result = run_tests_in_container(
            repo_url="https://github.com/test/repo",
            commit_base="abc123",
            diff="",
            language="python",
        )
        
        assert result.passed is True
        assert result.exit_code == 0
        assert "5 passed" in result.stdout
        mock_container.remove.assert_called_once()
    
    @patch("src.services.test_runner.docker")
    def test_failed_test_run(self, mock_docker):
        mock_client = MagicMock()
        mock_docker.from_env.return_value = mock_client
        
        mock_container = MagicMock()
        mock_client.containers.run.return_value = mock_container
        mock_container.wait.return_value = {"StatusCode": 1}
        mock_container.logs.side_effect = [
            b"",
            b"FAILED test_example.py::test_case",
        ]
        
        result = run_tests_in_container(
            repo_url="https://github.com/test/repo",
            commit_base="abc123",
            diff="",
            language="python",
        )
        
        assert result.passed is False
        assert result.exit_code == 1
        assert "FAILED" in result.stderr
    
    @patch("src.services.test_runner.docker")
    def test_container_error_handling(self, mock_docker):
        mock_client = MagicMock()
        mock_docker.from_env.return_value = mock_client
        mock_client.containers.run.side_effect = Exception("Docker unavailable")
        
        result = run_tests_in_container(
            repo_url="https://github.com/test/repo",
            commit_base="abc123",
            diff="",
            language="python",
        )
        
        assert result.passed is False
        assert "Docker unavailable" in result.stderr