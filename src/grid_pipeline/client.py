import json
import os
import sys
import time
from typing import Any

import requests

from grid_pipeline.utils import iso_seconds


class GridError(Exception):
    """Error returned by the GRID GraphQL API or caused by a network failure."""

    def __init__(self, message: str, errors: list[dict[str, Any]] | None = None):
        super().__init__(message)
        self.errors = errors or []


def unsupported_field_paths(errors: list[dict[str, Any]]) -> list[list[str]]:
    """Paths of fields rejected by the API for the series data version (e.g. "only available from version 3.50")."""
    paths = []
    for err in errors:
        if "only available from version" in str(err.get("message", "")):
            keys = [k for k in err.get("path") or [] if isinstance(k, str)]
            if len(keys) > 1:
                paths.append(keys[1:])  # drop the root query name ("seriesState")
    return paths


def rate_limit_wait(errors: list[dict[str, Any]]) -> float | None:
    """Seconds to wait if the GraphQL errors signal a rate limit, otherwise None."""
    for err in errors:
        ext = err.get("extensions") or {}
        if ext.get("errorDetail") == "ENHANCE_YOUR_CALM" or "rate limit" in str(err.get("message", "")).lower():
            return (iso_seconds(ext.get("rateLimitResetsIn")) or 30) + 1
    return None


SERIES_QUERY = """
query Series($first: Int!, $after: Cursor, $filter: SeriesFilter) {
  allSeries(first: $first, after: $after, filter: $filter,
            orderBy: StartTimeScheduled, orderDirection: ASC) {
    pageInfo { hasNextPage endCursor }
    edges { node { id tournament { id name } } }
  }
}
"""


class GridClient:
    """GraphQL HTTP client with exponential retries and series pagination."""

    def __init__(self, central_url: str, state_url: str, api_key: str | None = None, max_retries: int = 5):
        self.central_url = central_url
        self.state_url = state_url
        self.api_key = api_key or os.environ.get("GRID_API_KEY")
        if not self.api_key:
            raise GridError("Missing GRID_API_KEY environment variable (see .env.example).")
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.headers.update(
            {
                "x-api-key": self.api_key,
                "Content-Type": "application/json",
            }
        )

    def execute(self, url: str, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
        payload = {"query": query, "variables": variables or {}}

        for attempt in range(self.max_retries):
            try:
                resp = self.session.post(url, json=payload, timeout=60)
            except requests.RequestException as exc:
                wait = 2**attempt
                print(f"[network] {exc} -> retrying in {wait}s", file=sys.stderr)
                time.sleep(wait)
                continue

            if resp.status_code == 429 or resp.status_code >= 500:
                wait = int(resp.headers.get("Retry-After", 2**attempt))
                print(f"[HTTP {resp.status_code}] retrying in {wait}s", file=sys.stderr)
                time.sleep(wait)
                continue

            if resp.status_code in (401, 403):
                raise GridError(f"Access denied ({resp.status_code}).")

            resp.raise_for_status()
            body = resp.json()
            if body.get("errors"):
                wait = rate_limit_wait(body["errors"])
                if wait is not None:
                    print(f"[GRID rate limit] resuming in {wait:.0f}s", file=sys.stderr)
                    time.sleep(wait)
                    continue
                raise GridError(json.dumps(body["errors"], indent=2, ensure_ascii=False), body["errors"])
            return body["data"]

        raise GridError(f"Failed after {self.max_retries} attempts.")

    def query_state(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        return self.execute(self.state_url, query, variables)

    def list_series(self, since: str, until: str, title_id: str) -> list[dict[str, Any]]:
        last_error = None
        for base_filter in ({"titleId": title_id}, {"titleIds": [title_id]}):
            flt = {**base_filter, "startTimeScheduled": {"gte": since, "lte": until}}
            nodes, after = [], None
            try:
                while True:
                    data = self.execute(
                        self.central_url,
                        SERIES_QUERY,
                        {"first": 50, "after": after, "filter": flt},
                    )
                    block = data["allSeries"]
                    nodes.extend(e["node"] for e in block["edges"])
                    if not block["pageInfo"]["hasNextPage"]:
                        return nodes
                    after = block["pageInfo"]["endCursor"]
            except GridError as exc:
                last_error = exc
        raise GridError(f"Unable to list series:\n{last_error}")

    def get_team_assets(self, team_ids: list[str], batch_size: int = 20) -> dict[str, dict[str, Any]]:
        """Short name, logo and color of the teams (Central Data), in batches of GraphQL aliases to limit calls."""
        out: dict[str, dict[str, Any]] = {}
        for i in range(0, len(team_ids), batch_size):
            batch = team_ids[i : i + batch_size]
            body = " ".join(
                f't{n}: team(id: "{tid}") {{ id nameShortened logoUrl colorPrimary }}' for n, tid in enumerate(batch)
            )
            data = self.execute(self.central_url, f"query {{ {body} }}")
            for node in data.values():
                if node:
                    out[str(node["id"])] = node
        return out
