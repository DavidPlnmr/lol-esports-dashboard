"""LoL Esports dashboard (series, teams, players, champions).

Run (from `src/`):  uv run streamlit run dashboard/app.py
"""

import streamlit as st

from lolboard import filters, queries, style

style.setup("LoL Esports")

games = queries.games()
if games.empty:
    st.info("The database is empty. Run `uv run grid-pipeline sync --tournament <name>` then refresh.")
    st.stop()

filters.render_sidebar(games)

pages = [
    st.Page("views/series.py", title="Series", icon="🎮", url_path="series", default=True),
    st.Page("views/teams.py", title="Teams", icon="🛡️", url_path="teams"),
    st.Page("views/players.py", title="Players", icon="👤", url_path="players"),
    st.Page("views/champions.py", title="Champions", icon="⚔️", url_path="champions"),
    st.Page("views/meta.py", title="Meta", icon="📈", url_path="meta"),
]
st.navigation(pages).run()
