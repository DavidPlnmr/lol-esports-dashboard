"""Series detail view: summary, scoreboards, draft and objectives for each game."""

from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from lolboard import assets, charts, colors, metrics, queries
from lolboard.columns import NUM
from lolboard.components import chips, series_header, table_height, team_banner
from lolboard.style import esc


def scoreboard(players: pd.DataFrame) -> None:
    d = pd.DataFrame(
        {
            "Role": players["role_txt"],
            "Player": players["player"],
            " ": players["champion"].map(assets.champion_icon),
            "Champion": players["champion"],
            "K": players["kills"],
            "D": players["deaths"],
            "A": players["assists"],
            "KDA": players["kda"],
            "KP %": players["kp"],
            "Gold": players["total_money_earned"],
            "Damage": players["damage_dealt"],
            "Damage %": players["dmg_share"],
            "Vision": players["vision_score"],
            "Wards killed": players["wards_destroyed"],
            "CS*": players["cs"],
            "Multi-kills": players["multikills"],
            "Final build": players["items"],
        }
    )
    if not d["Multi-kills"].astype(bool).any():
        d = d.drop(columns="Multi-kills")
    if players["role"].isna().all():
        d = d.drop(columns="Role")
    st.dataframe(
        d,
        hide_index=True,
        height=table_height(len(d)),
        column_config={
            "K": NUM(format="%d", width="small"),
            "D": NUM(format="%d", width="small"),
            "A": NUM(format="%d", width="small"),
            "KDA": NUM(format="%.2f", width="small"),
            "KP %": NUM(format="%.0f", width="small"),
            "Gold": NUM(format="%d"),
            "Damage": NUM(format="%d"),
            "Damage %": st.column_config.ProgressColumn("Damage %", min_value=0, max_value=50, format="%.0f"),
            "Vision": NUM(format="%d", width="small"),
            "Wards killed": NUM(format="%d", width="small"),
            "CS*": NUM(
                format="%d",
                width="small",
                help="Sum of units killed. Restrict it to minions and monsters with LOL_CS_REGEX (see Diagnostics).",
            ),
            " ": st.column_config.ImageColumn(width="small"),
            "Final build": st.column_config.TextColumn(width="medium"),
            "Multi-kills": st.column_config.TextColumn(width="small"),
        },
    )


def objectives(team_rows: pd.DataFrame) -> None:
    table = metrics.objectives_table(team_rows)
    if table.empty:
        st.caption("No objectives recorded for this game.")
    else:
        st.dataframe(table, hide_index=True, height=table_height(len(table)))
        st.caption("★ = objective taken first.")


def render_summary(row: pd.Series, sg: pd.DataFrame, tg: pd.DataFrame, pl: pd.DataFrame) -> None:
    rows, labels, diffs = [], [], []
    for _, g in sg.iterrows():
        t = tg[tg["game_id"] == g["game_id"]]
        blue, red = t[t["side"] == "blue"], t[t["side"] == "red"]
        bk = blue["kills"].iat[0] if len(blue) else np.nan
        rk = red["kills"].iat[0] if len(red) else np.nan
        bg = blue["total_money_earned"].iat[0] if len(blue) else np.nan
        rg = red["total_money_earned"].iat[0] if len(red) else np.nan
        rows.append(
            {
                "Game": int(g["game_no"]),
                "Blue": g["blue_team_name"],
                "Red": g["red_team_name"],
                "Winner": g["winner_team_name"],
                "Duration": metrics.fmt_duration(g["duration_s"]),
                "Kills (B–R)": f"{metrics.fmt_int(bk)} – {metrics.fmt_int(rk)}",
                "Gold (B–R)": f"{metrics.fmt_int(bg)} – {metrics.fmt_int(rg)}",
                "Patch": g["patch"],
            }
        )
        a_gold = t.loc[t["team_id"] == row["team_a_id"], "total_money_earned"]
        b_gold = t.loc[t["team_id"] != row["team_a_id"], "total_money_earned"]
        labels.append(f"Game {int(g['game_no'])}")
        diffs.append(float(a_gold.iat[0] - b_gold.iat[0]) if len(a_gold) and len(b_gold) else 0.0)

    left, right = st.columns([3, 2])
    with left:
        st.markdown("##### Games")
        games_df = pd.DataFrame(rows)
        st.dataframe(games_df, hide_index=True, height=table_height(len(games_df)))
    with right:
        st.markdown("##### Gold diff per game")
        st.plotly_chart(
            charts.gold_diff_chart(
                labels,
                diffs,
                str(row["team_a"]),
                str(row["team_b"]),
                *colors.distinct_colors([row["team_a_id"], row["team_b_id"]]),
            ),
            key="gold_diff",
            config={"displayModeBar": False},
        )

    st.markdown("##### Players in the series")
    s = metrics.player_summary(pl)
    if s.empty:
        st.info("No player stats for this series.")
        return
    d = pd.DataFrame(
        {
            "Team": s["team"],
            "Role": s["role_txt"],
            "Player": s["player"],
            "Games": s["games"],
            "K": s["kills"],
            "D": s["deaths"],
            "A": s["assists"],
            "KDA": s["kda"],
            "KP %": s["kp"],
            "Damage/min": s["dpm"],
            "Gold/min": s["gpm"],
            "Vision/min": s["vspm"],
            "CS/min*": s["cs_pm"],
            "Champions": s["champions"],
        }
    )
    st.dataframe(
        d,
        hide_index=True,
        height=table_height(len(d)),
        column_config={
            "Games": NUM(format="%d", width="small"),
            "K": NUM(format="%d", width="small"),
            "D": NUM(format="%d", width="small"),
            "A": NUM(format="%d", width="small"),
            "KDA": NUM(format="%.2f", width="small"),
            "KP %": NUM(format="%.0f", width="small"),
            "Damage/min": NUM(format="%.0f"),
            "Gold/min": NUM(format="%.0f"),
            "Vision/min": NUM(format="%.2f"),
            "CS/min*": NUM(format="%.1f"),
            "Champions": st.column_config.TextColumn(width="medium"),
        },
    )


