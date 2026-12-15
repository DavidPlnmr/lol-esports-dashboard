"""Dashboard settings (overridable via environment variables, see `.env.example`)."""

import os

from grid_pipeline.config import DEFAULT_DSN

# PostgreSQL connection: same DATABASE_URL variable as the pipeline (single source of truth).
DSN = DEFAULT_DSN

# Display time zone for dates (the database stores UTC).
TZ = os.environ.get("LOL_TZ", "Europe/Zurich")

# CS = sum of `unit_kills_json[].count` whose `unitName` matches this regex. "minion" covers minions
# and neutral monsters, not wards. The sidebar "Diagnostics" panel lists the `unitName` values actually
# stored; to restrict: LOL_CS_REGEX="^minion$|neutralMinion".
CS_UNIT_REGEX = os.environ.get("LOL_CS_REGEX") or "minion"

# Map side colors.
BLUE = "#4C9BE8"
RED = "#E8574C"
