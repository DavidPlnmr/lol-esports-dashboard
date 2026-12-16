"""Teams page: ranking, team profile (roster, champions, games) and comparison."""

import pandas as pd
import streamlit as st

from lolboard import assets, charts, colors, filters, metrics, queries
from lolboard.columns import DATETIME, NUM, PCT, icon
from lolboard.components import entity_banner, game_log, table_height

# Comparable metrics: column -> label (the radar ranks them as percentiles among all teams in scope).
COMPARE = {
    "winrate": "Win rate %",
    "kills": "Kills/game",
    "gold_diff": "Gold diff",
    "gpm": "Gold/min",
    "dragons": "Dragons",
    "barons": "Barons",
    "towers": "Towers",
    "first_blood": "First blood %",
}

scope = filters.current()
tg = scope.only(queries.team_games())
pl = scope.only(queries.player_games())
dr = scope.only(queries.drafts())
games = scope.games
all_series = metrics.series_table(games)
summary = metrics.team_summary(tg, all_series)

st.title("Teams")
if summary.empty:
    st.info("No team in this scope.")
    st.stop()

tab_rank, tab_team, tab_cmp = st.tabs(["Ranking", "Team profile", "Compare"])

# --- Classement ----------------------------------------------------------------------------------------
with tab_rank:
    q = st.text_input("Search for a team", placeholder="Team name…")
    view = summary[summary["team"].str.contains(q, case=False, na=False)] if q else summary
    table = pd.DataFrame(
        {
            "Logo": view["team_id"].map(queries.team_logo),
            "Team": view["team"],
            "Series": view["series_wins"].astype(str) + "–" + (view["series"] - view["series_wins"]).astype(str),
            "Games": view["games"],
            "W": view["wins"],
            "Win rate %": view["winrate"],
            "Blue side %": view["blue_wr"],
            "Red side %": view["red_wr"],
            "Duration (min)": view["minutes"],
            "Kills/game": view["kills"],
            "Gold diff": view["gold_diff"],
            "Dragons": view["dragons"],
            "Barons": view["barons"],
            "Towers": view["towers"],
            "First blood %": view["first_blood"],
            "First tower %": view["first_tower"],
            "Forward %": view["forward"],
        }
    )
    st.dataframe(
        table,
        hide_index=True,
        height=min(table_height(len(table)), 640),
        column_config={
            "Logo": icon(),
            "Games": NUM(format="%d", width="small"),
            "W": NUM(format="%d", width="small"),
            "Win rate %": st.column_config.ProgressColumn("Win rate %", min_value=0, max_value=100, format="%.0f%%"),
            "Blue side %": PCT(),
            "Red side %": PCT(),
            "First blood %": PCT(),
            "First tower %": PCT(),
            "Forward %": PCT(),
            "Duration (min)": NUM(format="%.1f"),
            "Kills/game": NUM(format="%.1f"),
            "Gold diff": NUM(format="%+,.0f"),
            "Dragons": NUM(format="%.1f"),
            "Barons": NUM(format="%.2f"),
            "Towers": NUM(format="%.1f"),
        },
    )
    st.caption("Per-game averages. “Gold diff” = team gold − opponent gold. Click a header to sort.")

