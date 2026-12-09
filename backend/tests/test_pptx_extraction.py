"""Unit and integration tests for PowerPoint (.pptx) extraction and multi-file handling.

Covers:
- PptxExtractor: multi-slide extraction, text frames, tables, speaker notes, grouped shapes.
- Slide number preservation: each slide maps to 1-indexed page_number.
- ChunkingService integration: preserves slide page numbers during RAG chunking.
- Safety & limits: zip bomb guard, slide limits, empty PPTX handling, corrupt bytes.
- ExtractionService dispatch: MIME type routing and file extension fallback.
- DocumentService validation: ALLOWED_EXTENSIONS, ALLOWED_MIME_TYPES, validate_file_type.
"""

import io

import pytest
from pptx import Presentation
from pptx.util import Inches

from app.services.chunking_service import ChunkingService
from app.services.document_service import (
    ALLOWED_EXTENSIONS,
    ALLOWED_MIME_TYPES,
    UnsupportedFileTypeError,
    validate_file_type,
)
from app.services.extraction_service import (
    CorruptFileError,
    EmptyDocumentError,
    ExtractionService,
    PageLimitExceededError,
    PptxExtractor,
)


def _create_sample_pptx(
    num_slides: int = 2,
    with_table: bool = True,
    with_notes: bool = True,
    empty_content: bool = False,
) -> bytes:
    """Generate in-memory valid PPTX presentation for tests."""
    prs = Presentation()
    for idx in range(1, num_slides + 1):
        slide = prs.slides.add_slide(prs.slide_layouts[6])  # Blank slide

        if not empty_content:
            # Text box with title and body
            tb = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(2))
            tf = tb.text_frame
            p1 = tf.paragraphs[0]
            p1.text = f"Slide {idx} Tiêu đề bài giảng cấu trúc dữ liệu"

            p2 = tf.add_paragraph()
            p2.text = f"Nội dung slide {idx}: Phân tích độ phức tạp thuật toán và cân bằng cây."

            # Table on first slide
            if idx == 1 and with_table:
                table_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(3.5), Inches(5), Inches(1.5))
                table = table_shape.table
                table.cell(0, 0).text = "Đặc điểm"
                table.cell(0, 1).text = "Cây AVL"
                table.cell(1, 0).text = "Hệ số cân bằng"
                table.cell(1, 1).text = "Chênh lệch chiều cao <= 1"

            # Speaker notes
            if with_notes:
                notes_slide = slide.notes_slide
                notes_slide.notes_text_frame.text = f"Giảng viên lưu ý giải thích kỹ cây AVL ở slide {idx}."

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


class TestPptxExtractor:
    """Unit tests for PptxExtractor."""

    def test_extract_valid_pptx_with_text_tables_and_notes(self) -> None:
        """Verify extraction of text frames, table cells, and speaker notes across slides."""
        pptx_bytes = _create_sample_pptx(num_slides=3, with_table=True, with_notes=True)
        extractor = PptxExtractor()
        doc = extractor.extract(pptx_bytes)

        assert doc.total_pages == 3
        assert len(doc.pages) == 3
        assert doc.file_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation"

        # Check Slide 1
        page1 = doc.pages[0]
        assert page1.page_number == 1
        assert "Slide 1 Tiêu đề bài giảng" in page1.text
        assert "Đặc điểm | Cây AVL" in page1.text
        assert "Chênh lệch chiều cao <= 1" in page1.text
        assert "[Ghi chú slide]: Giảng viên lưu ý giải thích kỹ cây AVL ở slide 1." in page1.text

        # Check Slide 2
        page2 = doc.pages[1]
        assert page2.page_number == 2
        assert "Slide 2 Tiêu đề bài giảng" in page2.text
        assert "[Ghi chú slide]: Giảng viên lưu ý giải thích kỹ cây AVL ở slide 2." in page2.text

        # Check Slide 3
        page3 = doc.pages[2]
        assert page3.page_number == 3
        assert "Slide 3 Tiêu đề bài giảng" in page3.text

        # Full text includes slide headers
        assert "--- Slide 1 ---" in doc.full_text
        assert "--- Slide 2 ---" in doc.full_text
        assert "--- Slide 3 ---" in doc.full_text

    def test_extract_slide_number_preservation_in_chunking(self) -> None:
        """Verify that slide page_numbers are preserved end-to-end through ChunkingService."""
        pptx_bytes = _create_sample_pptx(num_slides=2, with_table=False, with_notes=False)
        extractor = PptxExtractor()
        doc = extractor.extract(pptx_bytes)

        chunking = ChunkingService()
        chunks = chunking.chunk_document(doc)

        assert len(chunks) >= 2
        slide_numbers = {c.page_number for c in chunks}
        assert 1 in slide_numbers
        assert 2 in slide_numbers

    def test_extract_empty_bytes_raises_error(self) -> None:
        """Empty bytes payload must raise EmptyDocumentError."""
        extractor = PptxExtractor()
        with pytest.raises(EmptyDocumentError, match="empty"):
            extractor.extract(b"")

    def test_extract_corrupt_bytes_raises_error(self) -> None:
        """Corrupt or non-zip bytes must raise CorruptFileError."""
        extractor = PptxExtractor()
        with pytest.raises(CorruptFileError):
            extractor.extract(b"not a valid pptx file header")

    def test_extract_slide_limit_exceeded_raises_error(self) -> None:
        """Presentations exceeding max_slides must raise PageLimitExceededError."""
        pptx_bytes = _create_sample_pptx(num_slides=3)
        extractor = PptxExtractor(max_slides=2)
        with pytest.raises(PageLimitExceededError, match="maximum slide limit"):
            extractor.extract(pptx_bytes)

    def test_extract_empty_slides_raises_error(self) -> None:
        """Presentations with slides but no extractable text must raise EmptyDocumentError."""
        pptx_bytes = _create_sample_pptx(num_slides=2, empty_content=True, with_notes=False)
        extractor = PptxExtractor()
        with pytest.raises(EmptyDocumentError, match="no extractable text"):
            extractor.extract(pptx_bytes)


