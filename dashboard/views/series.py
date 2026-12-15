"""Series page: filterable list; clicking a row opens its games, team stats and player stats."""

import streamlit as st

from lolboard import filters, metrics, queries, series_detail
from lolboard.columns import DATETIME, icon

scope = filters.current()
games = queries.games()
all_series = metrics.series_table(games)
series = all_series[all_series["series_id"].isin(scope.series_ids)]

st.title("Series")

# --- Page-local search ----------------------------------------------------------------------
c1, c2 = st.columns([3, 1])
team_names = sorted(set(series["team_a"].dropna()) | set(series["team_b"].dropna()))
teams = c1.multiselect("Team", team_names, placeholder="All teams")
formats = c2.multiselect(
    "Format",
    sorted(series["format"].dropna().unique()),
    placeholder="All",
    format_func=lambda f: f.replace("best-of-", "Bo"),
)
if teams:
    series = series[series["team_a"].isin(teams) | series["team_b"].isin(teams)]
if formats:
    series = series[series["format"].isin(formats)]
series = series.reset_index(drop=True)

# --- Indicateurs ----------------------------------------------------------------------------------------
scope_games = games[games["series_id"].isin(series["series_id"])]
k = st.columns(4)
k[0].metric("Series", len(series))
k[1].metric("Games", len(scope_games))
k[2].metric("Teams", len(set(series["team_a"].dropna()) | set(series["team_b"].dropna())))
k[3].metric("Average game duration", metrics.fmt_duration(scope_games["duration_s"].mean()))

if series.empty:
    st.warning("No series match the filters.")
    st.stop()

# --- Series list (clickable) -----------------------------------------------------------------------
table = series.assign(
    format=series["format"].fillna("").str.replace("best-of-", "Bo", regex=False),
    logo_a=series["team_a_id"].map(queries.team_logo),
    logo_b=series["team_b_id"].map(queries.team_logo),
)[
    [
        "date",
        "tournament",
        "logo_a",
        "team_a",
        "score",
        "team_b",
        "logo_b",
        "format",
        "games",
        "minutes",
        "patches",
        "winner",
    ]
].rename(
    columns={
        "date": "Date",
        "tournament": "Tournament",
        "logo_a": " ",
        "logo_b": "  ",
        "team_a": "Team A",
        "score": "Score",
        "team_b": "Team B",
        "format": "Format",
        "games": "Games",
        "minutes": "Duration",
        "patches": "Patch",
        "winner": "Winner",
    }
)

st.caption("Click a series to show its detail.")
nonce = st.session_state.setdefault("grid_nonce", 0)
grid_key = f"series_grid_{nonce}_{hash(tuple(series['series_id']))}"  # changing the filters resets the selection
event = st.dataframe(
    table,
    hide_index=True,
    key=grid_key,
    on_select="rerun",
    selection_mode="single-row",
    height=min(38 + 35 * len(table), 345),
    column_config={
        "Date": DATETIME,
        " ": icon(),
        "  ": icon(),
        "Score": st.column_config.TextColumn(width="small"),
        "Format": st.column_config.TextColumn(width="small"),
        "Games": st.column_config.NumberColumn(format="%d", width="small"),
        "Duration": st.column_config.NumberColumn(format="%.0f min", width="small"),
        "Patch": st.column_config.TextColumn(width="small"),
    },
)

if event.selection.rows:
    chosen = series.loc[event.selection.rows[0], "series_id"]
    if chosen != st.session_state.get("series_id"):
        st.session_state["series_id"] = chosen
        st.query_params["series"] = chosen
elif "series_id" not in st.session_state and st.query_params.get("series"):
    st.session_state["series_id"] = st.query_params["series"]  # direct link ?series=<id>

# --- Selected series detail --------------------------------------------------------------------
current = st.session_state.get("series_id")
st.divider()
if not current:
    st.info("👆 Select a series in the list to see its games.")
else:
    match = all_series[all_series["series_id"] == current]
    if match.empty:
        st.warning(f"Series not found: {current}")
    else:
        if st.button("✕ Close series"):
            st.session_state.pop("series_id", None)
            st.query_params.clear()
            st.session_state["grid_nonce"] = nonce + 1
            st.rerun()
        series_detail.render_series(match.iloc[0], games)
