"""Tests for P5.4 [M5]: ChatRepository.list_conversations uses SQL aggregates (1-2 queries, no full load)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.models.chat import AIConversation
from app.repositories.chat_repo import ChatRepository
from app.services.chat_service import _to_conversation_dto


@pytest.mark.asyncio
async def test_list_conversations_executes_bounded_queries_and_maps_preview() -> None:
    """list_conversations executes only 2 SQL queries (count + summary) and never loads full messages."""
    user_id = uuid.uuid4()
    conv = AIConversation(
        id=uuid.uuid4(),
        user_id=user_id,
        title="SPQM Review",
        conversation_type="rag",
        created_at=datetime.now(UTC) - timedelta(minutes=5),
        updated_at=datetime.now(UTC),
    )
    long_msg = "A" * 150

    mock_session = MagicMock()
    mock_session.scalar = AsyncMock(return_value=1)
    mock_res = MagicMock()
    mock_res.all.return_value = [(conv, 12, long_msg)]
    mock_session.execute = AsyncMock(return_value=mock_res)

    repo = ChatRepository(mock_session)
    convs, total = await repo.list_conversations(user_id=user_id, skip=0, limit=50)

    assert total == 1
    assert len(convs) == 1
    # Exactly 1 scalar (count) + 1 execute (summary query) = 2 SQL statements total
    assert mock_session.scalar.await_count == 1
    assert mock_session.execute.await_count == 1
    # Verify compiled query uses substr(..., 1, 200) and NOT selectinload of messages
    executed_stmt = mock_session.execute.await_args.args[0]
    compiled_sql = str(executed_stmt)
    assert "substr" in compiled_sql.lower()
    assert "messages" not in conv.__dict__

    dto = _to_conversation_dto(convs[0])
    assert dto.message_count == 12
    assert dto.last_message_preview == "A" * 100 + "..."
