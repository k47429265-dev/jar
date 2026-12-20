from __future__ import annotations

from app.database import Database
from fastapi.testclient import TestClient


def test_health_returns_typed_success_response(client: TestClient) -> None:
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_allows_configured_local_origin(client: TestClient) -> None:
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173"},
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_health_does_not_grant_cors_to_unapproved_origin(client: TestClient) -> None:
    response = client.get(
        "/api/v1/health",
        headers={"Origin": "https://untrusted.example"},
    )

    assert response.status_code == 200
    assert "access-control-allow-origin" not in response.headers


def test_settings_reject_wildcard_and_remote_origins() -> None:
    import pytest
    from app.config import Settings
    from pydantic import ValidationError

    for origin in ("*", "https://localhost:5173", "http://example.com"):
        with pytest.raises(ValidationError):
            Settings(allowed_origins=[origin])


def test_data_directory_must_be_absolute_and_outside_the_repository() -> None:
    from pathlib import Path

    import pytest
    from app.config import Settings
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(data_dir=Path("relative-data"))
    with pytest.raises(ValidationError):
        Settings(data_dir=Path(__file__).resolve().parents[2])


def test_conversation_endpoints_create_list_open_rename_and_delete(client: TestClient) -> None:
    created = client.post("/api/v1/conversations", json={"title": "  Project notes  "})
    assert created.status_code == 201
    conversation = created.json()
    assert conversation["title"] == "Project notes"
    assert conversation["created_at"].endswith(("+00:00", "Z"))

    listed = client.get("/api/v1/conversations")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()["items"]] == [conversation["id"]]
    assert listed.json()["has_more"] is False

    opened = client.get(f"/api/v1/conversations/{conversation['id']}")
    assert opened.status_code == 200
    assert opened.json()["title"] == "Project notes"

    renamed = client.patch(
        f"/api/v1/conversations/{conversation['id']}",
        json={"title": "Revised notes"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Revised notes"
    assert renamed.json()["updated_at"] >= conversation["updated_at"]

    deleted = client.delete(f"/api/v1/conversations/{conversation['id']}")
    assert deleted.status_code == 204
    assert client.get(f"/api/v1/conversations/{conversation['id']}").status_code == 404
    assert client.get("/api/v1/conversations").json()["items"] == []


def test_messages_are_saved_retrieved_paginated_and_deleted_with_conversation(
    client: TestClient,
) -> None:
    conversation = client.post("/api/v1/conversations", json={}).json()
    conversation_id = conversation["id"]

    first = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": "first note"},
    )
    second = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"role": "assistant", "content": "an explicitly supplied response"},
    )
    assert first.status_code == second.status_code == 201
    assert first.json()["role"] == "user"
    assert first.json()["created_at"].endswith(("+00:00", "Z"))

    page = client.get(f"/api/v1/conversations/{conversation_id}/messages?limit=1&offset=0")
    assert page.status_code == 200
    assert [message["content"] for message in page.json()["items"]] == ["first note"]
    assert page.json()["has_more"] is True

    final_page = client.get(f"/api/v1/conversations/{conversation_id}/messages?limit=1&offset=1")
    assert [message["content"] for message in final_page.json()["items"]] == [
        "an explicitly supplied response"
    ]
    assert final_page.json()["has_more"] is False

    assert client.delete(f"/api/v1/conversations/{conversation_id}").status_code == 204
    assert client.get(f"/api/v1/conversations/{conversation_id}/messages").status_code == 404


def test_conversation_pagination_is_bounded_and_reports_more(client: TestClient) -> None:
    for title in ("one", "two", "three"):
        assert client.post("/api/v1/conversations", json={"title": title}).status_code == 201

    page = client.get("/api/v1/conversations?limit=2&offset=0")
    assert page.status_code == 200
    assert len(page.json()["items"]) == 2
    assert page.json()["has_more"] is True
    assert client.get("/api/v1/conversations?limit=101").status_code == 422


def test_application_settings_are_persisted_and_credentials_are_not_accepted(
    client: TestClient,
) -> None:
    initial = client.get("/api/v1/settings")
    assert initial.status_code == 200
    assert initial.json()["theme"] == "system"
    assert initial.json()["confirm_before_delete"] is True

    updated = client.patch(
        "/api/v1/settings",
        json={"theme": "dark", "confirm_before_delete": False},
    )
    assert updated.status_code == 200
    assert updated.json()["theme"] == "dark"
    assert updated.json()["confirm_before_delete"] is False
    assert client.get("/api/v1/settings").json()["theme"] == "dark"

    secret = "sk-12345678901234567890"
    rejected = client.patch("/api/v1/settings", json={"openai_api_key": secret})
    assert rejected.status_code == 422
    assert secret not in rejected.text


def test_credential_like_values_are_rejected_without_echo_or_storage(client: TestClient) -> None:
    secret = "sk-12345678901234567890"
    rejected_title = client.post("/api/v1/conversations", json={"title": f"api_key={secret}"})
    assert rejected_title.status_code == 422
    assert secret not in rejected_title.text

    conversation_id = client.post("/api/v1/conversations", json={}).json()["id"]
    rejected = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        json={"content": f"api_key={secret}"},
    )
    assert rejected.status_code == 422
    assert secret not in rejected.text
    assert client.get(f"/api/v1/conversations/{conversation_id}/messages").json()["items"] == []


def test_database_failure_returns_safe_message_without_internal_details(
    client: TestClient,
    database: Database,
) -> None:
    with database.engine.begin() as connection:
        connection.exec_driver_sql("DROP TABLE conversations")

    response = client.get("/api/v1/conversations")
    assert response.status_code == 503
    assert response.json() == {
        "code": "database_unavailable",
        "message": "The local database is temporarily unavailable.",
    }
    assert str(database.url.database) not in response.text
