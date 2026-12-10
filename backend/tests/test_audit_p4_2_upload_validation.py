"""Tests for P4.2 [H5][N6]: chunked upload streaming limit & binary magic-byte validation."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.core.upload_utils import (
    UploadFileTooLargeError,
    read_upload_file_limited,
    verify_file_magic_bytes,
)
from app.services.document_service import (
    DocumentService,
    FileTooLargeError,
    UnsupportedFileTypeError,
)
from app.services.practice_service import (
    UnsupportedFileTypeError as PracticeUnsupportedFileTypeError,
)
from app.services.practice_service import (
    validate_attempt_file_payload,
)


def _make_zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
    return buf.getvalue()


class _FakeStreamUpload:
    """Streams chunks lazily so tests can assert early abort before reading 60 MB."""

    def __init__(self, filename: str, content_type: str, total_size: int) -> None:
        self.filename = filename
        self.content_type = content_type
        self._remaining = total_size
        self.bytes_read = 0

    async def read(self, size: int = -1) -> bytes:
        if self._remaining <= 0:
            return b""
        n = self._remaining if size < 0 else min(size, self._remaining)
        self._remaining -= n
        self.bytes_read += n
        return b"A" * n


@pytest.mark.asyncio
async def test_read_upload_file_limited_aborts_early_on_60mb() -> None:
    """60 MB stream against 50 MB cap must fail immediately after 50 MB + 1 byte."""
    max_bytes = 50 * 1024 * 1024
    stream = _FakeStreamUpload("huge.pdf", "application/pdf", 60 * 1024 * 1024)

    with pytest.raises(UploadFileTooLargeError):
        await read_upload_file_limited(stream, max_bytes=max_bytes)

    assert stream.bytes_read == max_bytes + 1


@pytest.mark.asyncio
async def test_document_service_rejects_60mb_stream_with_file_too_large() -> None:
    """DocumentService.upload_document rejects 60 MB stream via chunked reader."""
    import uuid

    stream = _FakeStreamUpload("huge.pdf", "application/pdf", 60 * 1024 * 1024)
    svc = DocumentService(
        document_repo=MagicMock(),
        course_repo=MagicMock(),
        storage_client=MagicMock(),
    )
    with pytest.raises(FileTooLargeError):
        await svc.upload_document(
            user_id=uuid.uuid4(),
            file=stream,  # type: ignore[arg-type]
            plan_code="pro",
        )


@pytest.mark.asyncio
async def test_document_service_rejects_png_disguised_as_pdf() -> None:
    """A .pdf file whose bytes start with PNG signature must be rejected."""
    import uuid

    svc = DocumentService(
        document_repo=MagicMock(),
        course_repo=MagicMock(),
        storage_client=MagicMock(),
    )
    png_bytes = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRfake"
    with pytest.raises(UnsupportedFileTypeError, match="PDF"):
        await svc.upload_document(
            user_id=uuid.uuid4(),
            file=("fake.pdf", png_bytes, "application/pdf"),
            plan_code="pro",
        )


@pytest.mark.asyncio
async def test_document_service_rejects_plain_zip_renamed_to_docx() -> None:
    """A plain ZIP archive renamed to .docx (missing [Content_Types].xml & word/) must be rejected."""
    import uuid

    svc = DocumentService(
        document_repo=MagicMock(),
        course_repo=MagicMock(),
        storage_client=MagicMock(),
    )
    plain_zip = _make_zip({"hello.txt": b"not a docx"})
    with pytest.raises(UnsupportedFileTypeError, match="DOCX"):
        await svc.upload_document(
            user_id=uuid.uuid4(),
            file=(
                "spoofed.docx",
                plain_zip,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
            plan_code="pro",
        )


def test_verify_file_magic_bytes_accepts_valid_and_rejects_spoofed_formats() -> None:
    """Verify PDF, DOCX, PPTX, PNG, JPEG, and WEBP magic-byte rules."""
    verify_file_magic_bytes("ok.pdf", b"%PDF-1.7 body")
    verify_file_magic_bytes("ok.png", b"\x89PNG\r\n\x1a\nbody")
    verify_file_magic_bytes("ok.jpg", b"\xff\xd8\xff\xe0body")
    verify_file_magic_bytes("ok.webp", b"RIFF\x12\x34\x56\x78WEBPbody")
    verify_file_magic_bytes(
        "ok.docx",
        _make_zip({"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<doc/>"}),
    )
    verify_file_magic_bytes(
        "ok.pptx",
        _make_zip({"[Content_Types].xml": b"<Types/>", "ppt/presentation.xml": b"<p/>"}),
    )

    with pytest.raises(ValueError, match="PPTX"):
        verify_file_magic_bytes("bad.pptx", _make_zip({"random.txt": b"nope"}))

    with pytest.raises(ValueError, match="WEBP"):
        verify_file_magic_bytes("bad.webp", b"RIFF\x00\x00\x00\x00AVI ")

    with pytest.raises(PracticeUnsupportedFileTypeError):
        validate_attempt_file_payload("bad.docx", _make_zip({"evil.exe": b"MZ"}))


def test_azure_caddyfile_enforces_request_body_max_size() -> None:
    """deploy/azure/Caddyfile must configure request_body max_size."""
    caddyfile = Path(__file__).resolve().parents[2] / "deploy" / "azure" / "Caddyfile"
    content = caddyfile.read_text(encoding="utf-8")
    assert "request_body" in content
    assert "max_size" in content
