"""Document text extraction service for PDF, DOCX, and images (TASK-M3-04).

Extracts raw text and page-level metadata from supported university study document
formats in accordance with DECISION-PROP-03 (max 20 MB, max 100 PDF pages).
"""

import io
import logging
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

import docx
from PIL import Image
from pypdf import PdfReader

logger = logging.getLogger("edusense.extraction")

# Maximum permitted pages for PDF documents (configurable via settings.max_document_pages)
MAX_PDF_PAGES: int = 500


# ---------------------------------------------------------------------------
# Domain Data Structures
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ExtractedPage:
    """Extracted text content from a single page of a document.

    Attributes:
        page_number: 1-indexed page number (satisfies ck_document_chunks_page).
        text: Normalized text content extracted from this page.
    """

    page_number: int
    text: str


@dataclass(frozen=True)
class ExtractedDocument:
    """Full extracted document representation with page-level segments.

    Attributes:
        pages: List of ExtractedPage items preserving per-page text and numbers.
        total_pages: Total count of pages detected in the source document.
        full_text: Aggregated normalized text across all pages.
        file_type: MIME type of the processed source document.
        is_scanned_pdf: True if a high ratio of PDF pages appear to be image-only scans.
        scan_warning: Optional Vietnamese warning when scanned PDF exceeds OCR page cap.
    """

    pages: list[ExtractedPage]
    total_pages: int
    full_text: str
    file_type: str
    is_scanned_pdf: bool = False
    scan_warning: str | None = None


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class ExtractionError(Exception):
    """Base domain exception for document text extraction failures."""


class CorruptFileError(ExtractionError):
    """Raised when file bytes are corrupt or unreadable by underlying parsers."""


class UnsupportedFileTypeError(ExtractionError):
    """Raised when MIME type or extension is not supported for text extraction."""


class PageLimitExceededError(ExtractionError):
    """Raised when document page count exceeds allowed maximum (e.g. >100 for PDF)."""


class EmptyDocumentError(ExtractionError):
    """Raised when document has 0 pages or contains no extractable text."""


class ScannedPDFNotSupportedError(EmptyDocumentError):
    """Raised when a PDF has pages but no selectable text layer (image-only scanned PDF)."""


class GeminiOCRDisabledError(ExtractionError):
    """Raised when OCR via Gemini is attempted or requested but disabled in settings."""


# ---------------------------------------------------------------------------
# OCR Handler Protocol & Default Implementation
# ---------------------------------------------------------------------------


class OCRHandler(Protocol):
    """Protocol for OCR engines transforming PIL Image into extracted text."""

    def __call__(self, image: Image.Image) -> str:
        """Process PIL Image and return extracted text."""
        ...


def gemini_ocr_engine(image: Image.Image, mime_type: str = "image/png") -> str:
    """OCR handler using Gemini Multimodal vision when ENABLE_GEMINI_OCR is True.

    Raises:
        GeminiOCRDisabledError: If settings.enable_gemini_ocr is False.
    """
    from app.core.config import settings

    if not getattr(settings, "enable_gemini_ocr", False):
        raise GeminiOCRDisabledError(
            "Gemini OCR is disabled by configuration (ENABLE_GEMINI_OCR=False)."
        )

    buf = io.BytesIO()
    fmt = image.format or "PNG"
    image.save(buf, format=fmt)
    img_bytes = buf.getvalue()

    from app.clients.ai_client import RemoteLLMAdapter, get_ai_client

    adapter = RemoteLLMAdapter(ai_client=get_ai_client())
    return adapter.extract_text_from_image(img_bytes, mime_type=f"image/{fmt.lower()}")


def _default_ocr_engine(image: Image.Image) -> str:
    """Default OCR handler attempting pytesseract with silent fallback.

    Args:
        image: PIL Image instance.

    Returns:
        Extracted text if pytesseract is installed and succeeds, else empty string.
    """
    try:
        import pytesseract  # type: ignore

        return str(pytesseract.image_to_string(image)).strip()
    except (ImportError, RuntimeError, OSError, ValueError) as exc:
        logger.warning("Default OCR execution unavailable or failed: %s", exc)
        return ""