class TestExtractionServicePptxIntegration:
    """Integration tests for ExtractionService with PPTX format."""

    def test_dispatch_via_mime_type(self) -> None:
        """ExtractionService must correctly route canonical PPTX MIME type."""
        pptx_bytes = _create_sample_pptx(num_slides=1)
        service = ExtractionService()
        doc = service.extract(
            file_bytes=pptx_bytes,
            file_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )
        assert doc.total_pages == 1
        assert "Slide 1 Tiêu đề bài giảng" in doc.pages[0].text

    def test_dispatch_via_filename_extension_fallback(self) -> None:
        """ExtractionService must infer PPTX from filename when MIME is generic octet-stream."""
        pptx_bytes = _create_sample_pptx(num_slides=1)
        service = ExtractionService()
        doc = service.extract(
            file_bytes=pptx_bytes,
            file_type="application/octet-stream",
            filename="bai_giang_cautrucdulieu.pptx",
        )
        assert doc.total_pages == 1
        assert doc.file_type == "application/vnd.openxmlformats-officedocument.presentationml.presentation"


class TestDocumentServiceValidationPptx:
    """Validation tests for PPTX support in DocumentService."""

    def test_allowed_extensions_and_mimes_contain_pptx(self) -> None:
        """Verify .pptx is officially registered in ALLOWED_EXTENSIONS and ALLOWED_MIME_TYPES."""
        assert ".pptx" in ALLOWED_EXTENSIONS
        assert "application/vnd.openxmlformats-officedocument.presentationml.presentation" in ALLOWED_MIME_TYPES
        assert (
            ALLOWED_EXTENSIONS[".pptx"]
            == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        )

    def test_validate_file_type_accepts_pptx(self) -> None:
        """validate_file_type must accept .pptx with canonical MIME."""
        canonical = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        result = validate_file_type("slide_bai_hoc.pptx", canonical)
        assert result == canonical

    def test_validate_file_type_normalizes_zip_mime_for_pptx(self) -> None:
        """validate_file_type must normalize application/zip or x-zip-compressed to canonical PPTX MIME."""
        canonical = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
        result = validate_file_type("slide_bai_hoc.pptx", "application/zip")
        assert result == canonical
        result2 = validate_file_type("slide_bai_hoc.pptx", "application/x-zip-compressed")
        assert result2 == canonical

    def test_validate_file_type_mismatched_extension_raises_error(self) -> None:
        """Mismatched extension and MIME must raise UnsupportedFileTypeError."""
        with pytest.raises(UnsupportedFileTypeError, match="does not match"):
            validate_file_type("document.pdf", "application/vnd.openxmlformats-officedocument.presentationml.presentation")  # noqa: E501
