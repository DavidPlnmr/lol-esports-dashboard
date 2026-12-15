"""Pipeline configuration (environment variables / `.env`)."""

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

load_dotenv()


def project_root() -> Path:
    """Project directory (first parent containing `pyproject.toml`), regardless of the launch directory."""
    cwd = Path.cwd().resolve()
    return next((p for p in (cwd, *cwd.parents) if (p / "pyproject.toml").exists()), cwd)


BASE_URL = os.environ.get("GRID_BASE_URL", "https://api-op.grid.gg")
DEFAULT_DSN = os.environ.get("DATABASE_URL", "")
RAW_DIR = Path(os.environ.get("GRID_RAW_DIR") or project_root() / "raw")

CENTRAL_URL = f"{BASE_URL}/central-data/graphql"
STATE_URL = f"{BASE_URL}/live-data-feed/series-state/graphql"
LOL_TITLE_ID = "3"


def mask_dsn(dsn: str) -> str:
    """DSN without password, safe to show in logs or the UI."""
    u = urlsplit(dsn)
    auth = f"{u.username}:***@" if u.username else ""
    port = f":{u.port}" if u.port else ""
    return f"{u.scheme}://{auth}{u.hostname or '?'}{port}{u.path}"


@dataclass(frozen=True)
class PipelineConfig:
    central_url: str = CENTRAL_URL
    state_url: str = STATE_URL
    title_id: str = LOL_TITLE_ID
    raw_dir: Path = RAW_DIR
    auto_depth: int = 3
    dsn: str = DEFAULT_DSN

    @property
    def schema_file(self) -> Path:
        return self.raw_dir / "schema_state.json"