# ---------------------------------------------------------------------------
# Extractor Implementations
# ---------------------------------------------------------------------------


class PDFExtractor:
    """Extractor for Portable Document Format (.pdf) files using pypdf."""

    def __init__(self, max_pages: int | None = None) -> None:
        if max_pages is not None:
            self.max_pages = max_pages
        else:
            try:
                from app.core.config import settings

                raw_max = (
                    getattr(settings, "max_document_pages", None)
                    or getattr(settings, "max_pdf_pages", MAX_PDF_PAGES)
                    or MAX_PDF_PAGES
                )
                self.max_pages = int(raw_max)
            except Exception:
                self.max_pages = MAX_PDF_PAGES
        try:
            from app.core.config import settings

            self.max_scan_ocr_pages = int(getattr(settings, "max_scan_ocr_pages", 30))
        except Exception:
            self.max_scan_ocr_pages = 30

    def extract(self, file_bytes: bytes) -> ExtractedDocument:
        """Extract text per page from PDF bytes.

        Args:
            file_bytes: Raw binary content of the PDF.

        Returns:
            ExtractedDocument containing pages, total_pages, full_text.

        Raises:
            EmptyDocumentError: If file has 0 pages or no extractable text.
            PageLimitExceededError: If page count exceeds max_pages.
            CorruptFileError: If bytes are corrupt or not a valid PDF.
        """
        if not file_bytes:
            raise EmptyDocumentError("PDF document is empty (0 bytes).")

        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if reader.is_encrypted:
                # Attempt decryption with empty password for unencrypted permissions
                try:
                    decrypted = reader.decrypt("")
                    if decrypted == 0:
                        raise CorruptFileError("PDF is encrypted and password-protected.")
                except Exception as exc:
                    raise CorruptFileError(f"PDF is encrypted: {exc}") from exc

            page_count = len(reader.pages)
        except (EmptyDocumentError, CorruptFileError, PageLimitExceededError):
            raise
        except Exception as exc:
            raise CorruptFileError(f"Corrupt or invalid PDF file: {exc}") from exc

        if page_count == 0:
            raise EmptyDocumentError("PDF document has 0 pages.")

        if page_count > self.max_pages:
            raise PageLimitExceededError(
                f"PDF exceeds maximum page limit of {self.max_pages} pages (found {page_count} pages)."
            )

        pages: list[ExtractedPage] = []
        has_any_text = False
        has_any_images = False
        low_text_pages = 0

        for idx, page in enumerate(reader.pages):
            try:
                raw_text = page.extract_text() or ""
            except (ValueError, KeyError, TypeError, IndexError, OSError, RuntimeError) as exc:
                logger.warning("Failed to extract text from PDF page %d: %s", idx + 1, exc)
                raw_text = ""

            if not has_any_images:
                try:
                    has_any_images = bool(getattr(page, "images", None))
                except Exception:
                    has_any_images = False

            cleaned = self._normalize_whitespace(raw_text)
            if cleaned:
                has_any_text = True
            if len(cleaned) < 25:
                low_text_pages += 1
            pages.append(ExtractedPage(page_number=idx + 1, text=cleaned))

        is_scanned = page_count > 0 and (low_text_pages / page_count) >= 0.6
        scan_warning: str | None = None
        if is_scanned and page_count > self.max_scan_ocr_pages:
            scan_warning = (
                f"Tài liệu PDF có nhiều trang dạng ảnh scan ({low_text_pages}/{page_count} trang) "
                f"vượt giới hạn {self.max_scan_ocr_pages} trang OCR; hệ thống chỉ xử lý phần văn bản trích xuất được."
            )
        elif is_scanned:
            scan_warning = (
                f"Tài liệu PDF có {low_text_pages}/{page_count} trang ít hoặc không có lớp văn bản (có thể là bản scan)."  # noqa: E501
            )

        if not has_any_text:
            if has_any_images:
                raise ScannedPDFNotSupportedError(
                    "Tài liệu dạng ảnh scan chưa được hỗ trợ. Vui lòng dùng PDF có thể chọn/copy được chữ."
                )
            raise EmptyDocumentError("PDF document contains no extractable text.")

        full_text = "\n\n".join(p.text for p in pages if p.text).strip()

        return ExtractedDocument(
            pages=pages,
            total_pages=page_count,
            full_text=full_text,
            file_type="application/pdf",
            is_scanned_pdf=is_scanned,
            scan_warning=scan_warning,
        )

    @staticmethod
    def _normalize_whitespace(text: str) -> str:
        """Strip control characters, normalize Vietnamese Unicode/whitespace, and collapse spaces."""
        if not text:
            return ""
        # Normalize Vietnamese Unicode to NFC so decomposed diacritics don't split
        text = unicodedata.normalize("NFC", text)
        # Replace non-breaking spaces and zero-width characters common in PDFs
        text = text.replace("\u00a0", " ").replace("\u200b", "").replace("\ufeff", "")
        # Standardize line endings to LF
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        # Remove soft hyphens / spurious line-break hyphens inside words
        text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
        lines = [line.strip() for line in text.split("\n")]
        result_lines: list[str] = []
        consecutive_empty = 0
        for line in lines:
            if not line:
                consecutive_empty += 1
                if consecutive_empty <= 1:
                    result_lines.append("")
            else:
                consecutive_empty = 0
                cleaned_line = re.sub(r"[ \t]+", " ", line)
                # Remove stray spaces before Vietnamese/standard punctuation
                cleaned_line = re.sub(r"\s+([,.;:!?])", r"\1", cleaned_line)
                result_lines.append(cleaned_line)
        return "\n".join(result_lines).strip()


