"""Champions page: picks, bans, presence and win rate; per-champion detail."""

import pandas as pd
import streamlit as st

from lolboard import assets, filters, metrics, queries
from lolboard.columns import DATETIME, NUM, PCT, icon
from lolboard.components import game_log, table_height

scope = filters.current()
pl = scope.only(queries.player_games())
dr = scope.only(queries.drafts())
total = len(scope.games)

st.title("Champions")
stats = metrics.champion_stats(pl, dr, total)
if stats.empty:
    st.info("No champion data in this scope.")
    st.stop()

q = st.text_input("Search for a champion", placeholder="Name…")
view = stats[stats["champion"].str.contains(q, case=False, na=False)] if q else stats
st.dataframe(
    pd.DataFrame(
        {
            "Icon": view["champion"].map(assets.champion_icon),
            "Champion": view["champion"],
            "Presence %": view["presence"],
            "Picks": view["picks"],
            "Bans": view["bans"],
            "Pick %": view["pick_rate"],
            "Ban %": view["ban_rate"],
            "Win rate %": view["winrate"],
            "KDA": view["kda"],
            "Players": view["players"],
        }
    ),
    hide_index=True,
    height=min(table_height(len(view)), 520),
    column_config={
        "Icon": icon(),
        "Presence %": st.column_config.ProgressColumn("Presence %", min_value=0, max_value=100, format="%.0f%%"),
        "Picks": NUM(format="%d", width="small"),
        "Bans": NUM(format="%d", width="small"),
        "Pick %": PCT(),
        "Ban %": PCT(),
        "Win rate %": PCT(),
        "KDA": NUM(format="%.2f"),
        "Players": NUM(format="%d", width="small"),
    },
)
st.caption(
    f"Over {total} games. Presence = (picks + bans) / games. Win rate % over games where the champion was played."
)

st.divider()
st.markdown("##### Champion detail")
picked = stats[stats["picks"] > 0]["champion"].tolist()
champ = st.selectbox("Champion", picked, key="champ_pick")
if champ:
    played = pl[pl["champion"] == champ]
    by_player = metrics.player_summary(played).sort_values("games", ascending=False)
    st.dataframe(
        pd.DataFrame(
            {
                "Player": by_player["player"],
                "Team": by_player["team"],
                "Games": by_player["games"],
                "Win rate %": by_player["winrate"],
                "KDA": by_player["kda"],
                "Damage/min": by_player["dpm"],
            }
        ),
        hide_index=True,
        height=min(table_height(len(by_player)), 320),
        column_config={
            "Games": NUM(format="%d", width="small"),
            "Win rate %": PCT(),
            "KDA": NUM(format="%.2f"),
            "Damage/min": NUM(format="%.0f"),
        },
    )
    log = played.sort_values("game_date", ascending=False).assign(result=lambda d: metrics.result_label(d["won"]))
    game_log(
        log,
        {
            "game_date": "Date",
            "player": "Player",
            "team": "Team",
            "opponent": "Opponent",
            "result": "Result",
            "patch": "Patch",
        },
        key="champ_log",
        config_={"Date": DATETIME},
    )
