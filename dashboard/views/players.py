"""Players page: ranking, player profile (champions, games, trend) and comparison."""

import pandas as pd
import streamlit as st

from lolboard import assets, charts, colors, filters, metrics, queries
from lolboard.columns import DATETIME, NUM, PCT, icon
from lolboard.components import entity_banner, game_log, table_height

COMPARE = {
    "kda": "KDA",
    "kp": "KP %",
    "dpm": "Damage/min",
    "gpm": "Gold/min",
    "cs_pm": "CS/min",
    "vspm": "Vision/min",
    "wards_pm": "Wards killed/min",
    "dmg_share": "Damage share %",
    "winrate": "Win rate %",
}
TREND = {
    "kda": "KDA",
    "dpm": "Damage/min",
    "gpm": "Gold/min",
    "cs_pm": "CS/min",
    "kp": "KP %",
    "vspm": "Vision/min",
    "wards_pm": "Wards killed/min",
}

scope = filters.current()
pl = scope.only(queries.player_games())

st.title("Players")
if pl.empty:
    st.info("No player in this scope.")
    st.stop()

summary = metrics.player_summary(pl)
has_role = summary["role"].notna().any()  # the role is not always provided by GRID

tab_rank, tab_player, tab_cmp = st.tabs(["Ranking", "Player profile", "Compare"])

# --- Classement ----------------------------------------------------------------------------------------
with tab_rank:
    c1, c2, c3 = st.columns([2, 3, 1])
    q = c1.text_input("Search for a player", placeholder="Handle…")
    team_filter = c2.multiselect("Team", sorted(summary["team"].dropna().unique()), placeholder="All")
    max_games = int(summary["games"].max())
    min_games = c3.number_input("Min. games", 1, max_games, min(3, max_games))

    view = summary[summary["games"] >= min_games]
    if q:
        view = view[view["player"].str.contains(q, case=False, na=False)]
    if team_filter:
        view = view[view["team"].isin(team_filter)]
    view = view.sort_values("kda", ascending=False)
    table = pd.DataFrame(
        {
            "Player": view["player"],
            "Team": view["team"],
            **({"Role": view["role_txt"]} if has_role else {}),
            "Games": view["games"],
            "Win rate %": view["winrate"],
            "K": view["kills"],
            "D": view["deaths"],
            "A": view["assists"],
            "KDA": view["kda"],
            "KP %": view["kp"],
            "Damage/min": view["dpm"],
            "Damage share %": view["dmg_share"],
            "Gold/min": view["gpm"],
            "CS/min": view["cs_pm"],
            "Vision/min": view["vspm"],
            "Wards killed/min": view["wards_pm"],
            "Forward %": view["forward"],
            "Champions": view["n_champions"],
        }
    )
    st.dataframe(
        table,
        hide_index=True,
        height=min(table_height(len(table)), 640),
        column_config={
            "Games": NUM(format="%d", width="small"),
            "Win rate %": PCT(),
            "K": NUM(format="%d", width="small"),
            "D": NUM(format="%d", width="small"),
            "A": NUM(format="%d", width="small"),
            "KDA": NUM(format="%.2f"),
            "KP %": PCT(),
            "Damage share %": PCT(),
            "Damage/min": NUM(format="%.0f"),
            "Gold/min": NUM(format="%.0f"),
            "CS/min": NUM(format="%.1f"),
            "Vision/min": NUM(format="%.2f"),
            "Wards killed/min": NUM(format="%.2f"),
            "Forward %": PCT(),
            "Champions": NUM(format="%d", width="small"),
        },
    )
    st.caption(f"{len(table)} players. KDA/KP/damage computed over all games in scope.")