def _extract_docx_app_pages(file_bytes: bytes) -> int | None:
    """Safely extract positive <Pages> count from DOCX docProps/app.xml if present."""
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as zf:
            if "docProps/app.xml" not in zf.namelist():
                return None
            info = zf.getinfo("docProps/app.xml")
            if info.file_size > 1_000_000:
                return None
            xml_bytes = zf.read("docProps/app.xml")
    except Exception:
        return None

    upper_head = xml_bytes[:1024].upper()
    if b"<!DOCTYPE" in upper_head or b"<!ENTITY" in upper_head:
        return None

    try:
        root = ET.fromstring(xml_bytes)
    except ET.ParseError:
        return None

    for elem in root.iter():
        if elem.tag.rsplit("}", 1)[-1] == "Pages" and elem.text:
            try:
                parsed = int(elem.text.strip())
            except ValueError:
                return None
            if parsed > 0:
                return parsed
    return None


def _paragraph_page_break_flags(paragraph: Any) -> tuple[bool, bool]:
    """Return (break_before_text, break_after_text) based on WordprocessingML break elements."""
    break_before = False
    break_after = False
    seen_text = False
    for elem in paragraph._element.iter():
        local_name = elem.tag.rsplit("}", 1)[-1]
        if local_name == "t" and (elem.text or "").strip():
            seen_text = True
        elif local_name == "lastRenderedPageBreak":
            if seen_text:
                break_after = True
            else:
                break_before = True
        elif local_name == "br":
            br_type = next(
                (v for k, v in elem.attrib.items() if k.rsplit("}", 1)[-1] == "type"),
                "",
            )
            if br_type == "page":
                if seen_text:
                    break_after = True
                else:
                    break_before = True
    return break_before, break_after


