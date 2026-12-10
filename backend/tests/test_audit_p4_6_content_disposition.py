"""Tests for P4.6 [M2]: RFC 6266/5987 Content-Disposition header injection protection."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.services.document_service import DocumentService
from app.services.export_service import build_content_disposition


def test_build_content_disposition_vietnamese_and_crlf_injection() -> None:
    """Vietnamese filename gets ASCII fallback + UTF-8 filename*; CR/LF/quotes are stripped."""
    vn_header = build_content_disposition("Bài giảng Chương 1 (Tiếng Việt).pdf")
    assert vn_header.startswith('attachment; filename="')
    assert "filename*=UTF-8''" in vn_header
    assert "\r" not in vn_header and "\n" not in vn_header
    assert "%C3%A0" in vn_header or "%E1%BA%A3" in vn_header

    injected = build_content_disposition('evil"\r\nX-Injected: yes\\bad.pdf')
    assert "\r" not in injected
    assert "\n" not in injected
    # No unescaped quote breaking out of filename="..."
    assert injected.count('"') == 2


@pytest.mark.asyncio
async def test_document_service_presigned_url_uses_safe_content_disposition() -> None:
    """DocumentService.get_document must use RFC 5987 Content-Disposition without raw interpolation."""
    doc_id = uuid.uuid4()
    user_id = uuid.uuid4()
    fake_doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        course_id=None,
        title="Malicious",
        original_file_name='report"\r\nSet-Cookie: pwn=1.pdf',
        file_type="application/pdf",
        file_size_bytes=123,
        storage_object_key="documents/key.pdf",
        status="embedded",
        processing_error=None,
        processing_error_code=None,
        page_count=1,
        total_chunks=1,
        chunks_processed=1,
        document_role="lecture",
        created_at=datetime.now(UTC),
        updated_at=datetime.now(UTC),
    )
    doc_repo = MagicMock()
    doc_repo.get_by_id_and_user = AsyncMock(return_value=fake_doc)
    storage = MagicMock()
    storage.generate_presigned_download_url = MagicMock(return_value="https://minio.local/signed")

    svc = DocumentService(document_repo=doc_repo, course_repo=MagicMock(), storage_client=storage)
    await svc.get_document(user_id=user_id, document_id=doc_id, generate_download_url=True)

    storage.generate_presigned_download_url.assert_called_once()
    cd = storage.generate_presigned_download_url.call_args.kwargs["response_headers"]["content-disposition"]
    assert "\r" not in cd and "\n" not in cd
    assert cd.count('"') == 2
    assert "filename*=UTF-8''" in cd
