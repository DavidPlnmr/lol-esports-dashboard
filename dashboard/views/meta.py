"""Meta page: how the game evolves across patches (champions, side, duration, objectives) and game records."""

import pandas as pd
import streamlit as st

from lolboard import assets, charts, filters, metrics, queries
from lolboard.columns import DATETIME, NUM, PCT, icon
from lolboard.components import game_log, table_height

MEASURES = {"presence": "Presence %", "pick_rate": "Pick %", "ban_rate": "Ban %", "winrate": "Win rate %"}
OBJECTIVES = ["dragons", "barons", "heralds", "grubs", "towers"]
RANKINGS = {
    "Longest": ("minutes", False),
    "Shortest": ("minutes", True),
    "Most kills": ("total_kills", False),
    "Biggest gold gap": ("gold_gap", False),
}
NO_BAR = {"displayModeBar": False}

scope = filters.current()
games = scope.games
tg = scope.only(queries.team_games())
pl = scope.only(queries.player_games())
dr = scope.only(queries.drafts())

st.title("Meta")

summary = metrics.patch_summary(tg)
if summary.empty:
    st.info("No games in this scope.")
    st.stop()

max_per_patch = int(summary["games"].max())
min_games = st.number_input(
    "Min. games per patch",
    1,
    max_per_patch,
    min(10, max_per_patch),
    help="Patches with fewer games are hidden: their averages are too noisy to read.",
)
summary = summary[summary["games"] >= min_games].reset_index(drop=True)
patches = summary["patch"].tolist()
if not patches:
    st.info("No patch has enough games. Lower the minimum.")
    st.stop()

tab_patch, tab_champs, tab_obj, tab_games = st.tabs(["Patches", "Champions", "Objectives", "Games"])

# --- Patches --------------------------------------------------------------------------------------------
with tab_patch:
    st.dataframe(
        pd.DataFrame(
            {
                "Patch": summary["patch"],
                "Games": summary["games"],
                "Duration (min)": summary["minutes"],
                "Blue side win %": summary["blue_wr"],
                "Kills/game": summary["kills"],
                "Kills/min": summary["kills_pm"],
                "Dragons/game": summary["dragons"],
                "Barons/game": summary["barons"],
                "Towers/game": summary["towers"],
            }
        ),
        hide_index=True,
        height=min(table_height(len(summary)), 420),
        column_config={
            "Games": NUM(format="%d", width="small"),
            "Duration (min)": NUM(format="%.1f"),
            "Blue side win %": PCT(),
            "Kills/game": NUM(format="%.1f"),
            "Kills/min": NUM(format="%.2f"),
            "Dragons/game": NUM(format="%.2f"),
            "Barons/game": NUM(format="%.2f"),
            "Towers/game": NUM(format="%.1f"),
        },
    )
    st.caption("Totals for both teams in each game. Durations outside 10-90 minutes are treated as data errors.")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("##### Game duration (min)")
        fig = charts.line_by_patch(summary, "minutes", "Duration (min)", patches)
        st.plotly_chart(fig, key="meta_dur", config=NO_BAR)
    with c2:
        st.markdown("##### Blue side win rate (%)")
        fig = charts.line_by_patch(summary, "blue_wr", "Blue side win %", patches, hline=50)
        st.plotly_chart(fig, key="meta_side", config=NO_BAR)
    with c3:
        st.markdown("##### Kills per minute")
        fig = charts.line_by_patch(summary, "kills_pm", "Kills/min", patches)
        st.plotly_chart(fig, key="meta_kpm", config=NO_BAR)