class DocxExtractor:
    """Extractor for Microsoft Word (.docx) files using python-docx."""

    def extract(self, file_bytes: bytes) -> ExtractedDocument:
        """Extract text from paragraphs and table cells in DOCX bytes.

        Args:
            file_bytes: Raw binary content of the DOCX file.

        Returns:
            ExtractedDocument containing logical pages and full_text.

        Raises:
            EmptyDocumentError: If file has no extractable text or is 0 bytes.
            CorruptFileError: If file is not a valid DOCX package.
        """
        if not file_bytes:
            raise EmptyDocumentError("DOCX document is empty (0 bytes).")

        try:
            doc = docx.Document(io.BytesIO(file_bytes))
        except (EmptyDocumentError, CorruptFileError):
            raise
        except Exception as exc:
            raise CorruptFileError(f"Corrupt or invalid DOCX document: {exc}") from exc

        page_buckets: list[list[str]] = [[]]

        # Extract paragraphs and split on explicit or rendered page breaks
        for paragraph in doc.paragraphs:
            break_before, break_after = _paragraph_page_break_flags(paragraph)
            if break_before and page_buckets[-1]:
                page_buckets.append([])

            text = paragraph.text.strip()
            if text:
                cleaned = re.sub(r"[ \t]+", " ", text)
                page_buckets[-1].append(cleaned)

            if break_after and page_buckets[-1]:
                page_buckets.append([])

        # Extract table cells into the trailing non-empty page bucket
        table_parts: list[str] = []
        for table in doc.tables:
            for row in table.rows:
                row_cells: list[str] = []
                for cell in row.cells:
                    ct = cell.text.strip()
                    if ct and (not row_cells or ct != row_cells[-1]):
                        cleaned = re.sub(r"[ \t]+", " ", ct)
                        row_cells.append(cleaned)
                if row_cells:
                    table_parts.append(" | ".join(row_cells))

        non_empty_buckets = [b for b in page_buckets if b]
        if table_parts:
            if non_empty_buckets:
                non_empty_buckets[-1].extend(table_parts)
            else:
                non_empty_buckets = [table_parts]

        if not non_empty_buckets:
            raise EmptyDocumentError("DOCX document contains no extractable text.")

        pages = [
            ExtractedPage(page_number=idx, text="\n\n".join(bucket))
            for idx, bucket in enumerate(non_empty_buckets, start=1)
        ]
        full_text = "\n\n".join(p.text for p in pages).strip()
        app_pages = _extract_docx_app_pages(file_bytes)
        total_pages = max(len(pages), app_pages or 1)

        return ExtractedDocument(
            pages=pages,
            total_pages=total_pages,
            full_text=full_text,
            file_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )


