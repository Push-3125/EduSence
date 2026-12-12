"""Document service handling file validation, storage uploads, and lifecycle (US 2.10)."""

import asyncio
import inspect
import logging
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, UploadFile

from app.clients.ai_client import (
    RemoteEmbeddingAdapter,
    get_ai_client,
    get_embedding_client,
)
from app.clients.storage_client import (
    FileNotFoundStorageError,
    MinIOStorageClient,
    StorageError,
    get_storage_client,
)
from app.core.config import settings
from app.core.errors import ChapterLockTimeoutError
from app.core.interfaces import EmbeddingAdapterProtocol
from app.repositories.chapter_repo import ChapterRepository, get_chapter_repo
from app.repositories.chunk_repo import (
    DocumentChunkRepository,
    get_chunk_repo,
)
from app.repositories.course_repo import CourseRepository, get_course_repo
from app.repositories.document_repo import (
    Document,
    DocumentRepository,
    get_document_repo,
)
from app.repositories.tag_repo import (
    TagRepository,
    get_tag_repo,
)
from app.services.chunking_service import (
    ChunkingService,
    get_chunking_service,
)
from app.services.course_service import CourseNotFoundError
from app.services.extraction_service import (
    CorruptFileError,
    EmptyDocumentError,
    ExtractionService,
    PageLimitExceededError,
    ScannedPDFNotSupportedError,
    get_extraction_service,
)
from app.services.extraction_service import (
    UnsupportedFileTypeError as ExtractorUnsupportedTypeError,
)

logger = logging.getLogger("edusense.documents")

# Maximum upload file size: configurable via settings.max_document_size_mb (default 50 MB, YC 2)
MAX_FILE_SIZE_BYTES: int = settings.max_document_size_mb * 1024 * 1024

# Permitted MIME types and file extensions
ALLOWED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

ALLOWED_MIME_TYPES: set[str] = {
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "image/png",
    "image/jpeg",
    "image/webp",
}

VALID_DOCUMENT_ROLES: tuple[str, ...] = ("lecture", "textbook", "syllabus", "other")

_SYLLABUS_KEYWORDS: tuple[str, ...] = (
    "syllabus",
    "đề cương",
    "de cuong",
    "de-cuong",
    "de_cuong",
)
_TEXTBOOK_KEYWORDS: tuple[str, ...] = (
    "textbook",
    "giáo trình",
    "giao trinh",
    "giao-trinh",
    "giao_trinh",
)


# ---------------------------------------------------------------------------
# Domain Exceptions
# ---------------------------------------------------------------------------


class DocumentServiceError(Exception):
    """Base exception for document service domain errors."""


class DocumentNotFoundError(DocumentServiceError):
    """Raised when a document is not found or does not belong to the user."""


class TargetChapterNotFoundError(DocumentServiceError):
    """Raised when target_chapter_id does not exist in the specified course for this user."""


class DocumentValidationError(DocumentServiceError):
    """Raised when document input fails domain validation rules."""


class FileTooLargeError(DocumentValidationError):
    """Raised when the uploaded file exceeds the 20 MB size limit."""


class UnsupportedFileTypeError(DocumentValidationError):
    """Raised when the uploaded file extension or MIME type is not allowed."""


class TagNotFoundError(DocumentServiceError):
    """Raised when a tag is not found or does not belong to the user."""


class TagAlreadyExistsError(DocumentServiceError):
    """Raised when attempting to create a tag that already exists for the user."""


