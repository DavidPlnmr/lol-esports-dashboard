"""External images: champion icons (Data Dragon, Riot's public CDN, no key needed)."""

from __future__ import annotations

import re

import requests
import streamlit as st

DDRAGON = "https://ddragon.leagueoflegends.com"


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


@st.cache_data(ttl=86400, show_spinner=False)
def _fetch_index() -> dict[str, str]:
    """normalized name -> icon URL, for the latest CDN version. Raises on failure (so it is not cached)."""
    version = requests.get(f"{DDRAGON}/api/versions.json", timeout=5).json()[0]
    data = requests.get(f"{DDRAGON}/cdn/{version}/data/en_US/champion.json", timeout=5).json()["data"]
    return {_key(c["name"]): f"{DDRAGON}/cdn/{version}/img/champion/{c['image']['full']}" for c in data.values()}


def _index() -> dict[str, str]:
    try:
        return _fetch_index()
    except (requests.RequestException, ValueError, KeyError, IndexError):
        return {}  # CDN unreachable: the dashboard still works, just without icons


def champion_icon(name: str | None) -> str | None:
    """Champion icon URL, or None if unknown / CDN unavailable."""
    return _index().get(_key(name)) if isinstance(name, str) else None
