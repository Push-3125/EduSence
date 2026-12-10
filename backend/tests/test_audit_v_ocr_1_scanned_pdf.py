"""Regression tests for V-OCR-1 (A3e): image-only scanned PDF returns SCANNED_PDF_NOT_SUPPORTED."""

from __future__ import annotations

import io
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from PIL import Image

from app.services.document_service import DocumentService, _to_dto
from app.services.extraction_service import (
    EmptyDocumentError,
    ExtractionService,
    PDFExtractor,
    ScannedPDFNotSupportedError,
)


def _make_image_only_pdf_bytes() -> bytes:
    """Create a valid 1-page PDF containing only an image (no selectable text layer)."""
    img = Image.new("RGB", (200, 100), color=(240, 240, 240))
    buf = io.BytesIO()
    img.save(buf, format="PDF")
    return buf.getvalue()


def test_v_ocr_1_pdf_extractor_raises_scanned_pdf_not_supported_error() -> None:
    """Image-only scanned PDF raises ScannedPDFNotSupportedError (subclass of EmptyDocumentError)."""
    scanned_bytes = _make_image_only_pdf_bytes()
    extractor = PDFExtractor()
    with pytest.raises(ScannedPDFNotSupportedError) as exc_info:
        extractor.extract(scanned_bytes)

    assert isinstance(exc_info.value, EmptyDocumentError)
    assert "ảnh scan" in str(exc_info.value)


@pytest.mark.asyncio
async def test_v_ocr_1_process_document_marks_failed_with_scanned_code_and_dto_message() -> None:
    """Processing an image-only PDF marks status='failed', processing_error_code='SCANNED_PDF_NOT_SUPPORTED'."""
    scanned_bytes = _make_image_only_pdf_bytes()
    doc_id = uuid.uuid4()
    user_id = uuid.uuid4()
    course_id = uuid.uuid4()
    now = datetime.now(UTC)

    doc = SimpleNamespace(
        id=doc_id,
        user_id=user_id,
        course_id=course_id,
        title="Scanned Lecture",
        original_file_name="scan.pdf",
        storage_object_key="u/c/scan.pdf",
        file_type="application/pdf",
        file_size_bytes=len(scanned_bytes),
        page_count=1,
        status="pending",
        total_chunks=0,
        chunks_processed=0,
        processing_error_code=None,
        created_at=now,
        updated_at=now,
        document_role="lecture",
        notebook_source_id=None,
        notebook_sync_status="PENDING",
    )

    session = MagicMock()
    session.commit = AsyncMock()

    async def _update(d, **kwargs):
        for k, v in kwargs.items():
            setattr(d, k, v)
        return d

    doc_repo = MagicMock()
    doc_repo.session = session
    doc_repo.get_by_id_and_user = AsyncMock(return_value=doc)
    doc_repo.claim_for_processing = AsyncMock(return_value=doc)
    doc_repo.update = AsyncMock(side_effect=_update)

    storage = MagicMock()
    storage.download_file = MagicMock(return_value=scanned_bytes)

    chunk_repo = MagicMock()
    chunk_repo.delete_chunks_by_document = AsyncMock()

    service = DocumentService(
        document_repo=doc_repo,
        course_repo=MagicMock(),
        storage_client=storage,
        chunk_repo=chunk_repo,
        extraction_service=ExtractionService(),
    )

    result = await service.process_document_ingestion(doc_id, user_id, raise_on_error=False)
    assert result.status == "failed"
    assert result.processing_error_code == "SCANNED_PDF_NOT_SUPPORTED"
    assert session.commit.await_count >= 2  # after claim + after failed update

    dto = _to_dto(result)
    assert dto.is_scanned_pdf is True
    assert dto.processing_error_code == "SCANNED_PDF_NOT_SUPPORTED"
    assert dto.scan_warning is not None
    assert "ảnh scan" in dto.scan_warning
