"""Structured software planning and source proposal tests."""

import json
from types import SimpleNamespace

import pytest
from app.chat import ProviderFunctionCall, ProviderToolResponse, TokenUsage
from app.project_development import DevelopmentError, generate_project_proposal


def tool_response(name: str, payload: dict[str, object]) -> ProviderToolResponse:
    return ProviderToolResponse(
        text="",
        calls=(ProviderFunctionCall("call-1", name, json.dumps(payload)),),
        usage=TokenUsage(),
    )


class FakeProvider:
    choice = SimpleNamespace(model_id="test-model")

    def __init__(self, responses: list[ProviderToolResponse]) -> None:
        self.responses = responses
        self.calls: list[tuple[list[dict[str, object]], list[dict[str, object]]]] = []

    async def complete_with_tools(self, inputs, model, tools):
        assert model == "test-model"
        self.calls.append((list(inputs), list(tools)))
        return self.responses.pop(0)


def valid_plan(paths: list[str], template: str = "python_cli") -> dict[str, object]:
    return {
        "project_name": "Notes CLI",
        "summary": "A small notes command-line tool.",
        "template": template,
        "architecture": "A single CLI module with focused tests.",
        "environment_required": template in {"python_cli", "fastapi"},
        "acceptance_checklist": ["Add a note", "List saved notes"],
        "files": [
            {"path": path, "purpose": f"Implement {path}", "action": "create"} for path in paths
        ],
    }


def demo_content(template: str, path: str) -> str:
    if path.endswith("environment.example"):
        return "PORT=8000\nAPI_KEY=your-api-key-here\n"
    if path.endswith("package.json"):
        return '{"name":"jarvis-demo","private":true,"version":"1.0.0"}\n'
    if path.endswith("requirements.txt"):
        return "fastapi\n" if template == "fastapi" else ""
    if path.endswith("README.md"):
        command = "uvicorn main:app" if template == "fastapi" else "python main.py"
        return f"# Demo project\n\nRun `{command}` to start this application.\n"
    if path.endswith("index.html"):
        return '<!doctype html><html lang="en"><title>Demo</title><h1>Welcome</h1></html>\n'
    if path.endswith("styles.css"):
        return "body { font-family: sans-serif; margin: 2rem; }\n"
    if path.endswith("app.js"):
        return "localStorage.setItem('tasks', JSON.stringify([]));\n"
    if path.endswith("main.py") and template == "fastapi":
        return (
            "from fastapi import FastAPI\n"
            "app = FastAPI()\n\n"
            "@app.get('/')\n"
            "def home():\n"
            "    return {'status': 'ok'}\n"
        )
    if path.endswith("main.py"):
        return (
            "import argparse\n"
            "parser = argparse.ArgumentParser()\n"
            "parser.add_argument('name')\n"
            "print(f'Hello, {parser.parse_args().name}!')\n"
        )
    return "# focused test placeholder\n"