class PptxExtractor:
    """Extractor for Microsoft PowerPoint (.pptx) presentations using python-pptx."""

    def __init__(
        self,
        max_slides: int = 300,
        ocr_handler: Callable[[Image.Image], str] | None = None,
        enable_gemini_ocr: bool | None = None,
    ) -> None:
        self.max_slides = max_slides
        self._explicit_ocr_handler = ocr_handler is not None
        self.ocr_handler = ocr_handler or _default_ocr_engine
        if enable_gemini_ocr is not None:
            self.enable_gemini_ocr = enable_gemini_ocr
        else:
            try:
                from app.core.config import settings

                self.enable_gemini_ocr = getattr(settings, "enable_gemini_ocr", False)
            except Exception:
                self.enable_gemini_ocr = False

    def _check_zip_bomb(
        self,
        file_bytes: bytes,
        max_uncompressed_bytes: int = 100 * 1024 * 1024,
        max_ratio: float = 100.0,
    ) -> None:
        """Validate zip file structure against decompression bomb attacks."""
        import zipfile

        try:
            with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as zf:
                total_uncompressed = 0
                compressed_size = len(file_bytes)
                for info in zf.infolist():
                    total_uncompressed += info.file_size
                    if total_uncompressed > max_uncompressed_bytes:
                        raise CorruptFileError(
                            f"PPTX file exceeded safe decompression limit ({total_uncompressed} > {max_uncompressed_bytes} bytes)."  # noqa: E501
                        )
                if compressed_size > 0 and (total_uncompressed / compressed_size) > max_ratio:
                    raise CorruptFileError(
                        f"PPTX compression ratio ({total_uncompressed / compressed_size:.1f}) exceeds safe threshold ({max_ratio})."  # noqa: E501
                    )
        except zipfile.BadZipFile as exc:
            raise CorruptFileError(f"Corrupt or invalid PPTX (bad zip package): {exc}") from exc
        except (CorruptFileError, EmptyDocumentError, PageLimitExceededError):
            raise
        except Exception as exc:
            raise CorruptFileError(f"Error inspecting PPTX package: {exc}") from exc

    def _extract_shape_text(self, shape, ocr_images: bool = True) -> list[str]:
        """Recursively extract text, tables, and images from shapes and grouped shapes."""
        parts: list[str] = []

        # 1. Text frame
        if getattr(shape, "has_text_frame", False) and shape.text_frame:
            for p in shape.text_frame.paragraphs:
                p_text = p.text.strip()
                if p_text:
                    cleaned = re.sub(r"[ \t]+", " ", p_text)
                    parts.append(cleaned)

        # 2. Table
        if getattr(shape, "has_table", False) and shape.table:
            for row in shape.table.rows:
                row_cells: list[str] = []
                for cell in row.cells:
                    ct = cell.text.strip()
                    if ct and (not row_cells or ct != row_cells[-1]):
                        cleaned = re.sub(r"[ \t]+", " ", ct)
                        row_cells.append(cleaned)
                if row_cells:
                    parts.append(" | ".join(row_cells))

        # 3. Grouped shapes
        if hasattr(shape, "shapes"):
            try:
                for sub_shape in shape.shapes:
                    parts.extend(self._extract_shape_text(sub_shape, ocr_images=ocr_images))
            except Exception as exc:
                logger.debug("Failed traversing grouped shape: %s", exc)

        # 4. Image in shape (with OCR fallback when explicitly enabled)
        if ocr_images and hasattr(shape, "image") and (self.enable_gemini_ocr or self._explicit_ocr_handler):
            try:
                img_blob = shape.image.blob
                if img_blob:
                    img = Image.open(io.BytesIO(img_blob))
                    img_text = ""
                    try:
                        img_text = self.ocr_handler(img).strip()
                    except Exception:
                        img_text = ""
                    if not img_text and self.enable_gemini_ocr:
                        try:
                            img_text = gemini_ocr_engine(img, mime_type="image/png").strip()
                        except Exception as exc:
                            logger.debug("Gemini OCR on PPTX slide image failed: %s", exc)
                    if img_text:
                        parts.append(f"[Nội dung từ hình ảnh]: {img_text}")
            except Exception as exc:
                logger.debug("Failed extracting image from shape: %s", exc)

        return parts

    def extract(self, file_bytes: bytes) -> ExtractedDocument:
        """Extract text per slide from PowerPoint (.pptx) presentation bytes.

        Args:
            file_bytes: Raw binary content of the PPTX file.

        Returns:
            ExtractedDocument containing pages (per slide, 1-indexed), total_pages, full_text.

        Raises:
            EmptyDocumentError: If file has 0 slides, contains no extractable text, or is 0 bytes.
            PageLimitExceededError: If slide count exceeds allowed maximum (max_slides).
            CorruptFileError: If file is not a valid PPTX package or fails decompression safety checks.
        """
        if not file_bytes:
            raise EmptyDocumentError("PPTX document is empty (0 bytes).")

        self._check_zip_bomb(file_bytes)

        try:
            from pptx import Presentation

            prs = Presentation(io.BytesIO(file_bytes))
        except (EmptyDocumentError, CorruptFileError, PageLimitExceededError):
            raise
        except Exception as exc:
            raise CorruptFileError(f"Corrupt or invalid PPTX presentation: {exc}") from exc

        slide_count = len(prs.slides)
        if slide_count == 0:
            raise EmptyDocumentError("PPTX presentation has 0 slides.")

        if slide_count > self.max_slides:
            raise PageLimitExceededError(
                f"PPTX exceeds maximum slide limit of {self.max_slides} slides (found {slide_count} slides)."
            )

        pages: list[ExtractedPage] = []
        has_any_text = False

        for slide_idx, slide in enumerate(prs.slides, start=1):
            slide_parts: list[str] = []

            for shape in slide.shapes:
                try:
                    extracted_parts = self._extract_shape_text(shape, ocr_images=True)
                    slide_parts.extend(extracted_parts)
                except Exception as exc:
                    logger.warning("Error extracting shape in slide %d: %s", slide_idx, exc)

            # Speaker notes
            if getattr(slide, "has_notes_slide", False) and slide.notes_slide:
                try:
                    notes_tf = getattr(slide.notes_slide, "notes_text_frame", None)
                    if notes_tf and notes_tf.text.strip():
                        notes_text = re.sub(r"[ \t]+", " ", notes_tf.text.strip())
                        slide_parts.append(f"[Ghi chú slide]: {notes_text}")
                except Exception as exc:
                    logger.debug("Error extracting notes from slide %d: %s", slide_idx, exc)

            slide_text = "\n".join(slide_parts).strip()
            if slide_text:
                has_any_text = True
            pages.append(ExtractedPage(page_number=slide_idx, text=slide_text))

        if not has_any_text:
            raise EmptyDocumentError("PPTX presentation contains no extractable text.")

        full_text = "\n\n".join(
            f"--- Slide {p.page_number} ---\n{p.text}" for p in pages if p.text
        ).strip()

        return ExtractedDocument(
            pages=pages,
            total_pages=slide_count,
            full_text=full_text,
            file_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )


