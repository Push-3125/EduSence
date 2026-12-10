"""AST regression test for P5.6 [H12]: blocking storage_client & extraction_service calls in async def."""

from __future__ import annotations

import ast
from pathlib import Path

SERVICES_DIR = Path(__file__).resolve().parents[1] / "app" / "services"

BLOCKING_STORAGE_METHODS = {
    "upload_file",
    "download_file",
    "delete_file",
    "generate_presigned_download_url",
}
BLOCKING_EXTRACTION_METHODS = {"extract"}


def _is_direct_blocking_call(node: ast.Call) -> str | None:
    if not isinstance(node.func, ast.Attribute):
        return None
    method = node.func.attr
    val = node.func.value
    if isinstance(val, ast.Attribute) and val.attr == "storage_client" and method in BLOCKING_STORAGE_METHODS:
        return f"storage_client.{method}()"
    if isinstance(val, ast.Attribute) and val.attr == "extraction_service" and method in BLOCKING_EXTRACTION_METHODS:
        return f"extraction_service.{method}()"
    return None


def test_no_direct_blocking_storage_or_extraction_calls_in_async_services() -> None:
    """Every blocking MinIO/extraction call inside an async def in app/services/ must go through asyncio.to_thread."""
    violations: list[str] = []
    for py_file in sorted(SERVICES_DIR.glob("*.py")):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if not isinstance(node, ast.AsyncFunctionDef):
                continue
            for child in ast.walk(node):
                if isinstance(child, ast.Call):
                    found = _is_direct_blocking_call(child)
                    if found:
                        violations.append(f"{py_file.name}:{child.lineno} in {node.name}: {found}")
    assert violations == [], f"Blocking I/O inside async def found: {violations}"
