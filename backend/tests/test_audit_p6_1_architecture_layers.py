"""AST architecture boundary guardrails (P6.1 [H18]).

Enforces strict EduSense layering invariants:
1. app/api/ and app/services/ never import app.providers or google.genai.
2. app/schemas/ never imports app.services.
3. app/services/ never imports app.worker.tasks.
4. app/api/health.py never imports sqlalchemy (raw SQL lives in repositories).
"""

from __future__ import annotations

import ast
from pathlib import Path

APP_DIR = Path(__file__).resolve().parents[1] / "app"


def _imported_modules(py_file: Path) -> list[tuple[int, str]]:
    tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
    imports: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((node.lineno, alias.name))
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.append((node.lineno, node.module))
    return imports


def test_api_and_services_never_import_providers_or_genai() -> None:
    """API routers and business services must never import app.providers or google.genai."""
    violations: list[str] = []
    for folder in ("api", "services"):
        for py_file in sorted((APP_DIR / folder).rglob("*.py")):
            for lineno, mod in _imported_modules(py_file):
                if mod.startswith("app.providers") or mod == "google.genai" or mod.startswith("google.genai."):
                    violations.append(f"{py_file.relative_to(APP_DIR)}:{lineno} imports {mod}")
    assert violations == [], f"Provider isolation violated: {violations}"


def test_schemas_never_import_services() -> None:
    """Pydantic schemas must never depend on app.services (breaks circular layering)."""
    violations: list[str] = []
    for py_file in sorted((APP_DIR / "schemas").rglob("*.py")):
        for lineno, mod in _imported_modules(py_file):
            if mod.startswith("app.services"):
                violations.append(f"{py_file.relative_to(APP_DIR)}:{lineno} imports {mod}")
    assert violations == [], f"Schemas -> Services import violation: {violations}"


def test_services_never_import_worker_tasks() -> None:
    """Services must dispatch Celery tasks via TaskQueueClient, never import app.worker.tasks.*."""
    violations: list[str] = []
    for py_file in sorted((APP_DIR / "services").rglob("*.py")):
        for lineno, mod in _imported_modules(py_file):
            if mod.startswith("app.worker.tasks"):
                violations.append(f"{py_file.relative_to(APP_DIR)}:{lineno} imports {mod}")
    assert violations == [], f"Services -> Worker tasks import violation: {violations}"


def test_health_router_never_imports_sqlalchemy() -> None:
    """app/api/health.py must delegate DB probes through HealthService/HealthRepository."""
    health_file = APP_DIR / "api" / "health.py"
    violations = [
        f"{lineno}: {mod}"
        for lineno, mod in _imported_modules(health_file)
        if mod == "sqlalchemy" or mod.startswith("sqlalchemy.")
    ]
    assert violations == [], f"api/health.py imports SQLAlchemy directly: {violations}"
