"""Versioned web research endpoints with explicit source metadata and failures."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from app.research import ResearchService, ResearchSource, TavilySearchProvider, source_is_stale

router = APIRouter(prefix="/api/v1/research", tags=["research"])


class ResearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=500)


class SourceRead(BaseModel):
    title: str
    url: str
    content: str
    published_date: str | None
    retrieved_at: datetime
    is_stale: bool | None
    score: float | None


class ResearchResponse(BaseModel):
    query: str
    retrieved_at: datetime
    sources: list[SourceRead]
    failure: str | None
    report_markdown: str
    current_research: bool = True


def _source(source: ResearchSource, retrieved_at: datetime) -> SourceRead:
    return SourceRead(
        title=source.title,
        url=source.url,
        content=source.content,
        published_date=source.published_date,
        retrieved_at=retrieved_at,
        is_stale=source_is_stale(source, retrieved_at),
        score=source.score,
    )


@router.get("/status")
def research_status(request: Request) -> dict[str, object]:
    """Expose provider readiness, never provider credentials."""
    settings = request.app.state.settings
    return {
        "provider": "Tavily Search API",
        "configured": settings.tavily_api_key is not None,
        "provider_url": "https://api.tavily.com/search",
    }


@router.post("", response_model=ResearchResponse)
async def create_research(payload: ResearchRequest, request: Request) -> ResearchResponse:
    """Search public sources and return a downloadable, multi-source evidence report."""
    secret = request.app.state.settings.tavily_api_key
    if secret is None:
        raise HTTPException(
            status_code=503,
            detail={
                "code": "research_not_configured",
                "message": (
                    "Web research is not configured. Set JARVIS_TAVILY_API_KEY on the backend "
                    "to enable it."
                ),
            },
        )
    provider = TavilySearchProvider(secret.get_secret_value())
    try:
        result = await ResearchService(provider).research(payload.query)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    finally:
        await provider.close()
    return ResearchResponse(
        query=result.query,
        retrieved_at=result.retrieved_at,
        sources=[_source(source, result.retrieved_at) for source in result.sources],
        failure=result.failure,
        report_markdown=result.report_markdown,
        current_research=bool(result.sources),
    )