class ImageExtractor:
    """Extractor for raster images (PNG, JPEG, WEBP) using PIL and OCR."""

    def __init__(
        self,
        ocr_handler: Callable[[Image.Image], str] | None = None,
        enable_gemini_ocr: bool | None = None,
    ) -> None:
        self.ocr_handler = ocr_handler or _default_ocr_engine
        if enable_gemini_ocr is not None:
            self.enable_gemini_ocr = enable_gemini_ocr
        else:
            from app.core.config import settings

            self.enable_gemini_ocr = getattr(settings, "enable_gemini_ocr", False)

    def extract(self, file_bytes: bytes, file_type: str = "image/png") -> ExtractedDocument:
        """Validate image bytes, inspect dimensions/format, and run OCR extraction.

        Args:
            file_bytes: Raw binary content of the image.
            file_type: Canonical MIME type (e.g. 'image/png', 'image/jpeg').

        Returns:
            ExtractedDocument containing OCR text and single page record.

        Raises:
            EmptyDocumentError: If OCR produces no text or file is 0 bytes.
            CorruptFileError: If bytes are invalid or image cannot be decoded.
            ExtractionError: If OCR processing raises an unexpected exception.
        """
        if not file_bytes:
            raise EmptyDocumentError("Image file is empty (0 bytes).")

        try:
            # 1. Verify byte integrity
            verify_img = Image.open(io.BytesIO(file_bytes))
            verify_img.verify()

            # 2. Re-open for dimensions and OCR execution
            img = Image.open(io.BytesIO(file_bytes))
            width, height = img.size
            if width <= 0 or height <= 0:
                raise CorruptFileError("Image has invalid dimensions (width/height <= 0).")
            img_format = img.format or "IMAGE"
        except (EmptyDocumentError, CorruptFileError):
            raise
        except Exception as exc:
            raise CorruptFileError(f"Corrupt or invalid image file: {exc}") from exc

        # 3. Perform OCR extraction
        try:
            extracted_text = self.ocr_handler(img).strip()
        except GeminiOCRDisabledError:
            raise
        except Exception as exc:
            raise ExtractionError(f"OCR processing failed: {exc}") from exc

        # Fallback to Gemini OCR if local OCR returned empty and Gemini OCR is enabled
        if not extracted_text and self.enable_gemini_ocr:
            try:
                extracted_text = gemini_ocr_engine(img, mime_type=file_type).strip()
            except GeminiOCRDisabledError:
                raise
            except Exception as exc:
                logger.warning("Gemini OCR fallback failed: %s", exc)

        if not extracted_text:
            raise EmptyDocumentError(
                f"Image ({img_format}, {width}x{height}) contains no extractable text."
            )

        return ExtractedDocument(
            pages=[ExtractedPage(page_number=1, text=extracted_text)],
            total_pages=1,
            full_text=extracted_text,
            file_type=file_type,
        )


# ---------------------------------------------------------------------------
# Main Extraction Service & Dependency Injection
# ---------------------------------------------------------------------------


