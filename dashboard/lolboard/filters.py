"""Global filter (sidebar): defines the scope of games shared by all pages."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from grid_pipeline.config import mask_dsn
from lolboard import config, queries


@dataclass(eq=False)
class Scope:
    """Games kept by the global filters; `only()` restricts any table that has `game_id`."""

    games: pd.DataFrame

    @property
    def game_ids(self) -> set[str]:
        return set(self.games["game_id"])

    @property
    def series_ids(self) -> set[str]:
        return set(self.games["series_id"])

    def only(self, df: pd.DataFrame) -> pd.DataFrame:
        return df[df["game_id"].isin(self.game_ids)]


def render_sidebar(games: pd.DataFrame) -> Scope:
    """Renders the filters and stores the scope for the pages (see `current()`)."""
    with st.sidebar:
        st.markdown("### Scope")
        competitions = st.multiselect("Competition", sorted(games["competition"].dropna().unique()), placeholder="All")
        pool = games[games["competition"].isin(competitions)] if competitions else games
        stages = st.multiselect("Stage", sorted(pool["stage"].dropna().unique()), placeholder="All")
        patches = st.multiselect("Patch", sorted(games["patch"].dropna().unique(), reverse=True), placeholder="All")

        if st.button("↻ Refresh data", width="stretch"):
            st.cache_data.clear()
            st.rerun()
        if st.toggle("Data diagnostics", help="Actual stored values: used to tune LOL_CS_REGEX, etc."):
            for title, df in queries.diagnostics().items():
                st.markdown(f"**{title}**")
                st.dataframe(df, hide_index=True)
        st.caption(f"Database: `{mask_dsn(config.DSN)}`")

    mask = pd.Series(True, index=games.index)
    if competitions:
        mask &= games["competition"].isin(competitions)
    if stages:
        mask &= games["stage"].isin(stages)
    if patches:
        mask &= games["patch"].isin(patches)
    scope = Scope(games[mask])
    st.session_state["scope"] = scope
    return scope


def current() -> Scope:
    return st.session_state["scope"]