@pytest.mark.anyio
async def test_generation_returns_grouped_file_proposal_without_persisting() -> None:
    paths = [
        "source/main.py",
        "tests/test_main.py",
        "documentation/README.md",
        "source/requirements.txt",
        "documentation/environment.example",
        "source/config.json",
        "source/ui.html",
    ]
    plan = valid_plan(paths)
    responses = [tool_response("submit_project_plan", plan)]
    for start in range(0, len(paths), 4):
        group = paths[start : start + 4]
        responses.append(
            tool_response(
                "submit_source_group",
                {
                    "files": [
                        {
                            "path": path,
                            "content": (
                                "APP_ENV=development\n"
                                if path.endswith("environment.example")
                                else "{}\n"
                                if path.endswith("package.json")
                                else "# Notes CLI\n\nRun `python main.py` to start.\n"
                                if path.endswith("README.md")
                                else f"# implementation for {path}\n"
                            ),
                        }
                        for path in group
                    ]
                },
            )
        )
    provider = FakeProvider(responses)

    result = await generate_project_proposal(
        provider,
        "Build a useful command-line notes tool.",
        project_instructions="Keep dependencies minimal.",
    )

    assert len(provider.calls) == 3  # plan, then bounded groups of four and three
    assert len(result["files"]) == 7
    assert result["execution_status"] == "not_executed"
    assert result["verification_status"] == "not_verified"
    assert all(item["base_sha256"] is None for item in result["files"])
    assert [item["path"] for item in result["files"]] == paths


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("template", "paths"),
    [
        (
            "portfolio",
            [
                "source/index.html",
                "source/styles.css",
                "source/package.json",
                "documentation/README.md",
            ],
        ),
        (
            "task_manager",
            [
                "source/index.html",
                "source/app.js",
                "source/package.json",
                "documentation/README.md",
            ],
        ),
        (
            "python_cli",
            [
                "source/main.py",
                "source/requirements.txt",
                "documentation/README.md",
                "documentation/environment.example",
            ],
        ),
        (
            "fastapi",
            [
                "source/main.py",
                "source/requirements.txt",
                "documentation/README.md",
                "documentation/environment.example",
            ],
        ),
    ],
)
async def test_supported_demonstration_templates_produce_complete_file_sets(
    template: str, paths: list[str]
) -> None:
    plan = valid_plan(paths, template)
    provider = FakeProvider(
        [
            tool_response("submit_project_plan", plan),
            tool_response(
                "submit_source_group",
                {
                    "files": [
                        {
                            "path": path,
                            "content": demo_content(template, path),
                        }
                        for path in paths
                    ]
                },
            ),
        ]
    )

    result = await generate_project_proposal(provider, f"Create a {template} application.")

    assert result["plan"]["template"] == template
    assert [item["path"] for item in result["files"]] == paths
    generated = {item["path"]: item["content"] for item in result["files"]}
    assert "Run `" in generated["documentation/README.md"]
    if template == "portfolio":
        assert "<h1>Welcome</h1>" in generated["source/index.html"]
        assert json.loads(generated["source/package.json"])["private"] is True
    elif template == "task_manager":
        assert "localStorage" in generated["source/app.js"]
        assert json.loads(generated["source/package.json"])["private"] is True
    elif template == "python_cli":
        assert "argparse" in generated["source/main.py"]
        assert "PORT=8000" in generated["documentation/environment.example"]
    elif template == "fastapi":
        assert "FastAPI()" in generated["source/main.py"]
        assert "fastapi" in generated["source/requirements.txt"]
        assert "PORT=8000" in generated["documentation/environment.example"]


@pytest.mark.anyio
async def test_generation_rejects_unsafe_manifest_before_source_calls() -> None:
    provider = FakeProvider(
        [tool_response("submit_project_plan", valid_plan(["source/../escape.py"]))]
    )

    with pytest.raises(DevelopmentError, match="disallowed file path"):
        await generate_project_proposal(provider, "Build a CLI.")

    assert len(provider.calls) == 1


@pytest.mark.anyio
async def test_generation_does_not_replace_unselected_existing_files() -> None:
    provider = FakeProvider([tool_response("submit_project_plan", valid_plan(["source/other.py"]))])

    with pytest.raises(DevelopmentError, match="unselected existing file"):
        await generate_project_proposal(
            provider,
            "Build a CLI.",
            occupied_paths={"source/other.py"},
        )

    assert len(provider.calls) == 1


@pytest.mark.anyio
async def test_generation_rejects_credential_like_output_before_returning_proposal() -> None:
    provider = FakeProvider(
        [
            tool_response(
                "submit_project_plan",
                valid_plan(
                    [
                        "source/main.py",
                        "source/requirements.txt",
                        "documentation/README.md",
                        "documentation/environment.example",
                    ]
                ),
            ),
            tool_response(
                "submit_source_group",
                {
                    "files": [
                        {"path": "source/main.py", "content": "api_key = 'sk-example'\n"},
                        {"path": "source/requirements.txt", "content": ""},
                        {
                            "path": "documentation/README.md",
                            "content": "# App\n\nRun `python main.py`.\n",
                        },
                        {
                            "path": "documentation/environment.example",
                            "content": "APP_ENV=development\n",
                        },
                    ]
                },
            ),
        ]
    )

    with pytest.raises(DevelopmentError, match="credentials"):
        await generate_project_proposal(provider, "Build a CLI.")


@pytest.mark.anyio
async def test_generation_rejects_incomplete_source_group() -> None:
    paths = [
        "source/main.py",
        "tests/test_main.py",
        "source/requirements.txt",
        "documentation/README.md",
        "documentation/environment.example",
    ]
    provider = FakeProvider(
        [
            tool_response("submit_project_plan", valid_plan(paths)),
            tool_response(
                "submit_source_group",
                {"files": [{"path": paths[0], "content": "print('hello')\n"}]},
            ),
        ]
    )

    with pytest.raises(DevelopmentError, match="incomplete source group"):
        await generate_project_proposal(provider, "Build a CLI.")