class ExtractionService:
    """Main extraction service dispatching document parsing by MIME type."""

    def __init__(
        self,
        pdf_extractor: PDFExtractor | None = None,
        docx_extractor: DocxExtractor | None = None,
        pptx_extractor: PptxExtractor | None = None,
        image_extractor: ImageExtractor | None = None,
    ) -> None:
        self.pdf_extractor = pdf_extractor or PDFExtractor()
        self.docx_extractor = docx_extractor or DocxExtractor()
        self.pptx_extractor = pptx_extractor or PptxExtractor()
        self.image_extractor = image_extractor or ImageExtractor()

    def extract(
        self,
        file_bytes: bytes,
        file_type: str,
        filename: str | None = None,
    ) -> ExtractedDocument:
        """Extract text content and page metadata from binary file payload.

        Args:
            file_bytes: Raw binary content of the file.
            file_type: MIME type string (e.g. 'application/pdf').
            filename: Optional original filename for MIME type extension fallback.

        Returns:
            ExtractedDocument instance containing pages and full text.

        Raises:
            EmptyDocumentError: If document is empty (0 bytes) or has no extractable text.
            UnsupportedFileTypeError: If file type is not supported.
            PageLimitExceededError: If page count exceeds allowed limits.
            CorruptFileError: If file bytes cannot be parsed.
            ExtractionError: Base domain error for extraction failures.
        """
        if not file_bytes:
            raise EmptyDocumentError("Document file is empty (0 bytes).")

        mime = file_type.strip().lower() if file_type else ""

        # If MIME type is missing or generic octet-stream, infer from filename extension
        if (not mime or mime == "application/octet-stream") and filename:
            ext = Path(filename).suffix.lower()
            extension_map = {
                ".pdf": "application/pdf",
                ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                ".ppt": "application/vnd.ms-powerpoint",
                ".png": "image/png",
                ".jpg": "image/jpeg",
                ".jpeg": "image/jpeg",
                ".webp": "image/webp",
                ".txt": "text/plain",
                ".md": "text/markdown",
                ".py": "text/x-python",
                ".js": "text/javascript",
                ".ts": "text/typescript",
                ".java": "text/x-java-source",
                ".cpp": "text/x-c++src",
                ".c": "text/x-csrc",
                ".cs": "text/x-csharp",
                ".html": "text/html",
                ".css": "text/css",
                ".json": "application/json",
                ".sql": "text/x-sql",
            }
            mime = extension_map.get(ext, mime)

        if mime == "application/pdf":
            return self.pdf_extractor.extract(file_bytes)
        elif mime in (
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/docx",
            "application/msword",
        ):
            return self.docx_extractor.extract(file_bytes)
        elif mime in (
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            "application/pptx",
            "application/vnd.ms-powerpoint",
        ):
            return self.pptx_extractor.extract(file_bytes)
        elif mime.startswith("image/"):
            return self.image_extractor.extract(file_bytes, file_type=mime)
        elif mime.startswith("text/") or mime in (
            "application/json",
            "application/javascript",
            "application/x-javascript",
            "application/xml",
        ):
            if b"\x00" in file_bytes:
                raise CorruptFileError("Nội dung tệp văn bản chứa ký tự nhị phân không hợp lệ.")
            try:
                decoded_text = file_bytes.decode("utf-8")
            except UnicodeDecodeError:
                try:
                    decoded_text = file_bytes.decode("latin-1")
                except Exception as exc:
                    raise CorruptFileError(f"Không thể giải mã nội dung tệp văn bản: {exc}") from exc
            cleaned = re.sub(r"[ \t]+", " ", decoded_text).strip()
            if not cleaned:
                raise EmptyDocumentError("Tệp văn bản rỗng hoặc không có nội dung chữ.")
            return ExtractedDocument(
                pages=[ExtractedPage(page_number=1, text=cleaned)],
                total_pages=1,
                full_text=cleaned,
                file_type=mime,
            )
        else:
            raise UnsupportedFileTypeError(
                f"Unsupported file type for text extraction: '{file_type}'."
            )

    # Alias for API compatibility across services
    extract_text = extract


def get_extraction_service() -> ExtractionService:
    """FastAPI dependency injection provider for ExtractionService."""
    return ExtractionService()


__all__ = [
    "MAX_PDF_PAGES",
    "CorruptFileError",
    "DocxExtractor",
    "EmptyDocumentError",
    "ExtractedDocument",
    "ExtractedPage",
    "ExtractionError",
    "ExtractionService",
    "GeminiOCRDisabledError",
    "ImageExtractor",
    "OCRHandler",
    "PDFExtractor",
    "PageLimitExceededError",
    "PptxExtractor",
    "UnsupportedFileTypeError",
    "gemini_ocr_engine",
    "get_extraction_service",
]
