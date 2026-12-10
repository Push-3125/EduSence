"""Detect environment variable drift between Settings, .env.example, and docker-compose.azure.yml.

Usage:
    python scripts/check_env_drift.py

Exit code:
    0 if all Settings env aliases are present in .env.example and docker-compose.azure.yml
    1 if any required Settings env alias is missing (drift detected).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402

ENV_EXAMPLE_PATH = REPO_ROOT / ".env.example"
AZURE_COMPOSE_PATH = REPO_ROOT / "docker-compose.azure.yml"

# Optional vars that are only needed on specific services or intentionally unset by default.
OPTIONAL_COMPOSE_KEYS: frozenset[str] = frozenset(
    {
        "APP_NAME",
        "CELERY_MAX_MEMORY_PER_CHILD_KB",
        "API_V1_PREFIX",
        "POSTGRES_HOST",
        "POSTGRES_PORT",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "REDIS_HOST",
        "REDIS_PORT",
        "REDIS_DB",
        "GEMINI_EMBEDDING_DIMENSION",
    }
)


def parse_env_example_keys(path: Path) -> set[str]:
    """Extract all KEY=... identifiers from .env.example."""
    keys: set[str] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^([A-Z0-9_]+)\s*=", stripped)
        if match:
            keys.add(match.group(1))
    return keys


def parse_compose_env_keys(path: Path) -> set[str]:
    """Extract environment keys declared in x-common-env, x-ai-provider-env, and service environment blocks."""
    keys: set[str] = set()
    in_env_block = False
    block_indent = -1
    for line in path.read_text(encoding="utf-8").splitlines():
        raw = line.rstrip("\r\n")
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip(" "))

        if re.match(r"^(x-common-env|x-ai-provider-env|environment)\s*:", stripped):
            in_env_block = True
            block_indent = indent
            continue

        if in_env_block:
            if indent <= block_indent:
                in_env_block = False
                block_indent = -1
                if re.match(r"^(x-common-env|x-ai-provider-env|environment)\s*:", stripped):
                    in_env_block = True
                    block_indent = indent
                continue
            if stripped.startswith("<<:"):
                continue
            match = re.match(r"^([A-Z0-9_]+)\s*:", stripped)
            if match:
                keys.add(match.group(1))
    return keys


def get_settings_env_aliases() -> set[str]:
    """Return every environment variable alias declared on Settings."""
    aliases: set[str] = set()
    for field_name, field_info in Settings.model_fields.items():
        alias = field_info.alias or field_name.upper()
        aliases.add(str(alias).upper())
    return aliases


def main() -> int:
    settings_keys = get_settings_env_aliases()
    env_example_keys = parse_env_example_keys(ENV_EXAMPLE_PATH)
    azure_compose_keys = parse_compose_env_keys(AZURE_COMPOSE_PATH)

    missing_in_example = sorted(settings_keys - env_example_keys)
    missing_in_azure = sorted((settings_keys - azure_compose_keys) - OPTIONAL_COMPOSE_KEYS)
    extra_in_example = sorted(env_example_keys - settings_keys)

    print(f"Settings env keys: {len(settings_keys)}")
    print(f".env.example keys: {len(env_example_keys)}")
    print(f"docker-compose.azure.yml env keys: {len(azure_compose_keys)}")

    if missing_in_example:
        print("\n[DRIFT] Missing from .env.example:")
        for key in missing_in_example:
            print(f"  - {key}")

    if missing_in_azure:
        print("\n[DRIFT] Missing from docker-compose.azure.yml:")
        for key in missing_in_azure:
            print(f"  - {key}")

    if extra_in_example:
        print(f"\n[INFO] Non-Settings keys in .env.example (infra/frontend/docker): {len(extra_in_example)}")

    if missing_in_example or missing_in_azure:
        return 1

    print("\nOK: No required env drift detected.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
