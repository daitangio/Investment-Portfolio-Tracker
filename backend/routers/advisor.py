"""AI Advisor router — chat, session history, streaming."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, desc

from database import get_db
from shared.models import AdvisorConversation, User
from shared.auth import get_current_user
from services.ai_advisor_service import (
    AIAdvisorService,
    AdvisorProviderMismatchError,
    AdvisorSessionNotFoundError,
    normalize_session_id,
)
from services.portfolio_engine import PortfolioEngine
from services.analytics_engine import AnalyticsEngine
from services.market_data_service import MarketDataService

router = APIRouter()


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    # Omitted means Mistral for a new chat, or the stored provider for an existing one.
    provider: Optional[str] = None  # "claude" | "openai" | "gemini" | "ollama" | "lmstudio" | "mistral"


class ChatResponse(BaseModel):
    content: str
    session_id: str
    provider: str
    tool_calls: list[str]
    input_tokens: int
    output_tokens: int


class ConversationSummary(BaseModel):
    id: str
    title: Optional[str]
    provider: str
    last_active_at: datetime
    total_input_tokens: int
    total_output_tokens: int
    message_count: int


class ConversationMessage(BaseModel):
    role: str
    content: str
    created_at: Optional[datetime] = None


class ConversationMessagesResponse(BaseModel):
    session_id: str
    provider: str
    messages: list[ConversationMessage]


def _get_advisor(db: AsyncSession) -> AIAdvisorService:
    market = MarketDataService()
    portfolio = PortfolioEngine(db, market)
    analytics = AnalyticsEngine(portfolio, market)
    return AIAdvisorService(db, portfolio, analytics, market)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Send a message to the AI portfolio advisor.
    The advisor has access to your real portfolio data via tool use.
    """
    advisor = _get_advisor(db)
    try:
        response = await advisor.chat(
            user=current_user,
            message=body.message,
            session_id=body.session_id,
            provider=body.provider,
        )
    except AdvisorSessionNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except AdvisorProviderMismatchError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return ChatResponse(
        content=response.content,
        session_id=response.session_id,
        provider=response.provider,
        tool_calls=response.tool_calls,
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
    )


@router.get("/chat/stream")
async def stream_chat(
    message: str,
    session_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Stream AI advisor response via Server-Sent Events."""
    advisor = _get_advisor(db)

    async def event_generator():
        try:
            async for token in advisor.stream_chat(
                user=current_user,
                message=message,
                session_id=session_id,
            ):
                yield f"data: {token}\n\n"
            yield "data: [DONE]\n\n"
        except Exception as e:
            yield f"data: [ERROR] {str(e)}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/sessions", response_model=list[ConversationSummary])
async def list_sessions(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all conversation sessions for the current user."""
    result = await db.execute(
        select(AdvisorConversation)
        .where(AdvisorConversation.user_id == current_user.id)
        .order_by(desc(AdvisorConversation.last_active_at))
        .limit(50)
    )
    convs = result.scalars().all()
    return [
        ConversationSummary(
            id=c.id,
            title=c.title,
            provider=c.provider,
            last_active_at=c.last_active_at,
            total_input_tokens=c.total_input_tokens,
            total_output_tokens=c.total_output_tokens,
            message_count=len(c.messages) // 2,  # user + assistant pairs
        )
        for c in convs
    ]


@router.get("/sessions/{session_id}/messages", response_model=ConversationMessagesResponse)
async def get_session_messages(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get full message history for a session."""
    normalized_session_id = normalize_session_id(session_id)
    if normalized_session_id is None:
        raise HTTPException(status_code=404, detail="Session not found")
    result = await db.execute(
        select(AdvisorConversation).where(
            AdvisorConversation.id == normalized_session_id,
            AdvisorConversation.user_id == current_user.id,
        )
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Session not found")

    # Extract user-facing messages, preserving metadata when it exists.
    messages = []
    for msg in conv.messages:
        role = msg.get("role", "")
        if role not in ("user", "assistant"):
            continue
        content = msg.get("content", "")
        created_at = msg.get("created_at")
        if isinstance(content, str):
            messages.append({
                "role": role, "content": content, "created_at": created_at,
            })
        elif isinstance(content, list):
            text = " ".join(
                block.get("text", "") for block in content
                if isinstance(block, dict) and block.get("type") == "text"
            )
            if text:
                messages.append({
                    "role": role, "content": text, "created_at": created_at,
                })

    return ConversationMessagesResponse(
        session_id=normalized_session_id,
        provider=conv.provider,
        messages=messages,
    )


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    normalized_session_id = normalize_session_id(session_id)
    if normalized_session_id is None:
        raise HTTPException(status_code=404, detail="Session not found")
    result = await db.execute(
        select(AdvisorConversation).where(
            AdvisorConversation.id == normalized_session_id,
            AdvisorConversation.user_id == current_user.id,
        )
    )
    conv = result.scalar_one_or_none()
    if not conv:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.delete(conv)
    await db.commit()
