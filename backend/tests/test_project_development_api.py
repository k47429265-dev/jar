"""API integration tests for preview-first project development."""

import json
from typing import Any

from app.chat import ProviderFunctionCall, ProviderToolResponse, TokenUsage
from app.provider_runtime import ProviderRegistry


class StubProjectProvider:
    choice = type("Choice", (), {"model_id": "stub-model"})()

    def __init__(self) -> None:
        self.responses = [
            {
                "project_name": "Greeting app",
                "summary": "A tiny greeting page.",
                "template": "portfolio",
                "architecture": "A static accessible page with a stylesheet.",
                "environment_required": False,
                "acceptance_checklist": ["Show a greeting", "Use responsive layout"],
                "files": [
                    {"path": "source/index.html", "purpose": "Page markup", "action": "create"},
                    {
                        "path": "source/package.json",
                        "purpose": "Dependency manifest",
                        "action": "create",
                    },
                    {
                        "path": "documentation/README.md",
                        "purpose": "Startup instructions",
                        "action": "create",
                    },
                ],
            },
            {
                "files": [
                    {
                        "path": "source/index.html",
                        "content": "<!doctype html><title>Hello</title>\n",
                    },
                    {"path": "source/package.json", "content": "{}\n"},
                    {
                        "path": "documentation/README.md",
                        "content": "# Greeting app\n\nOpen source/index.html.\n",
                    },
                ]
            },
        ]
        self.closed = False

    async def complete_with_tools(
        self, inputs: Any, model: str, tools: Any
    ) -> ProviderToolResponse:
        del inputs, model, tools
        payload = self.responses.pop(0)
        name = "submit_project_plan" if "project_name" in payload else "submit_source_group"
        return ProviderToolResponse(
            text="",
            calls=(ProviderFunctionCall("call", name, json.dumps(payload)),),
            usage=TokenUsage(input_tokens=1, output_tokens=1),
        )

    async def close(self) -> None:
        self.closed = True


def test_development_api_returns_preview_then_applies_only_approved_files(
    client, monkeypatch
) -> None:
    provider = StubProjectProvider()
    monkeypatch.setattr(ProviderRegistry, "create", lambda *args, **kwargs: provider)
    project = client.post("/api/v1/projects", json={"name": "Starter"}).json()

    proposal_response = client.post(
        f"/api/v1/projects/{project['id']}/development/propose",
        json={"requirement": "Create a welcoming single-page greeting site."},
    )

    assert proposal_response.status_code == 200
    proposal = proposal_response.json()
    assert proposal["execution_status"] == "not_executed"
    assert proposal["verification_status"] == "not_verified"
    assert len(proposal["plan"]["acceptance_checklist"]) == 2
    assert (
        client.get(
            f"/api/v1/projects/{project['id']}/files", params={"path": "source/index.html"}
        ).status_code
        == 404
    )
    assert provider.closed is True

    applied = client.post(
        f"/api/v1/projects/{project['id']}/development/apply",
        json={"files": proposal["files"]},
    )
    assert applied.status_code == 200
    assert applied.json()["execution_status"] == "not_executed"
    assert (
        client.get(f"/api/v1/projects/{project['id']}/files", params={"path": "source/index.html"})
        .json()["content"]
        .startswith("<!doctype html>")
    )


def test_project_instructions_are_saved_and_reused_as_defaults(client) -> None:
    project = client.post("/api/v1/projects", json={"name": "Instructions"}).json()
    response = client.put(
        f"/api/v1/projects/{project['id']}/instructions",
        json={"instructions": "Prefer minimal dependencies and accessible markup."},
    )
    assert response.status_code == 200
    assert client.get(f"/api/v1/projects/{project['id']}").json()["instructions"] == (
        "Prefer minimal dependencies and accessible markup."
    )
