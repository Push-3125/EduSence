"""Shared upload streaming and binary magic-byte validation utilities (P4.2 [H5][N6])."""

from __future__ import annotations

import inspect
import io
import zipfile
from pathlib import Path
from typing import Any

CHUNK_READ_SIZE_BYTES: int = 1024 * 1024  # 1 MiB


class UploadFileTooLargeError(ValueError):
    """Raised while streaming an UploadFile once its size exceeds max_bytes."""

    def __init__(self, message: str, *, bytes_read: int, max_bytes: int) -> None:
        super().__init__(message)
        self.bytes_read = bytes_read
        self.max_bytes = max_bytes


async def read_upload_file_limited(
    file: Any,
    max_bytes: int,
    *,
    chunk_size: int = CHUNK_READ_SIZE_BYTES,
) -> bytes:
    """Read an UploadFile (or file-like object) in chunks, aborting once > max_bytes.

    Stops reading as soon as total bytes exceed ``max_bytes`` so oversized uploads
    are rejected with HTTP 413 without buffering the full payload in RAM.
    """
    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive.")

    buf = bytearray()
    total = 0
    read_fn = file.read

    while True:
        remaining_budget = (max_bytes - total) + 1
        to_read = min(chunk_size, remaining_budget)
        try:
            res = read_fn(to_read)
        except TypeError:
            # Fallback for simple test doubles whose read() takes no size argument.
            res = read_fn()
            chunk = await res if inspect.isawaitable(res) else res
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise UploadFileTooLargeError(
                    f"Uploaded file exceeds maximum allowed size of {max_bytes / (1024 * 1024):.0f} MB.",
                    bytes_read=total,
                    max_bytes=max_bytes,
                )
            buf.extend(chunk)
            break

        chunk = await res if inspect.isawaitable(res) else res
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise UploadFileTooLargeError(
                f"Uploaded file exceeds maximum allowed size of {max_bytes / (1024 * 1024):.0f} MB.",
                bytes_read=total,
                max_bytes=max_bytes,
            )
        buf.extend(chunk)

    return bytes(buf)


def _verify_ooxml_zip(file_bytes: bytes, required_prefix: str, format_label: str) -> None:
    """Verify OOXML archive magic bytes, valid ZIP structure, [Content_Types].xml, and required dir."""
    if not file_bytes.startswith(b"PK\x03\x04"):
        raise ValueError(f"File content does not match {format_label} magic signature.")
    try:
        with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
            names = zf.namelist()
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError(f"File content is not a valid {format_label} archive.") from exc

    has_content_types = "[Content_Types].xml" in names
    has_required_dir = any(name.startswith(required_prefix) for name in names)
    if not (has_content_types and has_required_dir):
        raise ValueError(
            f"Archive does not contain required {format_label} structure "
            f"('[Content_Types].xml' and '{required_prefix}')."
        )


def verify_file_magic_bytes(filename: str, file_bytes: bytes) -> None:
    """Validate authentic binary magic bytes against the claimed file extension.

    Supported binary formats:
    - ``.pdf``: ``%PDF-``
    - ``.docx``: ZIP ``PK\\x03\\x04`` with ``[Content_Types].xml`` and ``word/``
    - ``.pptx``: ZIP ``PK\\x03\\x04`` with ``[Content_Types].xml`` and ``ppt/``
    - ``.png``: ``\\x89PNG\\r\\n\\x1a\\n``
    - ``.jpg`` / ``.jpeg``: ``\\xff\\xd8\\xff``
    - ``.webp``: ``RIFF....WEBP``

    Raises:
        ValueError: If binary signature does not match the claimed extension.
    """
    ext = Path(filename).suffix.lower()

    if ext == ".pdf":
        if not file_bytes.startswith(b"%PDF-"):
            raise ValueError("File content does not match valid PDF magic signature (%PDF-).")
    elif ext == ".png":
        if not file_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("File content does not match valid PNG magic signature.")
    elif ext in (".jpg", ".jpeg"):
        if not file_bytes.startswith(b"\xff\xd8\xff"):
            raise ValueError("File content does not match valid JPEG magic signature.")
    elif ext == ".webp":
        if not (len(file_bytes) >= 12 and file_bytes[:4] == b"RIFF" and file_bytes[8:12] == b"WEBP"):
            raise ValueError("File content does not match valid WEBP magic signature.")
    elif ext == ".docx":
        _verify_ooxml_zip(file_bytes, "word/", "DOCX")
    elif ext == ".pptx":
        _verify_ooxml_zip(file_bytes, "ppt/", "PPTX")


__all__ = [
    "CHUNK_READ_SIZE_BYTES",
    "UploadFileTooLargeError",
    "read_upload_file_limited",
    "verify_file_magic_bytes",
]