class DocumentIngestionError(DocumentServiceError):
    """Raised when document ingestion processing fails."""

    def __init__(
        self,
        message: str,
        error_code: str = "INGESTION_ERROR",
        document: Document | None = None,
        original_error: Exception | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.error_code = error_code
        self.document = document
        self.original_error = original_error


# ---------------------------------------------------------------------------
# Domain DTO
# ---------------------------------------------------------------------------


@dataclass
class TagDTO:
    """Decoupled Data Transfer Object representing a document tag."""

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    document_count: int = 0
    created_at: datetime | None = None


@dataclass
class DocumentDTO:
    """Decoupled Data Transfer Object representing a study document."""

    id: uuid.UUID
    user_id: uuid.UUID
    course_id: uuid.UUID | None
    title: str
    original_file_name: str
    storage_object_key: str
    file_type: str
    file_size_bytes: int
    page_count: int | None
    status: str
    total_chunks: int
    chunks_processed: int
    processing_error_code: str | None
    created_at: datetime
    updated_at: datetime
    download_url: str | None = None
    tags: list[str] = field(default_factory=list)
    document_role: str = "lecture"
    target_chapter_id: uuid.UUID | None = None
    notebook_source_id: str | None = None
    notebook_sync_status: str = "PENDING"
    is_scanned_pdf: bool = False
    scan_warning: str | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def validate_file_type(filename: str, raw_content_type: str | None) -> str:
    """Validate file extension and MIME type against permitted study document formats.

    Args:
        filename: Original file name.
        raw_content_type: Content-Type string provided in upload headers.

    Returns:
        Verified canonical MIME type string.

    Raises:
        UnsupportedFileTypeError: If file extension or MIME type is not permitted.
    """
    path = Path(filename)
    ext = path.suffix.lower()

    if ext not in ALLOWED_EXTENSIONS:
        raise UnsupportedFileTypeError(
            f"Unsupported file extension '{ext}'. Allowed formats: PDF (.pdf), Word (.docx), PowerPoint (.pptx), Images (.png, .jpg, .jpeg, .webp)."  # noqa: E501
        )

    expected_mime = ALLOWED_EXTENSIONS[ext]
    cleaned_mime = raw_content_type.strip().lower() if raw_content_type else ""

    if cleaned_mime and cleaned_mime != "application/octet-stream":
        # Normalize openxml zip fallbacks sent by some browsers
        if ext in (".docx", ".pptx") and cleaned_mime in (
            "application/zip",
            "application/x-zip-compressed",
        ):
            return expected_mime

        if cleaned_mime not in ALLOWED_MIME_TYPES:
            raise UnsupportedFileTypeError(
                f"Unsupported MIME type '{raw_content_type}'. Allowed types: PDF, DOCX, PPTX, PNG, JPEG, WEBP."
            )
        # Verify extension family compatibility
        if ext == ".pdf" and cleaned_mime != "application/pdf":
            raise UnsupportedFileTypeError(f"MIME type '{cleaned_mime}' does not match .pdf file extension.")
        if ext == ".docx" and cleaned_mime != "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
            raise UnsupportedFileTypeError(f"MIME type '{cleaned_mime}' does not match .docx file extension.")
        if ext == ".pptx" and cleaned_mime != "application/vnd.openxmlformats-officedocument.presentationml.presentation":  # noqa: E501
            raise UnsupportedFileTypeError(f"MIME type '{cleaned_mime}' does not match .pptx file extension.")
        if ext in (".png", ".jpg", ".jpeg", ".webp") and not cleaned_mime.startswith("image/"):
            raise UnsupportedFileTypeError(f"MIME type '{cleaned_mime}' does not match image file extension.")
        return cleaned_mime

    return expected_mime


def detect_document_role(filename: str, title: str | None = None) -> str:
    """Heuristically suggest a document role from filename and optional title."""
    combined = f"{filename or ''} {title or ''}".lower()
    if any(kw in combined for kw in _SYLLABUS_KEYWORDS):
        return "syllabus"
    if any(kw in combined for kw in _TEXTBOOK_KEYWORDS):
        return "textbook"
    return "lecture"


def _inspect_page_count_before_upload(file_bytes: bytes, canonical_mime: str) -> int | None:
    """Count pages/slides before uploading to MinIO so >max_document_pages is rejected early (Audit #26)."""
    import io

    if canonical_mime == "application/pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(file_bytes))
            if reader.is_encrypted:
                try:
                    if reader.decrypt("") == 0:
                        return None
                except Exception:
                    return None
            return len(reader.pages)
        except Exception:
            return None
    if (
        canonical_mime
        == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    ):
        try:
            from pptx import Presentation

            prs = Presentation(io.BytesIO(file_bytes))
            return len(prs.slides)
        except Exception:
            return None
    return None


def _to_dto(
    document: Document,
    download_url: str | None = None,
    tags: list[str] | None = None,
) -> DocumentDTO:
    """Map SQLAlchemy Document model to decoupled DocumentDTO."""
    err_code = document.processing_error_code
    is_scanned = err_code in ("SCAN_PDF_WARNING", "SCANNED_PDF_NOT_SUPPORTED")
    scan_warning: str | None = None
    if err_code == "SCANNED_PDF_NOT_SUPPORTED":
        scan_warning = (
            "Tài liệu dạng ảnh scan chưa được hỗ trợ. Vui lòng dùng PDF có thể chọn/copy được chữ."
        )
    elif err_code == "SCAN_PDF_WARNING":
        scan_warning = (
            f"Tài liệu PDF có nhiều trang dạng ảnh scan (giới hạn OCR {settings.max_scan_ocr_pages} trang); "
            "hệ thống đã trích xuất phần văn bản khả dụng."
        )
    return DocumentDTO(
        id=document.id,
        user_id=document.user_id,
        course_id=document.course_id,
        title=document.title,
        original_file_name=document.original_file_name,
        storage_object_key=document.storage_object_key,
        file_type=document.file_type,
        file_size_bytes=document.file_size_bytes,
        page_count=document.page_count,
        status=document.status,
        total_chunks=document.total_chunks,
        chunks_processed=document.chunks_processed,
        processing_error_code=err_code,
        created_at=document.created_at,
        updated_at=document.updated_at,
        download_url=download_url,
        tags=tags or [],
        document_role=getattr(document, "document_role", None) or "lecture",
        target_chapter_id=getattr(document, "target_chapter_id", None),
        notebook_source_id=getattr(document, "notebook_source_id", None),
        notebook_sync_status=getattr(document, "notebook_sync_status", None) or "PENDING",
        is_scanned_pdf=is_scanned,
        scan_warning=scan_warning,
    )


# ---------------------------------------------------------------------------
# Document Service Implementation
# ---------------------------------------------------------------------------


class DocumentService:
    """Service encapsulating study document lifecycle, validation, and storage operations."""

    def __init__(
        self,
        document_repo: DocumentRepository,
        course_repo: CourseRepository,
        storage_client: MinIOStorageClient,
        chunk_repo: DocumentChunkRepository | None = None,
        embedding_adapter: EmbeddingAdapterProtocol | None = None,
        extraction_service: ExtractionService | None = None,
        chunking_service: ChunkingService | None = None,
        tag_repo: TagRepository | None = None,
        chapter_repo: ChapterRepository | None = None,
    ) -> None:
        self.document_repo = document_repo
        self.course_repo = course_repo
        self.storage_client = storage_client
        self.chunk_repo = chunk_repo
        self.embedding_adapter = embedding_adapter
        self.extraction_service = extraction_service
        self.chunking_service = chunking_service
        self.tag_repo = tag_repo
        self.chapter_repo = chapter_repo

    def _get_extraction_service(self) -> ExtractionService:
        if self.extraction_service is None:
            self.extraction_service = get_extraction_service()
        return self.extraction_service

    def _get_chunking_service(self) -> ChunkingService:
        if self.chunking_service is None:
            self.chunking_service = get_chunking_service()
        return self.chunking_service

    def _get_embedding_adapter(self) -> EmbeddingAdapterProtocol:
        if self.embedding_adapter is None:
            self.embedding_adapter = RemoteEmbeddingAdapter(ai_client=get_ai_client())
        return self.embedding_adapter

    @staticmethod
    def _enqueue_notebooklm_sync_safe(
        course_id: uuid.UUID | None,
        document_id: uuid.UUID,
        action: Literal["upsert", "delete"],
        user_id: uuid.UUID,
        notebook_source_id: str | None = None,
    ) -> None:
        """No-op: background NotebookLM sync Celery task was removed in P3.1 [R2.1]."""
        del course_id, document_id, action, user_id, notebook_source_id
        return None

    async def upload_document(
        self,
        user_id: uuid.UUID,
        file: UploadFile | tuple[str, bytes, str],
        title: str | None = None,
        course_id: uuid.UUID | None = None,
        document_role: str | None = None,
        plan_code: str = "free",
        target_chapter_id: uuid.UUID | None = None,
    ) -> DocumentDTO:
        """Validate, store, and persist a new study document upload.

        Args:
            user_id: Authenticated student user UUID.
            file: UploadFile from multipart request or tuple of (filename, bytes, content_type).
            title: Optional custom document title.
            course_id: Optional UUID of the associated course.

        Returns:
            DocumentDTO with metadata and initial status 'pending'.

        Raises:
            UnsupportedFileTypeError: If file extension or MIME type is not allowed.
            FileTooLargeError: If file exceeds 20 MB size limit.
            DocumentValidationError: If file is empty or parameters are invalid.
            CourseNotFoundError: If course_id does not exist or belong to user_id.
            DocumentServiceError: If storage upload fails.
        """
        # 1. Resolve file size cap and read payload in bounded 1 MiB chunks (P4.2 [H5])
        from app.core.upload_utils import (
            UploadFileTooLargeError,
            read_upload_file_limited,
            verify_file_magic_bytes,
        )
        from app.services.plan_entitlements import (
            PlanLimitExceededError,
            get_plan_entitlements,
        )

        entitlements = await get_plan_entitlements(
            plan_code, session=getattr(self.document_repo, "session", None)
        )
        abs_max_size_mb = int(settings.max_document_size_mb)
        abs_max_bytes = abs_max_size_mb * 1024 * 1024
        plan_max_size_mb = min(entitlements.max_file_mb, abs_max_size_mb)

        orig_filename: str
        file_bytes: bytes
        raw_content_type: str | None = None

        if isinstance(file, UploadFile):
            orig_filename = file.filename or "document"
            raw_content_type = file.content_type
            try:
                file_bytes = await read_upload_file_limited(file, max_bytes=abs_max_bytes)
            except UploadFileTooLargeError as exc:
                raise FileTooLargeError(
                    f"File size exceeds maximum allowed limit of {abs_max_size_mb} MB."
                ) from exc
        elif isinstance(file, tuple):
            orig_filename, file_bytes, raw_content_type = file
        elif hasattr(file, "read"):
            orig_filename = getattr(file, "filename", None) or "document"
            raw_content_type = getattr(file, "content_type", None)
            try:
                file_bytes = await read_upload_file_limited(file, max_bytes=abs_max_bytes)
            except UploadFileTooLargeError as exc:
                raise FileTooLargeError(
                    f"File size exceeds maximum allowed limit of {abs_max_size_mb} MB."
                ) from exc
        else:
            raise DocumentValidationError("Invalid file upload payload format.")

        # 2. Validate file size (plan entitlement cap vs absolute system cap)
        file_size = len(file_bytes)
        if file_size > abs_max_bytes:
            raise FileTooLargeError(
                f"File size ({file_size / (1024 * 1024):.2f} MB) exceeds maximum allowed limit of {abs_max_size_mb} MB."
            )
        if file_size > plan_max_size_mb * 1024 * 1024:
            raise PlanLimitExceededError(
                f"Gói {entitlements.plan_code.upper()} chỉ hỗ trợ tệp tối đa {plan_max_size_mb} MB "
                f"(tệp hiện tại {file_size / (1024 * 1024):.1f} MB). Nâng cấp gói Pro để tải tệp tối đa {abs_max_size_mb} MB.",  # noqa: E501
                limit_type="file_size_mb",
                current_value=round(file_size / (1024 * 1024), 2),
                max_value=plan_max_size_mb,
                plan_code=entitlements.plan_code,
            )
        if file_size == 0:
            raise DocumentValidationError("Uploaded file cannot be empty (0 bytes).")

        # 3. Validate file type (extension/MIME + authentic binary magic bytes)
        canonical_mime = validate_file_type(orig_filename, raw_content_type)
        try:
            verify_file_magic_bytes(orig_filename, file_bytes)
        except ValueError as exc:
            raise UnsupportedFileTypeError(str(exc)) from exc

        # 3b. Validate page/slide count BEFORE uploading to MinIO (Audit #26 + P99-04)
        detected_pages = await asyncio.to_thread(
            _inspect_page_count_before_upload, file_bytes, canonical_mime
        )
        abs_max_pages = int(settings.max_document_pages)
        plan_max_pages = min(entitlements.max_pages, abs_max_pages)
        if detected_pages is not None and detected_pages > abs_max_pages:
            raise DocumentValidationError(
                f"Tài liệu vượt quá giới hạn tối đa {abs_max_pages} trang (phát hiện {detected_pages} trang)."
            )
        if detected_pages is not None and detected_pages > plan_max_pages:
            raise PlanLimitExceededError(
                f"Gói {entitlements.plan_code.upper()} chỉ hỗ trợ tài liệu tối đa {plan_max_pages} trang "
                f"(phát hiện {detected_pages} trang). Nâng cấp gói Pro để tải tài liệu lên tới {abs_max_pages} trang.",
                limit_type="page_count",
                current_value=detected_pages,
                max_value=plan_max_pages,
                plan_code=entitlements.plan_code,
            )

        # 4. Verify course ownership (and optional target chapter IDOR check — NO DB lock held during MinIO I/O)
        if target_chapter_id is not None and course_id is None:
            raise DocumentValidationError("course_id is required when target_chapter_id is provided.")

        if course_id is not None:
            course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
            if not course:
                raise CourseNotFoundError(f"Course '{course_id}' was not found.")
            if target_chapter_id is not None:
                if self.chapter_repo is None:
                    raise DocumentServiceError(
                        "ChapterRepository is required when target_chapter_id is specified."
                    )
                target_chapter = await self.chapter_repo.get_by_course_and_id(
                    course_id=course_id,
                    chapter_id=target_chapter_id,
                    user_id=user_id,
                )
                if target_chapter is None:
                    raise TargetChapterNotFoundError(
                        f"Target chapter '{target_chapter_id}' was not found in course '{course_id}'."
                    )

        # 5. Determine title
        clean_title: str
        if title and title.strip():
            clean_title = title.strip()
            if len(clean_title) > 255:
                raise DocumentValidationError("Document title cannot exceed 255 characters.")
        else:
            stem = Path(orig_filename).stem.strip()
            clean_title = stem if stem else orig_filename
            if len(clean_title) > 255:
                clean_title = clean_title[:255]

        # 5b. Resolve and validate document_role (explicit value takes precedence over auto-detect)
        if document_role is not None and document_role.strip():
            resolved_role = document_role.strip().lower()
            if resolved_role not in VALID_DOCUMENT_ROLES:
                raise DocumentValidationError(
                    f"Invalid document_role '{document_role}'. Must be one of: {', '.join(VALID_DOCUMENT_ROLES)}."
                )
        else:
            resolved_role = detect_document_role(orig_filename, clean_title)

        # 6. Generate storage key
        doc_id = uuid.uuid4()
        clean_orig_name = Path(orig_filename).name.strip()
        sanitized_filename = re.sub(r"[^a-zA-Z0-9._-]", "_", clean_orig_name)
        if not sanitized_filename:
            sanitized_filename = "document"

        storage_key = f"documents/{user_id}/{doc_id}/{sanitized_filename}"

        # 7. Upload binary to MinIO off the asyncio event loop
        try:
            await asyncio.to_thread(
                self.storage_client.upload_file,
                object_name=storage_key,
                file_data=file_bytes,
                length=file_size,
                content_type=canonical_mime,
            )
        except Exception as exc:
            logger.error("Failed to upload object '%s' to storage: %s", storage_key, exc)
            raise DocumentServiceError(f"Storage upload failed: {exc}") from exc

        # 8. Persist metadata in PostgreSQL
        try:
            create_params = inspect.signature(self.document_repo.create).parameters
            has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in create_params.values())
            create_kwargs: dict[str, object] = {
                "id": doc_id,
                "user_id": user_id,
                "course_id": course_id,
                "title": clean_title,
                "original_file_name": clean_orig_name,
                "storage_object_key": storage_key,
                "file_type": canonical_mime,
                "file_size_bytes": file_size,
                "page_count": detected_pages,
                "status": "pending",
            }
            if has_var_kw or "document_role" in create_params:
                create_kwargs["document_role"] = resolved_role
            if (has_var_kw or "target_chapter_id" in create_params) and target_chapter_id is not None:
                create_kwargs["target_chapter_id"] = target_chapter_id
            document = await self.document_repo.create(**create_kwargs)  # type: ignore[arg-type]
            if "document_role" not in create_params and not has_var_kw:
                document.document_role = resolved_role
            if target_chapter_id is not None and "target_chapter_id" not in create_params and not has_var_kw:
                document.target_chapter_id = target_chapter_id
        except Exception:
            # Avoid orphaned objects in MinIO on DB error
            logger.error("Database persistence failed for document '%s'; rolling back storage upload", doc_id)
            try:
                await asyncio.to_thread(self.storage_client.delete_file, storage_key)
            except (StorageError, OSError) as cleanup_err:
                logger.warning("Failed to clean up storage object '%s': %s", storage_key, cleanup_err)
            raise

        # 9. Commit transaction (if backed by SQL session) before dispatching async worker
        db_session = getattr(self.document_repo, "session", None)
        if db_session is not None and hasattr(db_session, "commit"):
            commit_res = db_session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

        # 10. Dispatch Celery worker task via TaskQueueClient (P6.1 [H18])
        try:
            from app.clients.queue_client import get_queue_client

            await asyncio.to_thread(
                get_queue_client().enqueue_document_ingestion,
                str(document.id),
                str(user_id),
            )
        except Exception as exc:
            logger.warning("Celery dispatch exception (e.g. running in eager/test mode): %s", exc)

        return _to_dto(document)

    async def get_document(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        generate_download_url: bool = True,
    ) -> DocumentDTO:
        """Fetch a document by ID with tenant isolation and optional presigned download URL.

        Args:
            document_id: Document UUID.
            user_id: Authenticated student user UUID.
            generate_download_url: Whether to compute a presigned download URL.

        Returns:
            DocumentDTO with optional download_url.

        Raises:
            DocumentNotFoundError: If document does not exist or is not owned by user_id.
        """
        document = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not document:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        download_url: str | None = None
        if generate_download_url:
            try:
                from app.services.export_service import build_content_disposition

                download_url = await asyncio.to_thread(
                    self.storage_client.generate_presigned_download_url,
                    object_name=document.storage_object_key,
                    expires_delta=timedelta(minutes=15),
                    response_headers={
                        "content-disposition": build_content_disposition(
                            document.original_file_name, fallback_stem="document"
                        ),
                        "content-type": document.file_type,
                    },
                )
            except (StorageError, OSError) as exc:
                logger.warning(
                    "Could not generate presigned download URL for '%s': %s",
                    document.storage_object_key,
                    exc,
                )
                download_url = None

        tags: list[str] = []
        if self.tag_repo:
            tag_objs = await self.tag_repo.get_tags_for_document(
                user_id=user_id, document_id=document_id
            )
            tags = [t.name for t in tag_objs]

        return _to_dto(document, download_url=download_url, tags=tags)

    async def list_documents(
        self,
        user_id: uuid.UUID,
        course_id: uuid.UUID | None = None,
        status: str | None = None,
        search_query: str | None = None,
        file_type: str | None = None,
        tag: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        skip: int = 0,
        limit: int = 50,
        document_role: str | None = None,
    ) -> tuple[list[DocumentDTO], int]:
        """List documents owned by the student with search, filtering, and sorting.

        Args:
            user_id: Authenticated student user UUID.
            course_id: Optional course filter UUID.
            status: Optional processing status filter.
            search_query: Optional search keyword matching title or filename.
            file_type: Optional file type or MIME substring filter.
            tag: Optional tag name filter.
            sort_by: Field to sort by ('title', 'created_at', 'updated_at', 'file_size_bytes').
            sort_order: Sort direction ('asc', 'desc').
            skip: Pagination offset.
            limit: Pagination limit.

        Returns:
            Tuple of (list of DocumentDTO, total count).
        """
        list_params = inspect.signature(self.document_repo.list_by_user).parameters
        supports_role_filter = "document_role" in list_params or any(
            p.kind == inspect.Parameter.VAR_KEYWORD for p in list_params.values()
        )
        if supports_role_filter and document_role is not None:
            documents, total = await self.document_repo.list_by_user(
                user_id=user_id,
                course_id=course_id,
                status=status,
                search_query=search_query,
                file_type=file_type,
                tag=tag,
                sort_by=sort_by,
                sort_order=sort_order,
                skip=skip,
                limit=limit,
                document_role=document_role,
            )
        else:
            documents, total = await self.document_repo.list_by_user(
                user_id=user_id,
                course_id=course_id,
                status=status,
                search_query=search_query,
                file_type=file_type,
                tag=tag,
                sort_by=sort_by,
                sort_order=sort_order,
                skip=skip,
                limit=limit,
            )

        tags_by_doc: dict[uuid.UUID, list[str]] = {}
        if self.tag_repo and documents:
            doc_tags_map = await self.tag_repo.get_tags_for_documents(
                user_id=user_id,
                document_ids=[d.id for d in documents],
            )
            tags_by_doc = {
                doc_id: [t.name for t in t_list]
                for doc_id, t_list in doc_tags_map.items()
            }

        return [
            _to_dto(d, tags=tags_by_doc.get(d.id, []))
            for d in documents
        ], total

    async def update_document(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        title: str | None = None,
        course_id: uuid.UUID | None = None,
        document_role: str | None = None,
    ) -> DocumentDTO:
        """Update document metadata and enqueue NotebookLM sync if embedded in a course."""
        document = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not document:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        old_course_id = document.course_id
        old_source_id = getattr(document, "notebook_source_id", None)
        update_fields: dict[str, object] = {}

        if title is not None:
            clean_title = title.strip()
            if not clean_title:
                raise DocumentValidationError("Document title cannot be empty or whitespace.")
            if len(clean_title) > 255:
                raise DocumentValidationError("Document title cannot exceed 255 characters.")
            update_fields["title"] = clean_title

        if course_id is not None:
            course = await self.course_repo.get_by_id_and_user(course_id=course_id, user_id=user_id)
            if not course:
                raise CourseNotFoundError(f"Course '{course_id}' was not found.")
            update_fields["course_id"] = course_id

        if document_role is not None:
            clean_role = document_role.strip().lower()
            if clean_role not in VALID_DOCUMENT_ROLES:
                raise DocumentValidationError(
                    f"Invalid document_role '{document_role}'. Must be one of: {', '.join(VALID_DOCUMENT_ROLES)}."
                )
            update_fields["document_role"] = clean_role

        if update_fields:
            document = await self.document_repo.update(document, **update_fields)
            db_session = getattr(self.document_repo, "session", None)
            if db_session is not None and hasattr(db_session, "commit"):
                commit_res = db_session.commit()
                if inspect.isawaitable(commit_res):
                    await commit_res

            if document.status == "embedded":
                if old_course_id is not None and course_id is not None and old_course_id != course_id:
                    self._enqueue_notebooklm_sync_safe(
                        course_id=old_course_id,
                        document_id=document.id,
                        action="delete",
                        user_id=user_id,
                        notebook_source_id=old_source_id,
                    )
                if document.course_id is not None:
                    self._enqueue_notebooklm_sync_safe(
                        course_id=document.course_id,
                        document_id=document.id,
                        action="upsert",
                        user_id=user_id,
                    )

        return _to_dto(document)

    async def delete_document(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:
        """Delete a study document from both MinIO storage and PostgreSQL.

        Args:
            document_id: Target document UUID.
            user_id: Authenticated student user UUID.

        Raises:
            DocumentNotFoundError: If document does not exist or is not owned by user_id.
        """
        document = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not document:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        doc_course_id = document.course_id
        # Lock course structure and re-fetch fresh row BEFORE mutating/deleting DB metadata.
        # Commit (releasing lock) BEFORE calling MinIO so MinIO I/O never holds DB locks
        # and a DB failure never leaves a dangling row pointing at a deleted storage object.
        if doc_course_id is not None and self.chapter_repo is not None:
            lock_fn = getattr(self.chapter_repo, "acquire_course_lock", None)
            if callable(lock_fn):
                await lock_fn(doc_course_id, lock_timeout_ms=3000)
                document = await self.document_repo.get_by_id_and_user(
                    document_id=document_id,
                    user_id=user_id,
                )
                if not document:
                    raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        doc_id = document.id
        doc_course_id = document.course_id
        storage_key = document.storage_object_key
        doc_source_id = getattr(document, "notebook_source_id", None)
        should_sync_delete = doc_course_id is not None and (
            document.status == "embedded" or bool(doc_source_id)
        )

        # Delete metadata row from PostgreSQL first and commit (releasing advisory lock)
        await self.document_repo.delete(document)
        db_session = getattr(self.document_repo, "session", None)
        if db_session is not None and hasattr(db_session, "commit"):
            commit_res = db_session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

        # Delete object from MinIO AFTER DB commit off the asyncio event loop
        try:
            await asyncio.to_thread(self.storage_client.delete_file, storage_key)
        except (StorageError, OSError) as exc:
            logger.warning(
                "Failed to delete storage object '%s' during document deletion: %s",
                storage_key,
                exc,
            )

        if should_sync_delete:
            self._enqueue_notebooklm_sync_safe(
                course_id=doc_course_id,
                document_id=doc_id,
                action="delete",
                user_id=user_id,
                notebook_source_id=doc_source_id,
            )

    async def retry_document_ingestion(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> DocumentDTO:
        """Retry text extraction, chunking, and embedding for a failed or pending document.

        Args:
            document_id: Target document UUID.
            user_id: Authenticated student user UUID.

        Returns:
            DocumentDTO updated to 'pending' state.

        Raises:
            DocumentNotFoundError: If document does not exist or is not owned by user_id.
        """
        document = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not document:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        # Delete any existing chunks and reset document status
        if self.chunk_repo:
            try:
                await self.chunk_repo.delete_chunks_by_document(document.id)
            except Exception as exc:
                logger.warning("Could not delete existing chunks on retry: %s", exc)

        document = await self.document_repo.update(
            document,
            status="pending",
            processing_error_code=None,
            total_chunks=0,
            chunks_processed=0,
        )

        db_session = getattr(self.document_repo, "session", None)
        if db_session is not None and hasattr(db_session, "commit"):
            commit_res = db_session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

        # Release idempotency lock so worker executes the task instead of skipping
        try:
            from app.worker.idempotency import IdempotencyGuard
            IdempotencyGuard().release(str(document.id), task_name="document_ingestion")
        except Exception as exc:
            logger.warning("Failed to reset idempotency lock on retry: %s", exc)

        try:
            from app.clients.queue_client import get_queue_client

            await asyncio.to_thread(
                get_queue_client().enqueue_document_ingestion,
                str(document.id),
                str(user_id),
            )
        except Exception as exc:
            logger.warning("Celery dispatch exception on retry: %s", exc)

        return _to_dto(document)

    async def create_tag(self, user_id: uuid.UUID, name: str) -> TagDTO:
        """Create a new tag for the authenticated user.

        Args:
            user_id: Authenticated student user UUID.
            name: Human-readable tag name.

        Returns:
            Created TagDTO.

        Raises:
            DocumentValidationError: If name is empty or exceeds 100 chars.
            TagAlreadyExistsError: If tag with same normalized name exists.
        """
        if not self.tag_repo:
            raise DocumentServiceError("Tag repository not configured.")
        clean_name = name.strip()
        if not clean_name:
            raise DocumentValidationError("Tag name cannot be empty or whitespace.")
        if len(clean_name) > 100:
            raise DocumentValidationError("Tag name cannot exceed 100 characters.")

        existing = await self.tag_repo.get_tag_by_normalized_name(
            user_id=user_id, normalized_name=clean_name.lower()
        )
        if existing:
            raise TagAlreadyExistsError(f"A tag with name '{clean_name}' already exists.")

        tag = await self.tag_repo.create_tag(user_id=user_id, name=clean_name)
        return TagDTO(
            id=tag.id,
            user_id=tag.user_id,
            name=tag.name,
            document_count=0,
            created_at=tag.created_at,
        )

    async def list_tags(self, user_id: uuid.UUID) -> list[TagDTO]:
        """List all tags for the user with document counts.

        Args:
            user_id: Authenticated student user UUID.

        Returns:
            List of TagDTO with document_count.
        """
        if not self.tag_repo:
            return []
        tag_rows = await self.tag_repo.list_tags_by_user(user_id=user_id)
        return [
            TagDTO(
                id=tag.id,
                user_id=tag.user_id,
                name=tag.name,
                document_count=count,
                created_at=tag.created_at,
            )
            for tag, count in tag_rows
        ]

    async def delete_tag(self, user_id: uuid.UUID, tag_id: uuid.UUID) -> None:
        """Delete a tag owned by the user.

        Args:
            user_id: Authenticated student user UUID.
            tag_id: Tag UUID to delete.

        Raises:
            TagNotFoundError: If tag does not exist or is not owned by user_id.
        """
        if not self.tag_repo:
            raise DocumentServiceError("Tag repository not configured.")
        deleted = await self.tag_repo.delete_tag(user_id=user_id, tag_id=tag_id)
        if not deleted:
            raise TagNotFoundError(f"Tag '{tag_id}' was not found.")

    async def add_tag_to_document(
        self, user_id: uuid.UUID, document_id: uuid.UUID, tag_name: str
    ) -> TagDTO:
        """Attach a tag (created if not exists) to a study document.

        Args:
            user_id: Authenticated student user UUID.
            document_id: Target study document UUID.
            tag_name: Tag name to associate.

        Returns:
            TagDTO of the associated tag.

        Raises:
            DocumentNotFoundError: If document does not exist or is not owned by user_id.
            DocumentValidationError: If tag_name is invalid.
        """
        if not self.tag_repo:
            raise DocumentServiceError("Tag repository not configured.")
        clean_name = tag_name.strip()
        if not clean_name:
            raise DocumentValidationError("Tag name cannot be empty or whitespace.")
        if len(clean_name) > 100:
            raise DocumentValidationError("Tag name cannot exceed 100 characters.")

        doc = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not doc:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        tag = await self.tag_repo.get_or_create_tag(user_id=user_id, name=clean_name)
        await self.tag_repo.tag_document(user_id=user_id, document_id=document_id, tag_id=tag.id)

        # Retrieve current document count for this tag
        if isinstance(self.tag_repo, TagRepository):
            doc_count = await self.tag_repo.get_tag_document_count(
                user_id=user_id, tag_id=tag.id
            )
            doc_count = doc_count or 1
        else:
            tag_rows = await self.tag_repo.list_tags_by_user(user_id=user_id)
            doc_count = next((c for t, c in tag_rows if t.id == tag.id), 1)

        return TagDTO(
            id=tag.id,
            user_id=tag.user_id,
            name=tag.name,
            document_count=doc_count,
            created_at=tag.created_at,
        )

    async def remove_tag_from_document(
        self, user_id: uuid.UUID, document_id: uuid.UUID, tag_id: uuid.UUID
    ) -> None:
        """Remove a tag association from a study document.

        Args:
            user_id: Authenticated student user UUID.
            document_id: Target study document UUID.
            tag_id: Tag UUID to detach.

        Raises:
            DocumentNotFoundError: If document does not exist or is not owned by user_id.
            TagNotFoundError: If tag was not attached to the document.
        """
        if not self.tag_repo:
            raise DocumentServiceError("Tag repository not configured.")
        doc = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not doc:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        removed = await self.tag_repo.untag_document(
            user_id=user_id, document_id=document_id, tag_id=tag_id
        )
        if not removed:
            raise TagNotFoundError(f"Tag '{tag_id}' was not attached to document '{document_id}'.")

    async def get_document_tags(
        self, user_id: uuid.UUID, document_id: uuid.UUID
    ) -> list[TagDTO]:
        """List all tags attached to a specific document.

        Args:
            user_id: Authenticated student user UUID.
            document_id: Target study document UUID.

        Returns:
            List of TagDTO for tags attached to the document.

        Raises:
            DocumentNotFoundError: If document does not exist or is not owned by user_id.
        """
        if not self.tag_repo:
            return []
        doc = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not doc:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")

        tags = await self.tag_repo.get_tags_for_document(user_id=user_id, document_id=document_id)
        return [
            TagDTO(
                id=t.id,
                user_id=t.user_id,
                name=t.name,
                document_count=0,
                created_at=t.created_at,
            )
            for t in tags
        ]

    async def process_document_ingestion(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
        raise_on_error: bool = False,
        skip_if_embedded: bool = False,
    ) -> Document:
        """Execute full document processing pipeline: download -> extract -> chunk -> embed -> store.

        Adheres to EduSense Invariants:
        - Invariant 4: Embeddings called through shared EmbeddingAdapter provider.
        - Invariant 6: Strict tenant isolation (document_id must belong to user_id).
        - Invariant 8: Chunks stored with UNIQUE(document_id, chunk_index) UPSERT.
        - Database constraint ck_documents_embedded_complete:
          status <> 'embedded' OR (total_chunks > 0 AND chunks_processed = total_chunks).

        Steps:
        1. Retrieve document metadata; ensure document belongs to user_id.
        2. Update status = 'processing'.
        3. Download file content from MinIO via storage_client.download_file(storage_object_key).
        4. Extract text using ExtractionService.
        5. Chunk extracted text using ChunkingService.
        6. If extracted text is empty or chunks is empty: mark status='failed', processing_error_code='EMPTY_DOCUMENT'.
        7. Generate embeddings for all chunks via EmbeddingAdapter.embed_batch(...) / aembed_batch(...).
        8. Save chunks in DB via DocumentChunkRepository.create_chunks(...).
        9. Update document: status='embedded', total_chunks=len(chunks), chunks_processed=len(chunks),
        page_count=extracted.total_pages.
        10. If any unhandled exception occurs: mark status='failed', processing_error_code=...

        Args:
            document_id: Target document UUID.
            user_id: Authenticated user UUID (strict tenant isolation).
            raise_on_error: Whether to re-raise exception after marking document failed in DB.

        Returns:
            Updated Document instance with final status ('embedded' or 'failed').

        Raises:
            DocumentNotFoundError: If document does not exist or does not belong to user_id.
            DocumentIngestionError: If processing fails and raise_on_error is True.
        """
        document = await self.document_repo.get_by_id_and_user(document_id=document_id, user_id=user_id)
        if not document:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found for user '{user_id}'.")

        if skip_if_embedded and document.status == "embedded" and (document.total_chunks or 0) > 0:
            logger.info(
                "Document %s already embedded (%s chunks); skipping duplicate re-embedding on retry.",
                document_id,
                document.total_chunks,
            )
            return document

        # C4 Level 4 / R-01: Atomic claim when pending to prevent duplicate worker processing
        session = getattr(self.document_repo, "session", None)
        has_real_session = session is not None

        async def _commit_progress() -> None:
            if session is not None and hasattr(session, "commit"):
                import inspect

                res = session.commit()
                if inspect.isawaitable(res):
                    await res

        if document.status == "pending" and has_real_session and hasattr(self.document_repo, "claim_for_processing"):
            claimed = await self.document_repo.claim_for_processing(
                document_id=document_id,
                user_id=user_id,
            )
            if claimed is None:
                logger.info(
                    "Document %s already claimed by another worker; skipping duplicate processing.",
                    document_id,
                )
                return document
            document = claimed
        else:
            document = await self.document_repo.update(
                document,
                status="processing",
                processing_error_code=None,
            )
        # Release row lock before MinIO download / OCR / chunking (P3.5 [H11])
        await _commit_progress()

        try:
            file_bytes = await asyncio.to_thread(
                self.storage_client.download_file, document.storage_object_key
            )

            extraction_svc = self._get_extraction_service()
            extract_fn = getattr(extraction_svc, "extract_text", extraction_svc.extract)
            extracted = await asyncio.to_thread(
                extract_fn,
                file_bytes=file_bytes,
                file_type=document.file_type,
                filename=document.original_file_name,
            )

            chunking_svc = self._get_chunking_service()
            chunks = await asyncio.to_thread(chunking_svc.chunk_document, extracted)

            if not extracted.full_text.strip() or not chunks:
                if self.chunk_repo is not None:
                    await self.chunk_repo.delete_chunks_by_document(document.id)
                document = await self.document_repo.update(
                    document,
                    status="failed",
                    total_chunks=0,
                    chunks_processed=0,
                    processing_error_code="EMPTY_DOCUMENT",
                )
                if raise_on_error:
                    raise EmptyDocumentError("Document contains no extractable text or chunks.")
                return document

            embedding_adapter = self._get_embedding_adapter()

            if self.chunk_repo is None:
                raise DocumentServiceError("DocumentChunkRepository is not configured.")

            total_chunks = len(chunks)
            has_chunk_session = getattr(self.chunk_repo, "session", None) is not None
            if has_real_session and hasattr(self.document_repo, "set_total_chunks"):
                await self.document_repo.set_total_chunks(
                    document_id=document.id,
                    total_chunks=total_chunks,
                )
            else:
                document = await self.document_repo.update(
                    document,
                    total_chunks=total_chunks,
                    chunks_processed=0,
                )
            await _commit_progress()

            if not has_chunk_session:
                await self.chunk_repo.delete_chunks_by_document(document.id)

            batch_size = max(1, int(getattr(settings, "embedding_upsert_batch_size", 16)))
            processed_count = 0
            upsert_fn = (
                getattr(self.chunk_repo, "upsert_chunks", self.chunk_repo.create_chunks)
                if has_chunk_session
                else self.chunk_repo.create_chunks
            )

            for start_idx in range(0, total_chunks, batch_size):
                batch_chunks = chunks[start_idx : start_idx + batch_size]
                batch_texts = [c.content for c in batch_chunks]
                batch_embeddings = await embedding_adapter.aembed_batch(batch_texts)
                if len(batch_embeddings) != len(batch_chunks) or any(
                    emb is None or len(emb) == 0 for emb in batch_embeddings
                ):
                    raise RuntimeError(
                        f"Incomplete embedding batch for document {document.id}: "
                        f"received {len(batch_embeddings)} vectors for {len(batch_chunks)} chunks."
                    )
                batch_data = [
                    {
                        "chunk_index": c.chunk_index,
                        "content": c.content,
                        "page_number": c.page_number,
                        "token_count": c.token_count,
                        "embedding": emb,
                    }
                    for c, emb in zip(batch_chunks, batch_embeddings)
                ]
                await upsert_fn(document_id=document.id, chunks_data=batch_data)
                processed_count += len(batch_data)
                if has_real_session and hasattr(self.document_repo, "increment_chunks_processed"):
                    await self.document_repo.increment_chunks_processed(
                        document_id=document.id,
                        delta=len(batch_data),
                    )
                # Commit each micro-batch so polling sees real-time progress and locks stay short (P3.5)
                await _commit_progress()

            # Prune any trailing stale chunks if re-indexing produced fewer chunks than prior run
            if has_chunk_session and hasattr(self.chunk_repo, "delete_chunks_above_index"):
                await self.chunk_repo.delete_chunks_above_index(
                    document_id=document.id,
                    max_exclusive_index=total_chunks,
                )

            if processed_count != total_chunks:
                raise RuntimeError(
                    f"Cannot mark document {document.id} as embedded: "
                    f"processed_count={processed_count} != total_chunks={total_chunks}."
                )
            if has_chunk_session and hasattr(self.chunk_repo, "count_null_embedding_chunks"):
                null_chunk_count = await self.chunk_repo.count_null_embedding_chunks(document.id)
                if null_chunk_count > 0:
                    raise RuntimeError(
                        f"Cannot mark document {document.id} as embedded: "
                        f"{null_chunk_count} chunk(s) still have NULL embedding."
                    )

            scan_code = "SCAN_PDF_WARNING" if getattr(extracted, "is_scanned_pdf", False) else None
            document = await self.document_repo.update(
                document,
                status="embedded",
                total_chunks=total_chunks,
                chunks_processed=processed_count,
                embedding_model=getattr(embedding_adapter, "model", settings.embedding_model),
                embedding_dimension=int(
                    getattr(embedding_adapter, "dimension", settings.embedding_dimension)
                ),
                page_count=extracted.total_pages,
                processing_error_code=scan_code,
            )
            await _commit_progress()
            return document

        except ScannedPDFNotSupportedError as exc:
            logger.warning("Document ingestion rejected scanned PDF %s: %s", document_id, exc)
            if self.chunk_repo is not None:
                await self.chunk_repo.delete_chunks_by_document(document.id)
            document = await self.document_repo.update(
                document,
                status="failed",
                total_chunks=0,
                chunks_processed=0,
                processing_error_code="SCANNED_PDF_NOT_SUPPORTED",
            )
            await _commit_progress()
            if raise_on_error:
                raise
            return document

        except EmptyDocumentError as exc:
            logger.warning("Document ingestion failed for %s: %s", document_id, exc)
            if self.chunk_repo is not None:
                await self.chunk_repo.delete_chunks_by_document(document.id)
            document = await self.document_repo.update(
                document,
                status="failed",
                total_chunks=0,
                chunks_processed=0,
                processing_error_code="EMPTY_DOCUMENT",
            )
            await _commit_progress()
            if raise_on_error:
                raise
            return document

        except PageLimitExceededError as exc:
            logger.warning("Document ingestion failed for %s: %s", document_id, exc)
            if self.chunk_repo is not None:
                await self.chunk_repo.delete_chunks_by_document(document.id)
            document = await self.document_repo.update(
                document,
                status="failed",
                total_chunks=0,
                chunks_processed=0,
                processing_error_code="PAGE_LIMIT_EXCEEDED",
            )
            await _commit_progress()
            if raise_on_error:
                raise
            return document

        except CorruptFileError as exc:
            logger.warning("Document ingestion failed for %s: %s", document_id, exc)
            if self.chunk_repo is not None:
                await self.chunk_repo.delete_chunks_by_document(document.id)
            document = await self.document_repo.update(
                document,
                status="failed",
                total_chunks=0,
                chunks_processed=0,
                processing_error_code="CORRUPT_FILE",
            )
            if raise_on_error:
                raise
            return document

        except (UnsupportedFileTypeError, ExtractorUnsupportedTypeError) as exc:
            logger.warning("Document ingestion failed for %s: %s", document_id, exc)
            if self.chunk_repo is not None:
                await self.chunk_repo.delete_chunks_by_document(document.id)
            document = await self.document_repo.update(
                document,
                status="failed",
                total_chunks=0,
                chunks_processed=0,
                processing_error_code="UNSUPPORTED_FILE_TYPE",
            )
            if raise_on_error:
                raise
            return document

        except FileNotFoundStorageError as exc:
            logger.error("Document storage object not found for %s: %s", document_id, exc)
            if self.chunk_repo is not None:
                await self.chunk_repo.delete_chunks_by_document(document.id)
            document = await self.document_repo.update(
                document,
                status="failed",
                total_chunks=0,
                chunks_processed=0,
                processing_error_code="STORAGE_FILE_NOT_FOUND",
            )
            if raise_on_error:
                raise
            return document

        except Exception as exc:
            err_str = str(exc)
            is_quota = "429" in err_str or "RESOURCE_EXHAUSTED" in err_str or "quota" in err_str.lower()
            err_code = "QUOTA_EXCEEDED" if is_quota else "INGESTION_ERROR"
            logger.exception("Error during document ingestion for %s (error_code=%s)", document_id, err_code)
            if session is not None and hasattr(session, "rollback"):
                try:
                    await session.rollback()
                except Exception:
                    pass
            document = await self.document_repo.update(
                document,
                status="failed",
                total_chunks=0,
                chunks_processed=0,
                processing_error_code=err_code,
            )
            await _commit_progress()
            if raise_on_error:
                raise DocumentIngestionError(
                    f"Document ingestion failed: {exc}",
                    error_code=err_code,
                    document=document,
                    original_error=exc,
                ) from exc
            return document


def get_document_service(
    document_repo: Annotated[DocumentRepository, Depends(get_document_repo)],
    course_repo: Annotated[CourseRepository, Depends(get_course_repo)],
    storage_client: Annotated[MinIOStorageClient, Depends(get_storage_client)],
    chunk_repo: Annotated[DocumentChunkRepository, Depends(get_chunk_repo)],
    embedding_adapter: Annotated[EmbeddingAdapterProtocol, Depends(get_embedding_client)],
    extraction_service: Annotated[ExtractionService, Depends(get_extraction_service)],
    chunking_service: Annotated[ChunkingService, Depends(get_chunking_service)],
    tag_repo: Annotated[TagRepository, Depends(get_tag_repo)],
    chapter_repo: Annotated[ChapterRepository, Depends(get_chapter_repo)],
) -> DocumentService:
    """FastAPI dependency provider for DocumentService."""
    return DocumentService(
        document_repo=document_repo,
        course_repo=course_repo,
        storage_client=storage_client,
        chunk_repo=chunk_repo,
        embedding_adapter=embedding_adapter,
        extraction_service=extraction_service,
        chunking_service=chunking_service,
        tag_repo=tag_repo,
        chapter_repo=chapter_repo,
    )


__all__ = [
    "ALLOWED_EXTENSIONS",
    "ALLOWED_MIME_TYPES",
    "MAX_FILE_SIZE_BYTES",
    "ChapterLockTimeoutError",
    "CourseNotFoundError",
    "DocumentDTO",
    "DocumentIngestionError",
    "DocumentNotFoundError",
    "DocumentService",
    "DocumentServiceError",
    "DocumentValidationError",
    "FileTooLargeError",
    "TagAlreadyExistsError",
    "TagDTO",
    "TagNotFoundError",
    "TargetChapterNotFoundError",
    "UnsupportedFileTypeError",
    "get_document_service",
    "validate_file_type",
]
