"""Small dependency-free utilities."""

import re

ISO_DURATION = re.compile(r"^P(?:T)?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?$")


def iso_seconds(value: str | None) -> float | None:
    m = ISO_DURATION.match(value) if value else None
    if not m:
        return None
    h, mn, s = m.groups()
    return round(int(h or 0) * 3600 + int(mn or 0) * 60 + float(s or 0), 3)
