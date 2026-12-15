"""Reusable UI components: HTML headers, draft chips, clickable game log."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from lolboard import assets, colors, config, metrics
from lolboard.style import esc, logo_html


def table_height(n_rows: int) -> int:
    """Height (px) of a `st.dataframe` showing `n_rows` rows without scrolling."""
    return (n_rows + 1) * 35 + 3


def entity_banner(entity_id: str, title: str, color: str, subtitle: str | None = None, size: int = 56) -> None:
    """ "Logo + name" banner in the team's colors (team and player profiles)."""
    sub = f'<span class="tb-stats">{esc(subtitle)}</span>' if subtitle else ""
    st.markdown(
        f'<div class="team-banner" style="--c:{color}">{logo_html(entity_id, size)}'
        f'<span class="tb-name" style="font-size:{size / 36:.2f}rem">{esc(title)}</span>{sub}</div>',
        unsafe_allow_html=True,
    )


def series_header(row: pd.Series) -> None:
    a_win, b_win = row["score_a"] > row["score_b"], row["score_b"] > row["score_a"]
    color_a, color_b = colors.distinct_colors([row["team_a_id"], row["team_b_id"]])
    date = row["date"].strftime("%d/%m/%Y %H:%M") if pd.notna(row["date"]) else "unknown date"
    fmt = (row["format"] or "").replace("best-of-", "Bo")
    meta = " · ".join(
        x
        for x in [
            row["tournament"],
            date,
            fmt,
            f"patch {row['patches']}" if row["patches"] else "",
            f"{metrics.fmt_duration(row['minutes'] * 60)} played",
        ]
        if x
    )
    st.markdown(
        f"""<div class="series-head">
              <div class="sh-team left {"win" if a_win else ""}" style="--c:{color_a}">{esc(row["team_a"])} {logo_html(row["team_a_id"], 56)}</div>
              <div class="sh-score">{row["score_a"]}<span>–</span>{row["score_b"]}</div>
              <div class="sh-team {"win" if b_win else ""}" style="--c:{color_b}">{logo_html(row["team_b_id"], 56)} {esc(row["team_b"])}</div>
            </div>
            <div class="sh-meta">{esc(meta)}</div>""",
        unsafe_allow_html=True,
    )


def team_banner(team: pd.Series, color: str) -> None:
    side_color = config.BLUE if team["side"] == "blue" else config.RED
    won = team["won"] == 1
    side = "Blue side" if team["side"] == "blue" else "Red side"
    st.markdown(
        f"""<div class="team-banner" style="--c:{color}">
              {logo_html(team["team_id"], 32)}<span class="tb-name">{esc(team["team"])}</span>
              <span class="tb-badge {"win" if won else "loss"}">{"VICTORY" if won else "DEFEAT"}</span>
              <span class="label-small" style="margin:0;color:{side_color};opacity:1">{side}</span>
              <span class="tb-stats">K/D/A <b>{metrics.fmt_int(team["kills"])}/{metrics.fmt_int(team["deaths"])}/{metrics.fmt_int(team["assists"])}</b>
              · Gold <b>{metrics.fmt_int(team["total_money_earned"])}</b>
              · Damage <b>{metrics.fmt_int(team["damage_dealt"])}</b>
              · Vision <b>{metrics.fmt_int(team["vision_score"])}</b></span>
            </div>""",
        unsafe_allow_html=True,
    )


def chips(rows: pd.DataFrame, kind: str, color: str) -> str:
    out = []
    for _, r in rows.iterrows():
        icon = assets.champion_icon(r["champion"])
        img = f'<img class="logo" src="{esc(icon)}" width="22" height="22" alt=""> ' if icon else ""
        out.append(
            f'<span class="chip {kind}" style="--c:{color}"><i>{int(r["action_no"])}</i>{img}{esc(r["champion"] or "?")}</span>'
        )
    return "".join(out) or '<span style="opacity:.5">–</span>'


def open_series(series_id: str) -> None:
    """Opens the Series page on the requested series."""
    st.session_state["series_id"] = series_id
    st.query_params["series"] = series_id
    st.switch_page("views/series.py")


def game_log(df: pd.DataFrame, columns: dict[str, str], key: str, config_: dict | None = None) -> None:
    """Clickable games table; the selected row offers to open its series. `df` must contain `series_id`."""
    if df.empty:
        st.caption("No games in this scope.")
        return
    table = df.reset_index(drop=True)
    event = st.dataframe(
        table[list(columns)].rename(columns=columns),
        hide_index=True,
        key=key,
        on_select="rerun",
        selection_mode="single-row",
        height=min(table_height(len(table)), 420),
        column_config=config_ or {},
    )
    if event.selection.rows:
        sid = table.loc[event.selection.rows[0], "series_id"]
        if st.button("Open series ➜", key=f"{key}_open"):
            open_series(sid)
    else:
        st.caption("Click a row to open its series.")
