"""Global layout: stylesheet, page setup, database check, HTML helpers."""

from __future__ import annotations

import html

import streamlit as st

from lolboard import db, queries

CSS = """
<style>
.block-container { padding-top: 2.2rem; max-width: 1500px; }
[data-testid="stMetric"] {
  background: rgba(127,127,127,.08); border: 1px solid rgba(127,127,127,.18);
  padding: .65rem .9rem; border-radius: .7rem;
}
.series-head { display:flex; align-items:center; justify-content:center; gap:2rem; margin:.4rem 0 .1rem; }
.sh-team { flex:1; font-size:2rem; font-weight:700; color:var(--c); opacity:.55; }
.sh-team.left { text-align:right; }
.sh-team.win { opacity:1; }
.sh-score { font-size:2.6rem; font-weight:800; white-space:nowrap; }
.sh-score span { opacity:.4; margin:0 .45rem; }
.sh-meta { text-align:center; opacity:.65; font-size:.95rem; margin-bottom:1.1rem; }
.team-banner {
  display:flex; align-items:center; gap:1rem; padding:.55rem .9rem; margin:.9rem 0 .35rem;
  background: rgba(127,127,127,.08); border-radius:.6rem; border-left:6px solid var(--c);
}
.tb-name { font-weight:700; font-size:1.15rem; color:var(--c); }
.tb-badge { font-size:.72rem; font-weight:700; padding:.12rem .6rem; border-radius:1rem; letter-spacing:.04em; }
.tb-badge.win  { background: rgba(46,204,113,.18); color:#2ecc71; }
.tb-badge.loss { background: rgba(231,76,60,.15);  color:#e74c3c; }
.tb-stats { margin-left:auto; opacity:.85; font-size:.9rem; }
.draft-title { font-weight:700; font-size:1.05rem; margin:.2rem 0 .3rem; }
.chip { display:inline-block; padding:.15rem .65rem; margin:.15rem .3rem .15rem 0; border-radius:.9rem;
        font-size:.85rem; background: rgba(127,127,127,.14); border:1px solid transparent; }
.chip i { font-style:normal; opacity:.5; margin-right:.4rem; font-size:.75rem; }
.chip.ban { text-decoration: line-through; opacity:.6; }
.chip.pick { border-color: var(--c); }
.logo { object-fit:contain; vertical-align:middle; }
.label-small { opacity:.6; font-size:.8rem; text-transform:uppercase; letter-spacing:.06em; margin-top:.4rem; }
</style>
"""


@st.cache_data(ttl=15, show_spinner=False)
def _health() -> tuple[bool, str]:
    return db.healthcheck()


def setup(title: str) -> None:
    st.set_page_config(page_title=title, page_icon="🎮", layout="wide", initial_sidebar_state="expanded")
    st.markdown(CSS, unsafe_allow_html=True)
    ok, message = _health()
    if not ok:
        st.error("Database unavailable")
        st.markdown(message)
        st.stop()


def esc(value) -> str:
    """Escapes a value for insertion into HTML."""
    return html.escape("" if value is None else str(value))


def logo_html(team_id: str | None, size: int = 40) -> str:
    """<img> tag for the team logo (empty if unknown)."""
    url = queries.team_logo(team_id)
    return f'<img class="logo" src="{esc(url)}" width="{size}" height="{size}" alt="">' if url else ""
