"""Docker-based test runner for PR validation."""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Optional

import docker
from docker.errors import ContainerError, ImageNotFound, APIError


@dataclass
class ContainerTestResult:
    """Result of running tests in a container."""
    passed: bool
    runtime_seconds: float
    stdout: str
    stderr: str
    exit_code: int


# Alias for backward compatibility
TestResult = ContainerTestResult


def run_tests_in_container(
    repo_url: str,
    commit_base: str,
    diff: str,
    language: str,
    timeout: int = 300,
) -> TestResult:
    """
    Clone repo, apply diff, run tests in an isolated Docker container.
    
    For MVP: Uses a simple approach with pre-built images per language.
    Production would use dynamic image selection or repo-specific configs.
    """
    client = docker.from_env()
    
    # Select base image based on language
    image_map = {
        "python": "python:3.11-slim",
        "javascript": "node:18-slim",
        "typescript": "node:18-slim",
        "go": "golang:1.21-alpine",
    }
    image = image_map.get(language, "python:3.11-slim")
    
    # Build the test script
    # For MVP, assume Python repos use pytest
    if language == "python":
        test_cmd = """
set -e
cd /workspace
pip install -q pytest
if [ -f requirements.txt ]; then pip install -q -r requirements.txt; fi
if [ -f pyproject.toml ]; then pip install -q -e .; fi
pytest -q --tb=short 2>&1 || exit 1
"""
    else:
        # Default: try to run npm test
        test_cmd = """
set -e
cd /workspace
npm install --silent
npm test 2>&1 || exit 1
"""
    
    # For MVP: We'll simulate cloning by creating a minimal workspace
    # In production, you'd actually clone the repo and apply the diff
    setup_script = f"""
mkdir -p /workspace
cd /workspace
# In production: git clone {repo_url} . && git checkout {commit_base}
# Then apply diff with: echo '{diff}' | git apply
{test_cmd}
"""
    
    start_time = time.time()
    stdout, stderr = "", ""
    exit_code = 1
    
    try:
        container = client.containers.run(
            image,
            command=["sh", "-c", setup_script],
            detach=True,
            mem_limit="512m",
            cpu_period=100000,
            cpu_quota=50000,  # 50% CPU
            network_mode="none",  # No network access for security
            remove=False,
        )
        
        # Wait for completion with timeout
        result = container.wait(timeout=timeout)
        exit_code = result["StatusCode"]
        
        stdout = container.logs(stdout=True, stderr=False).decode("utf-8")
        stderr = container.logs(stdout=False, stderr=True).decode("utf-8")
        
        container.remove()
        
    except ContainerError as e:
        stderr = str(e)
        exit_code = e.exit_status
    except Exception as e:
        stderr = f"Container execution failed: {e}"
        exit_code = 1
    
    runtime = time.time() - start_time
    
    return ContainerTestResult(
        passed=(exit_code == 0),
        runtime_seconds=round(runtime, 2),
        stdout=stdout[:10000],  # Truncate large outputs
        stderr=stderr[:10000],
        exit_code=exit_code,
    )