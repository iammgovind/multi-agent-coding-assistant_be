from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from coding_assistant.auth.db import init_db
from coding_assistant.auth.router import get_optional_current_user
from coding_assistant.auth.router import router as auth_router
from coding_assistant.config import get_settings
from coding_assistant.graph import CodingAssistantGraph
from coding_assistant.llm.factory import build_llm_provider


class AssistRequest(BaseModel):
    requirement: str = Field(min_length=10, max_length=5000)


class AssistResponse(BaseModel):
    status: str
    design: str
    artifacts: dict[str, str]
    tests: str
    review: str
    retrieved_context: list[str]
    user: str | None = None


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


app = FastAPI(
    title="Multi-Agent Coding Assistant",
    version="0.1.0",
    description="LangGraph coding assistant with RAG, MCP tooling, and auth.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix="/auth", tags=["Authentication"])


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/assist", response_model=AssistResponse)
def assist(
    request: AssistRequest,
    current_user: dict[str, Any] | None = Depends(get_optional_current_user),
) -> AssistResponse:
    settings = get_settings()
    graph = CodingAssistantGraph(settings=settings, llm=build_llm_provider(settings))
    result = graph.run(request.requirement)
    user_email = current_user["email"] if current_user else None
    return AssistResponse(
        status=result.status,
        design=result.design,
        artifacts={str(artifact.path): artifact.content for artifact in result.artifacts},
        tests=result.tests,
        review=result.review,
        retrieved_context=[str(doc.path) for doc in result.context],
        user=user_email,
    )

