"""Plotly charts reused by several pages."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from lolboard import metrics
from lolboard.style import esc

PALETTE = ["#7C6CF6", "#F2A33A", "#4C9BE8", "#E8574C", "#3DBE8B", "#C46FD6"]


def _base(fig: go.Figure, height: int) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        legend=dict(orientation="h", y=-0.1),
    )
    return fig


def radar(
    percentiles: pd.DataFrame,
    labels: dict[str, str],
    names: list[str],
    height: int = 420,
    colors: list[str] | None = None,
) -> go.Figure:
    """Percentile radar (0-100): one row of `percentiles` per compared entity, index = display name."""
    cats = [labels[c] for c in percentiles.columns]
    fig = go.Figure()
    for i, name in enumerate(names):
        vals = percentiles.loc[name].fillna(0).tolist()
        fig.add_trace(
            go.Scatterpolar(
                r=vals + vals[:1],
                theta=cats + cats[:1],
                name=name,
                fill="toself",
                opacity=0.55,
                line=dict(color=(colors or PALETTE)[i % len(colors or PALETTE)]),
                hovertemplate="%{theta}: %{r:.0f}th percentile<extra>" + name + "</extra>",
            )
        )
    fig.update_layout(
        polar=dict(
            radialaxis=dict(range=[0, 100], showticklabels=False, gridcolor="rgba(127,127,127,.3)"),
            bgcolor="rgba(0,0,0,0)",
        )
    )
    return _base(fig, height)


def trend(df: pd.DataFrame, x: str, y: str, label: str, won: str = "won", height: int = 300) -> go.Figure:
    """A metric's value game by game; green = win, red = loss, line = moving average."""
    colors = ["#3DBE8B" if w == 1 else "#E8574C" for w in df[won]]
    fig = go.Figure(
        go.Bar(
            x=list(range(1, len(df) + 1)),
            y=df[y],
            marker_color=colors,
            name=label,
            customdata=df[[x]],
            hovertemplate="%{customdata[0]} · %{y:.2f}<extra></extra>",
        )
    )
    fig.add_scatter(
        x=list(range(1, len(df) + 1)),
        y=df[y].rolling(5, min_periods=1).mean(),
        mode="lines",
        name="Moving average (5)",
        line=dict(color="#F2A33A", width=2),
    )
    fig.update_xaxes(title="Games played (chronological order)")
    fig.update_yaxes(title=label)
    return _base(fig, height)


def team_share_chart(blue: pd.Series, red: pd.Series, blue_color: str, red_color: str) -> go.Figure:
    items = [
        ("Kills", "kills"),
        ("Gold", "total_money_earned"),
        ("Damage", "damage_dealt"),
        ("Vision", "vision_score"),
        ("Structures", "structures_destroyed"),
    ]
    labels = [lbl for lbl, _ in items]
    bv = [0 if pd.isna(blue[c]) else float(blue[c]) for _, c in items]
    rv = [0 if pd.isna(red[c]) else float(red[c]) for _, c in items]
    share = [b / (b + r) * 100 if (b + r) else 50 for b, r in zip(bv, rv, strict=True)]
    fig = go.Figure()
    fig.add_bar(
        y=labels,
        x=share,
        orientation="h",
        marker_color=blue_color,
        name=str(blue["team"]),
        text=[metrics.fmt_int(v) for v in bv],
        textposition="inside",
        insidetextanchor="start",
        textfont=dict(color="white", size=14),
        hovertemplate="%{y} · " + esc(blue["team"]) + ": %{text}<extra></extra>",
    )
    fig.add_bar(
        y=labels,
        x=[100 - s for s in share],
        orientation="h",
        marker_color=red_color,
        name=str(red["team"]),
        text=[metrics.fmt_int(v) for v in rv],
        textposition="inside",
        insidetextanchor="end",
        textfont=dict(color="white", size=14),
        hovertemplate="%{y} · " + esc(red["team"]) + ": %{text}<extra></extra>",
    )
    fig.update_layout(barmode="stack", bargap=0.35)
    fig.update_xaxes(visible=False, range=[0, 100])
    fig.update_yaxes(autorange="reversed")
    return _base(fig, 250).update_layout(showlegend=False)


def gold_diff_chart(
    labels: list[str], diffs: list[float], team_a: str, team_b: str, color_a: str, color_b: str
) -> go.Figure:
    bar_colors = [color_a if d >= 0 else color_b for d in diffs]
    fig = go.Figure(
        go.Bar(
            x=labels,
            y=diffs,
            marker_color=bar_colors,
            hovertemplate="%{x}: %{y:+,.0f} gold<extra></extra>",
        )
    )
    fig.add_hline(y=0, line_width=1, line_color="rgba(127,127,127,.5)")
    fig.update_yaxes(title=f"Final gold diff · ↑ {team_a} / ↓ {team_b}", zeroline=False)
    return _base(fig, 280).update_layout(showlegend=False)
