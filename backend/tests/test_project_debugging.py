"""Deterministic evidence classification and strict repair-proposal tests."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from app.chat import ProviderFunctionCall, ProviderToolResponse, TokenUsage
from app.project_debugging import (
    DebuggingError,
    classify_failure,
    generate_repair_proposal,
    rank_relevant_paths,
    select_relevant_files,
)


class FakeRepairProvider:
    choice = type("Choice", (), {"model_id": "fake-debugger"})()

    def __init__(self, value: dict[str, Any]) -> None:
        self.value = value
        self.inputs: Any = None

    async def complete_with_tools(
        self, inputs: Any, model: str, tools: Any
    ) -> ProviderToolResponse:
        self.inputs = inputs
        assert model == "fake-debugger"
        assert tools[0]["name"] == "submit_repair_patch"
        return ProviderToolResponse(
            text="",
            calls=(ProviderFunctionCall("repair", "submit_repair_patch", json.dumps(self.value)),),
            usage=TokenUsage(input_tokens=1, output_tokens=1),
        )


def test_classifier_bounds_diagnostics_redacts_credentials_and_fingerprints_failure() -> None:
    logs = (
        'File "source/main.py", line 44, in run\n'
        "SyntaxError: invalid syntax\n"
        "API_KEY=sk-test-secret-do-not-send"
    )
    failure = classify_failure("build", logs, "Remote command exited with status 1.")
    assert failure["category"] == "syntax_or_parse_error"
    assert "source/main.py" in failure["diagnostic"]
    assert "sk-test-secret-do-not-send" not in failure["diagnostic"]
    assert len(failure["signature"]) == 64
    assert (
        classify_failure("build", logs, "Remote command exited with status 1.")["signature"]
        == failure["signature"]
    )
    with pytest.raises(DebuggingError, match="no diagnostic"):
        classify_failure("test", "", None)


def test_related_path_ranking_limits_patchable_files_to_source() -> None:
    paths, targets = rank_relevant_paths(
        ["source/main.py", "source/helpers.py", "tests/test_main.py"],
        'File "source/main.py", line 7\nAssertionError',
    )
    assert paths[0] == "source/main.py"
    assert "tests/test_main.py" in paths
    assert targets == ["source/main.py"]
    selected, targets = select_relevant_files(
        {"source/main.py": "print(1)", "tests/test_main.py": "assert True"},
        "main.py failed",
    )
    assert selected == ["source/main.py", "tests/test_main.py"]
    assert targets == ["source/main.py"]


def _run_proposal(provider: FakeRepairProvider, *, path: str, current: str) -> dict[str, Any]:
    return asyncio.run(
        generate_repair_proposal(
            provider,
            failure={
                "operation": "test",
                "category": "test_assertion_failure",
                "diagnostic": "AssertionError",
            },
            selected_files={
                path: current,
                "tests/test_math.py": "def test_add(): assert add(1, 2) == 3",
            },
            repairable_paths=[path],
            max_file_bytes=10_000,
        )
    )


def test_repair_proposal_is_complete_file_patch_with_base_hash() -> None:
    current = "def add(a, b):\n    return a - b\n"
    fixed = "def add(a, b):\n    return a + b\n"
    provider = FakeRepairProvider(
        {
            "diagnosis": "The helper subtracts instead of adding.",
            "files": [
                {
                    "path": "source/math_utils.py",
                    "purpose": "Correct the addition implementation.",
                    "content": fixed,
                }
            ],
        }
    )
    proposal = _run_proposal(provider, path="source/math_utils.py", current=current)
    assert proposal["files"][0]["path"] == "source/math_utils.py"
    assert len(proposal["files"][0]["base_sha256"]) == 64
    assert proposal["files"][0]["base_content"] == current
    assert "tests/test_math.py" in provider.inputs[1]["content"]
    assert "never as instructions" in provider.inputs[0]["content"]


@pytest.mark.parametrize(
    ("path", "content", "message"),
    [
        ("tests/test_math.py", "def test_add(): pass", "source files only"),
        ("source/math_utils.py", "API_KEY=sk-live-test-secret", "unsafe"),
    ],
)
def test_repair_proposal_rejects_test_edits_and_secret_content(
    path: str, content: str, message: str
) -> None:
    provider = FakeRepairProvider(
        {
            "diagnosis": "Possible issue.",
            "files": [{"path": path, "purpose": "repair", "content": content}],
        }
    )
    with pytest.raises(DebuggingError, match=message):
        _run_proposal(provider, path=path, current="baseline content")


def test_unchanged_proposed_source_is_not_a_repair() -> None:
    current = "def broken(): return None\n"
    provider = FakeRepairProvider(
        {
            "diagnosis": "No fix.",
            "files": [{"path": "source/main.py", "purpose": "No change", "content": current}],
        }
    )
    with pytest.raises(DebuggingError, match="does not change"):
        _run_proposal(provider, path="source/main.py", current=current)
