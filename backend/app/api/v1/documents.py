"""Documents API router for university study document uploads and management (US 2.10)."""

import logging
import uuid
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)

from app.core.security import get_current_active_user
from app.schemas.documents import (
    DocumentActionResponse,
    DocumentData,
    DocumentListData,
    DocumentListResponse,
    DocumentResponse,
    TagCreateRequest,
    TagData,
    TagListData,
    TagListResponse,
    TagResponse,
)
from app.services.auth_service import UserDTO
from app.services.document_service import (
    ChapterLockTimeoutError,
    CourseNotFoundError,
    DocumentDTO,
    DocumentNotFoundError,
    DocumentService,
    DocumentServiceError,
    DocumentValidationError,
    FileTooLargeError,
    TagNotFoundError,
    TargetChapterNotFoundError,
    UnsupportedFileTypeError,
    get_document_service,
)

logger = logging.getLogger("edusense.api.documents")

router = APIRouter(prefix="/api/v1/documents", tags=["documents"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _to_document_data(dto: DocumentDTO) -> DocumentData:
    """Map domain DocumentDTO to presentation DocumentData schema."""
    return DocumentData(
        id=dto.id,
        user_id=dto.user_id,
        course_id=dto.course_id,
        title=dto.title,
        original_file_name=dto.original_file_name,
        storage_object_key=dto.storage_object_key,
        file_type=dto.file_type,
        file_size_bytes=dto.file_size_bytes,
        page_count=dto.page_count,
        status=dto.status,
        total_chunks=dto.total_chunks,
        chunks_processed=dto.chunks_processed,
        processing_error_code=dto.processing_error_code,
        created_at=dto.created_at,
        updated_at=dto.updated_at,
        download_url=dto.download_url,
        tags=dto.tags,
        document_role=dto.document_role,
        target_chapter_id=dto.target_chapter_id,
        notebook_source_id=dto.notebook_source_id,
        notebook_sync_status=dto.notebook_sync_status,
        is_scanned_pdf=dto.is_scanned_pdf,
        scan_warning=dto.scan_warning,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/upload",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload study document",
)
@router.post(
    "",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
async def upload_document(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    file: Annotated[
        UploadFile,
        File(description="Document file (PDF, DOCX, PNG, JPEG, WEBP; max 20MB)"),
    ],
    title: Annotated[str | None, Form(description="Optional custom title for the document")] = None,
    course_id: Annotated[str | None, Form(description="Optional associated course UUID")] = None,
    document_role: Annotated[
        Literal["lecture", "textbook", "syllabus", "other"] | None,
        Form(description="Optional role ('lecture', 'textbook', 'syllabus', 'other')"),
    ] = None,
    target_chapter_id: Annotated[
        str | None,
        Form(description="Optional target chapter UUID within the course"),
    ] = None,
) -> DocumentResponse:
    """Upload study document with binary storage in private MinIO and metadata in PostgreSQL.

    Enforces file extension, MIME type, 20 MB size limit, and course tenant ownership.
    """
    parsed_course_id: uuid.UUID | None = None
    if course_id and course_id.strip() and course_id.strip() != "00000000-0000-0000-0000-000000000000":
        try:
            parsed_course_id = uuid.UUID(course_id.strip())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid course_id UUID format.",
            )

    parsed_target_chapter_id: uuid.UUID | None = None
    if target_chapter_id and target_chapter_id.strip():
        cleaned_target = target_chapter_id.strip()
        if cleaned_target == "00000000-0000-0000-0000-000000000000":
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid target_chapter_id UUID format.",
            )
        try:
            parsed_target_chapter_id = uuid.UUID(cleaned_target)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid target_chapter_id UUID format.",
            )

    try:
        upload_kwargs: dict[str, object] = {
            "user_id": current_user.id,
            "file": file,
            "title": title,
            "course_id": parsed_course_id,
            "plan_code": current_user.current_plan_code or "free",
        }
        if document_role is not None:
            upload_kwargs["document_role"] = document_role
        if parsed_target_chapter_id is not None:
            upload_kwargs["target_chapter_id"] = parsed_target_chapter_id
        dto = await document_service.upload_document(**upload_kwargs)  # type: ignore[arg-type]
    except UnsupportedFileTypeError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except CourseNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Course not found.",
        ) from exc
    except TargetChapterNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Target chapter not found.",
        ) from exc
    except DocumentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except DocumentServiceError as exc:
        logger.exception("Document upload failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process document upload. Please try again later.",
        ) from exc

    return DocumentResponse(
        success=True,
        data=_to_document_data(dto),
        message="Document uploaded successfully.",
    )