def render_game(g: pd.Series, tg: pd.DataFrame, pl: pd.DataFrame, dr: pd.DataFrame) -> None:
    t = tg[tg["game_id"] == g["game_id"]]
    blue, red = t[t["side"] == "blue"], t[t["side"] == "red"]
    if blue.empty or red.empty:
        st.warning("Incomplete team stats for this game.")
        return
    blue, red = blue.iloc[0], red.iloc[0]
    blue_color, red_color = colors.distinct_colors([blue["team_id"], red["team_id"]])

    c = st.columns(5)
    c[0].metric("Winner", g["winner_team_name"] or "–")
    c[1].metric("Duration", metrics.fmt_duration(g["duration_s"]))
    c[2].metric("Patch", g["patch"] or "–")
    c[3].metric("Kills (B–R)", f"{metrics.fmt_int(blue['kills'])} – {metrics.fmt_int(red['kills'])}")
    gold_diff = blue["total_money_earned"] - red["total_money_earned"]
    c[4].metric("Gold diff (blue)", "–" if pd.isna(gold_diff) else f"{gold_diff:+,.0f}".replace(",", "\u202f"))

    st.plotly_chart(
        charts.team_share_chart(blue, red, blue_color, red_color),
        key=f"share_{g['game_id']}",
        config={"displayModeBar": False},
    )

    gp = pl[pl["game_id"] == g["game_id"]]
    for side_row, side_color in ((blue, blue_color), (red, red_color)):
        team_banner(side_row, side_color)
        scoreboard(gp[gp["team_id"] == side_row["team_id"]])

    st.markdown("##### Draft")
    gd = dr[dr["game_id"] == g["game_id"]]
    if gd.empty:
        st.caption("No draft recorded.")
    else:
        cols = st.columns(2)
        for col, side, team, color in ((cols[0], "blue", blue, blue_color), (cols[1], "red", red, red_color)):
            d = gd[gd["side"] == side]
            with col:
                st.markdown(
                    f'<div class="draft-title" style="color:{color}">{esc(team["team"])}</div>', unsafe_allow_html=True
                )
                st.markdown(
                    '<div class="label-small">Bans</div>' + chips(d[d["action"] == "ban"], "ban", color),
                    unsafe_allow_html=True,
                )
                st.markdown(
                    '<div class="label-small">Picks</div>' + chips(d[d["action"] == "pick"], "pick", color),
                    unsafe_allow_html=True,
                )
        st.caption("The number shows the order in the draft.")

    st.markdown("##### Objectives")
    objectives(t)


def render_series(row: pd.Series, games: pd.DataFrame) -> None:
    sid = row["series_id"]
    sg = games[games["series_id"] == sid].sort_values("game_no")
    tg, pl, dr = queries.series_teams(sid), queries.series_players(sid), queries.series_draft(sid)

    series_header(row)
    tabs = st.tabs(["Summary"] + [f"Game {int(n)}" for n in sg["game_no"]])
    with tabs[0]:
        render_summary(row, sg, tg, pl)
    for tab, (_, g) in zip(tabs[1:], sg.iterrows(), strict=True):
        with tab:
            render_game(g, tg, pl, dr)