# --- Team profile --------------------------------------------------------------------------------------
with tab_team:
    names = dict(zip(summary["team_id"], summary["team"], strict=True))
    team_id = st.selectbox("Team", list(names), format_func=names.get, key="team_pick")
    row = summary[summary["team_id"] == team_id].iloc[0]
    color = colors.distinct_colors([team_id])[0]
    entity_banner(team_id, row["team"], color)
    games_t = tg[tg["team_id"] == team_id]

    k = st.columns(5)
    k[0].metric("Series", f"{row['series_wins']}–{row['series'] - row['series_wins']}")
    k[1].metric("Games", f"{row['wins']:.0f}–{row['games'] - row['wins']:.0f}")
    k[2].metric("Win rate", f"{row['winrate']:.0f} %")
    k[3].metric("Blue / Red side", f"{row['blue_wr']:.0f} % / {row['red_wr']:.0f} %")
    k[4].metric("Average duration", metrics.fmt_duration(row["minutes"] * 60))

    st.markdown("##### Roster and stats")
    roster = metrics.player_summary(pl[pl["team_id"] == team_id])
    if roster.empty:
        st.caption("No players recorded.")
    else:
        roster = roster.sort_values("games", ascending=False)
        st.dataframe(
            pd.DataFrame(
                {
                    "Player": roster["player"],
                    "Games": roster["games"],
                    "Win rate %": roster["winrate"],
                    "KDA": roster["kda"],
                    "KP %": roster["kp"],
                    "Damage/min": roster["dpm"],
                    "Gold/min": roster["gpm"],
                    "CS/min": roster["cs_pm"],
                    "Champions": roster["champions"],
                }
            ),
            hide_index=True,
            height=table_height(len(roster)),
            column_config={
                "Games": NUM(format="%d", width="small"),
                "Win rate %": PCT(),
                "KDA": NUM(format="%.2f"),
                "KP %": PCT(),
                "Damage/min": NUM(format="%.0f"),
                "Gold/min": NUM(format="%.0f"),
                "CS/min": NUM(format="%.1f"),
            },
        )

    left, right = st.columns(2)
    with left:
        st.markdown("##### Champions played")
        champs = metrics.champion_stats(pl[pl["team_id"] == team_id], dr[dr["team_id"] == team_id], int(row["games"]))
        champs = champs[champs["picks"] > 0]
        st.dataframe(
            pd.DataFrame(
                {
                    "Icon": champs["champion"].map(assets.champion_icon),
                    "Champion": champs["champion"],
                    "Picks": champs["picks"],
                    "Win rate %": champs["winrate"],
                    "KDA": champs["kda"],
                }
            ),
            hide_index=True,
            height=300,
            column_config={
                "Icon": icon(),
                "Picks": NUM(format="%d", width="small"),
                "Win rate %": PCT(),
                "KDA": NUM(format="%.2f"),
            },
        )
    with right:
        st.markdown("##### Team bans")
        bans = dr[(dr["team_id"] == team_id) & (dr["action"] == "ban")]["champion"].value_counts()
        st.dataframe(bans.rename_axis("Champion").reset_index(name="Bans"), hide_index=True, height=300)

    st.markdown("##### Games played")
    log = games_t.sort_values("game_date", ascending=False).assign(
        result=lambda d: metrics.result_label(d["won"]),
        side_txt=lambda d: d["side"].map({"blue": "Blue", "red": "Red"}),
        score=lambda d: d["kills"].map(metrics.fmt_int) + " – " + d["opp_kills"].map(metrics.fmt_int),
        dur=lambda d: d["minutes"].map(lambda m: metrics.fmt_duration(m * 60)),
    )
    game_log(
        log,
        {
            "game_date": "Date",
            "competition": "Competition",
            "opponent": "Opponent",
            "side_txt": "Side",
            "result": "Result",
            "score": "Kills",
            "dur": "Duration",
            "patch": "Patch",
        },
        key="team_log",
        config_={"Date": DATETIME},
    )

# --- Comparaison ---------------------------------------------------------------------------------------
with tab_cmp:
    default = list(names)[:2]
    chosen = st.multiselect(
        "Teams to compare (2 to 6)",
        list(names),
        default=default,
        format_func=names.get,
        max_selections=6,
        key="team_cmp",
    )
    if len(chosen) < 2:
        st.info("Select at least two teams.")
    else:
        pct = metrics.percentile(summary.set_index("team"), list(COMPARE))
        labels = [names[t] for t in chosen]
        left, right = st.columns([1, 1])
        with left:
            st.markdown("##### Profile (percentile among teams in scope)")
            st.plotly_chart(
                charts.radar(pct, COMPARE, labels, colors=colors.distinct_colors(chosen)),
                key="team_radar",
                config={"displayModeBar": False},
            )
        with right:
            st.markdown("##### Numbers")
            sub = summary[summary["team_id"].isin(chosen)].set_index("team")[list(COMPARE)].rename(columns=COMPARE)
            st.dataframe(sub.loc[labels].T.round(2), height=table_height(len(COMPARE)))
        if len(chosen) == 2:
            a, b = chosen
            h2h = tg[(tg["team_id"] == a) & (tg["opp_id"] == b)].sort_values("game_date", ascending=False)
            st.markdown(
                f"##### Head-to-head: {names[a]} {int(h2h['won'].sum())} – {int((1 - h2h['won']).sum())} {names[b]}"
            )
            h2h = h2h.assign(result=lambda d: d["won"].map({1: f"{names[a]}", 0: f"{names[b]}"}))
            game_log(
                h2h,
                {"game_date": "Date", "competition": "Competition", "result": "Winner", "patch": "Patch"},
                key="h2h_log",
                config_={"Date": DATETIME},
            )