# --- Fiche joueur --------------------------------------------------------------------------------------
with tab_player:
    options = summary.sort_values("player", key=lambda s: s.str.lower())
    labels = dict(zip(options["player_id"], options["player"] + "  ·  " + options["team"].fillna("?"), strict=True))
    player_id = st.selectbox("Player", list(labels), format_func=labels.get, key="player_pick")
    row = summary[summary["player_id"] == player_id].iloc[0]
    games_p = pl[pl["player_id"] == player_id].sort_values(["game_date", "game_id"])

    team_color = colors.distinct_colors([row["team_id"]])[0]
    entity_banner(row["team_id"], row["player"], team_color, subtitle=row["team"], size=48)
    k = st.columns(6)
    k[0].metric("Games", f"{row['wins']:.0f}–{row['games'] - row['wins']:.0f}")
    k[1].metric("KDA", f"{row['kda']:.2f}")
    k[2].metric("KP", f"{row['kp']:.0f} %")
    k[3].metric("Damage/min", metrics.fmt_int(row["dpm"]))
    k[4].metric("CS/min", "–" if pd.isna(row["cs_pm"]) else f"{row['cs_pm']:.1f}")
    k[5].metric("Wards killed/min", f"{row['wards_pm']:.2f}")

    left, right = st.columns([2, 3])
    with left:
        st.markdown("##### Champions")
        champs = metrics.player_summary(games_p, by="champion").sort_values("games", ascending=False)
        st.dataframe(
            pd.DataFrame(
                {
                    "Icon": champs["champion"].map(assets.champion_icon),
                    "Champion": champs["champion"],
                    "Games": champs["games"],
                    "Win rate %": champs["winrate"],
                    "KDA": champs["kda"],
                    "CS/min": champs["cs_pm"],
                }
            ),
            hide_index=True,
            height=min(table_height(len(champs)), 340),
            column_config={
                "Icon": icon(),
                "Games": NUM(format="%d", width="small"),
                "Win rate %": PCT(),
                "KDA": NUM(format="%.2f"),
                "CS/min": NUM(format="%.1f"),
            },
        )
    with right:
        st.markdown("##### Trend")
        metric = st.selectbox("Metric", list(TREND), format_func=TREND.get, key="trend_metric")
        series_df = games_p.assign(
            label=games_p["game_date"].dt.strftime("%d/%m %H:%M") + " vs " + games_p["opponent"].fillna("?")
        )
        st.plotly_chart(
            charts.trend(series_df, "label", metric, TREND[metric]),
            key="player_trend",
            config={"displayModeBar": False},
        )
        st.caption("Green = win, red = loss.")

    st.markdown("##### Games played")
    log = games_p.sort_values("game_date", ascending=False).assign(
        result=lambda d: metrics.result_label(d["won"]),
        icon=lambda d: d["champion"].map(assets.champion_icon),
        kda_txt=lambda d: (
            d["kills"].map(metrics.fmt_int)
            + "/"
            + d["deaths"].map(metrics.fmt_int)
            + "/"
            + d["assists"].map(metrics.fmt_int)
        ),
    )
    game_log(
        log,
        {
            "game_date": "Date",
            "competition": "Competition",
            "opponent": "Opponent",
            "icon": " ",
            "champion": "Champion",
            "kda_txt": "K/D/A",
            "kda": "KDA",
            "dpm": "Damage/min",
            "cs": "CS",
            "result": "Result",
            "patch": "Patch",
        },
        key="player_log",
        config_={
            "Date": DATETIME,
            " ": icon(),
            "KDA": NUM(format="%.2f"),
            "Damage/min": NUM(format="%.0f"),
            "CS": NUM(format="%d"),
        },
    )

# --- Comparaison ---------------------------------------------------------------------------------------
with tab_cmp:
    c1, c2 = st.columns([4, 1])
    chosen = c1.multiselect(
        "Players to compare (2 to 6)", list(labels), format_func=labels.get, max_selections=6, key="player_cmp"
    )
    ref_min = c2.number_input(
        "Reference: min. games",
        1,
        max_games,
        min(3, max_games),
        key="cmp_min",
        help="Percentiles are computed among players with at least this many games.",
    )
    if len(chosen) < 2:
        st.info("Select at least two players.")
    else:
        ref = summary[(summary["games"] >= ref_min) | summary["player_id"].isin(chosen)].set_index("player_id")
        pct = metrics.percentile(ref, list(COMPARE)).loc[chosen]
        pct.index = [labels[p] for p in chosen]
        left, right = st.columns(2)
        with left:
            st.markdown(f"##### Profile (percentile among {len(ref)} players)")
            st.plotly_chart(
                charts.radar(
                    pct, COMPARE, list(pct.index), colors=colors.distinct_colors(list(ref.loc[chosen, "team_id"]))
                ),
                key="player_radar",
                config={"displayModeBar": False},
            )
        with right:
            st.markdown("##### Numbers")
            nums = summary.set_index("player_id").loc[chosen, list(COMPARE)].rename(columns=COMPARE)
            nums.index = pct.index
            st.dataframe(nums.T.round(2), height=table_height(len(COMPARE)))