# --- Champions ------------------------------------------------------------------------------------------
with tab_champs:
    stats = metrics.champion_patch_stats(pl, dr, games)
    stats = stats[stats["patch"].isin(patches)]
    patch = st.selectbox("Patch", patches[::-1], key="meta_patch")
    idx = patches.index(patch)
    table = metrics.presence_change(stats, patch, patches[idx - 1] if idx > 0 else None)
    st.dataframe(
        pd.DataFrame(
            {
                " ": table["champion"].map(assets.champion_icon),
                "Champion": table["champion"],
                "Presence %": table["presence"],
                "Change (pts)": table["delta"],
                "Picks": table["picks"],
                "Bans": table["bans"],
                "Pick %": table["pick_rate"],
                "Ban %": table["ban_rate"],
                "Win rate %": table["winrate"],
            }
        ),
        hide_index=True,
        height=min(table_height(len(table)), 520),
        column_config={
            " ": icon(),
            "Presence %": st.column_config.ProgressColumn("Presence %", min_value=0, max_value=100, format="%.0f%%"),
            "Change (pts)": NUM(format="%+.1f", help="Presence change versus the previous patch shown."),
            "Picks": NUM(format="%d", width="small"),
            "Bans": NUM(format="%d", width="small"),
            "Pick %": PCT(),
            "Ban %": PCT(),
            "Win rate %": PCT(),
        },
    )
    st.caption("Presence = (picks + bans) / games in the patch. Win rates on few picks are unreliable.")

    st.markdown("##### Champion trends")
    c1, c2 = st.columns([4, 1])
    chosen = c1.multiselect(
        "Champions",
        sorted(stats["champion"].unique()),
        default=table["champion"].head(5).tolist(),
        max_selections=6,
        key="meta_champs",
    )
    measure = c2.selectbox("Measure", list(MEASURES), format_func=MEASURES.get, key="meta_measure")
    if chosen:
        shown = stats[stats["champion"].isin(chosen)]
        fig = charts.line_by_patch(shown, measure, MEASURES[measure], patches, color="champion")
        st.plotly_chart(fig, key="meta_trend", config=NO_BAR)

# --- Objectives -----------------------------------------------------------------------------------------
with tab_obj:
    impact = metrics.objective_impact(tg[tg["patch"].isin(patches)])
    left, right = st.columns([2, 3])
    with left:
        st.markdown("##### Does it win games?")
        st.dataframe(
            pd.DataFrame(
                {
                    "Milestone": impact["milestone"],
                    "Teams": impact["games"],
                    "Win rate %": impact["winrate"],
                    "Otherwise %": impact["winrate_otherwise"],
                }
            ),
            hide_index=True,
            height=table_height(len(impact)),
            column_config={"Teams": NUM(format="%d", width="small"), "Win rate %": PCT(), "Otherwise %": PCT()},
        )
        st.caption("Win rate of a team that achieves the milestone, and of a team that does not.")
    with right:
        st.plotly_chart(charts.winrate_bars(impact), key="meta_impact", config=NO_BAR)
    st.markdown("##### Objectives per game by patch")
    objective = st.selectbox("Objective", OBJECTIVES, key="meta_objective", format_func=str.capitalize)
    fig = charts.line_by_patch(summary, objective, f"{objective.capitalize()} per game", patches)
    st.plotly_chart(fig, key="meta_obj_trend", config=NO_BAR)

# --- Games ----------------------------------------------------------------------------------------------
with tab_games:
    table = metrics.game_table(games[games["patch"].isin(patches)], tg)
    left, right = st.columns([3, 2])
    with left:
        st.markdown("##### Game duration distribution")
        st.plotly_chart(charts.histogram(table["minutes"], "Duration (min)", 2), key="meta_hist", config=NO_BAR)
    with right:
        rank = st.selectbox("Rank games by", list(RANKINGS), key="meta_rank")
        st.caption("Top 15. Click a row to open its series.")
    column, ascending = RANKINGS[rank]
    top = table.dropna(subset=[column]).sort_values(column, ascending=ascending).head(15)
    game_log(
        top,
        {
            "game_date": "Date",
            "competition": "Competition",
            "matchup": "Match",
            "winner_team_name": "Winner",
            "minutes": "Duration (min)",
            "total_kills": "Kills",
            "gold_gap": "Gold gap",
            "patch": "Patch",
        },
        key="meta_games",
        config_={
            "Date": DATETIME,
            "Duration (min)": NUM(format="%.1f"),
            "Kills": NUM(format="%d"),
            "Gold gap": NUM(format="%d"),
        },
    )