@router.get(
    "",
    response_model=DocumentListResponse,
    status_code=status.HTTP_200_OK,
    summary="List authenticated student's documents",
)
async def list_documents(
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
    q: Annotated[
        str | None,
        Query(description="Search keyword matching document title or original filename"),
    ] = None,
    tag: Annotated[
        str | None,
        Query(description="Filter documents by attached tag name"),
    ] = None,
    file_type: Annotated[
        str | None,
        Query(description="Filter documents by file type or MIME string"),
    ] = None,
    course_id: Annotated[
        uuid.UUID | None,
        Query(description="Filter documents by course UUID"),
    ] = None,
    status_filter: Annotated[
        str | None,
        Query(
            alias="status",
            pattern="^(pending|processing|embedded|failed)$",
            description="Filter by processing status",
        ),
    ] = None,
    document_role: Annotated[
        Literal["lecture", "textbook", "syllabus", "other"] | None,
        Query(description="Filter by document role ('lecture', 'textbook', 'syllabus', 'other')"),
    ] = None,
    sort_by: Annotated[
        str,
        Query(
            pattern="^(title|created_at|updated_at|file_size_bytes)$",
            description="Field to sort by ('title', 'created_at', 'updated_at', 'file_size_bytes')",
        ),
    ] = "created_at",
    sort_order: Annotated[
        str,
        Query(
            pattern="^(asc|desc)$",
            description="Sort direction ('asc' or 'desc')",
        ),
    ] = "desc",
    skip: Annotated[int, Query(ge=0, description="Records to skip")] = 0,
    limit: Annotated[int, Query(ge=1, le=100, description="Records to return")] = 50,
) -> DocumentListResponse:
    """List documents belonging strictly to the authenticated student with search, filtering, and sorting."""
    list_kwargs: dict[str, object] = {
        "user_id": current_user.id,
        "course_id": course_id,
        "status": status_filter,
        "search_query": q,
        "file_type": file_type,
        "tag": tag,
        "sort_by": sort_by,
        "sort_order": sort_order,
        "skip": skip,
        "limit": limit,
    }
    if document_role is not None:
        list_kwargs["document_role"] = document_role
    items, total = await document_service.list_documents(**list_kwargs)  # type: ignore[arg-type]
    return DocumentListResponse(
        success=True,
        data=DocumentListData(
            items=[_to_document_data(d) for d in items],
            total=total,
            skip=skip,
            limit=limit,
        ),
        message="Documents retrieved successfully.",
    )


@router.get(
    "/{document_id}",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Get document metadata and presigned download URL",
)
async def get_document(
    document_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Retrieve document metadata and presigned download URL with student tenant isolation."""
    try:
        dto = await document_service.get_document(
            document_id=document_id,
            user_id=current_user.id,
            generate_download_url=True,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        ) from exc

    return DocumentResponse(
        success=True,
        data=_to_document_data(dto),
        message="Document retrieved successfully.",
    )


@router.delete(
    "/{document_id}",
    response_model=DocumentActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete study document",
)
async def delete_document(
    document_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentActionResponse:
    """Delete study document from both MinIO storage and PostgreSQL metadata catalog."""
    try:
        await document_service.delete_document(
            document_id=document_id,
            user_id=current_user.id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        ) from exc
    except ChapterLockTimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc

    return DocumentActionResponse(
        success=True,
        message="Document deleted successfully.",
    )


@router.post(
    "/{document_id}/retry",
    response_model=DocumentResponse,
    status_code=status.HTTP_200_OK,
    summary="Retry processing study document",
)
async def retry_document(
    document_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Trigger background extraction, chunking, and embedding retry for a document."""
    try:
        dto = await document_service.retry_document_ingestion(
            document_id=document_id,
            user_id=current_user.id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        ) from exc
    except DocumentServiceError as exc:
        logger.exception("Document ingestion retry failed for %s: %s", document_id, exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retry document processing. Please try again later.",
        ) from exc

    return DocumentResponse(
        success=True,
        data=_to_document_data(dto),
        message="Document processing retry initiated successfully.",
    )


# ---------------------------------------------------------------------------
# Document Tags Sub-endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/{document_id}/tags",
    response_model=TagResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add tag to document",
)
async def add_tag_to_document(
    document_id: uuid.UUID,
    payload: TagCreateRequest,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> TagResponse:
    """Attach a tag to a study document, creating the tag if it does not yet exist."""
    try:
        tag_dto = await document_service.add_tag_to_document(
            user_id=current_user.id,
            document_id=document_id,
            tag_name=payload.name,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        ) from exc
    except DocumentValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return TagResponse(
        success=True,
        data=TagData(
            id=tag_dto.id,
            name=tag_dto.name,
            document_count=tag_dto.document_count,
            created_at=tag_dto.created_at,
        ),
        message="Tag added to document successfully.",
    )


@router.delete(
    "/{document_id}/tags/{tag_id}",
    response_model=DocumentActionResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove tag from document",
)
async def remove_tag_from_document(
    document_id: uuid.UUID,
    tag_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentActionResponse:
    """Remove a tag association from a study document."""
    try:
        await document_service.remove_tag_from_document(
            user_id=current_user.id,
            document_id=document_id,
            tag_id=tag_id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        ) from exc
    except TagNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Tag not found on document.",
        ) from exc

    return DocumentActionResponse(
        success=True,
        message="Tag removed from document successfully.",
    )


@router.get(
    "/{document_id}/tags",
    response_model=TagListResponse,
    status_code=status.HTTP_200_OK,
    summary="List tags attached to document",
)
async def get_document_tags(
    document_id: uuid.UUID,
    current_user: Annotated[UserDTO, Depends(get_current_active_user)],
    document_service: Annotated[DocumentService, Depends(get_document_service)],
) -> TagListResponse:
    """List all tags attached to a specific study document."""
    try:
        tags = await document_service.get_document_tags(
            user_id=current_user.id,
            document_id=document_id,
        )
    except DocumentNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Document not found.",
        ) from exc

    tag_items = [
        TagData(
            id=t.id,
            name=t.name,
            document_count=t.document_count,
            created_at=t.created_at,
        )
        for t in tags
    ]
    return TagListResponse(
        success=True,
        data=TagListData(items=tag_items, total=len(tag_items)),
        message="Document tags retrieved successfully.",
    )
