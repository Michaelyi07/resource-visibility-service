"""Environment-only configuration."""

from __future__ import annotations

import os

_DEFAULT_SQLITE = "sqlite:///./resource_visibility_local.db"


def get_database_url() -> str:
    """DATABASE_URL from the environment; no credentials in code."""
    return os.environ.get("DATABASE_URL", _DEFAULT_SQLITE)
