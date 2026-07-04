"""
charts.py
----------
Plotly chart theme + reusable chart builders shared across dashboard pages,
so every chart in the platform looks like part of one cohesive product.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

FONT_FAMILY = "Inter, sans-serif"
MONO_FAMILY = "IBM Plex Mono, monospace"

PALETTE = ["#3A6EA5", "#6C63FF", "#1B998B", "#F2A007", "#D7263D", "#5C6784"]
SEVERITY_COLORS = {"Critical": "#D7263D", "High": "#F2A007", "Medium": "#3A6EA5", "Low": "#1B998B"}
STATUS_COLORS = {
    "Closed": "#1B998B", "Open": "#3A6EA5", "In Progress": "#6C63FF",
    "Pending Info": "#F2A007", "Escalated": "#D7263D",
}


def style_fig(fig: go.Figure, height: int = 360, show_legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        font=dict(family=FONT_FAMILY, color="#1C2541", size=12.5),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(l=10, r=10, t=36, b=10),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0, font=dict(size=11)) if show_legend else dict(),
        showlegend=show_legend,
        hoverlabel=dict(font_family=FONT_FAMILY, bgcolor="white", bordercolor="#E4E7EE"),
        title=dict(font=dict(size=14, color="#0B132B", family=FONT_FAMILY)),
    )
    fig.update_xaxes(showgrid=False, linecolor="#E4E7EE", tickfont=dict(size=11))
    fig.update_yaxes(showgrid=True, gridcolor="#EEF0F5", linecolor="#E4E7EE", tickfont=dict(size=11))
    return fig


def _hex_to_rgba(hex_color: str, alpha: float = 0.1) -> str:
    hex_color = hex_color.lstrip("#")
    r, g, b = int(hex_color[0:2], 16), int(hex_color[2:4], 16), int(hex_color[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def trend_line(df: pd.DataFrame, x: str, y, title: str = "", colors=None, area: bool = False) -> go.Figure:
    y_cols = y if isinstance(y, list) else [y]
    colors = colors or PALETTE
    fig = go.Figure()
    for i, col in enumerate(y_cols):
        c = colors[i % len(colors)]
        fig.add_trace(go.Scatter(
            x=df[x], y=df[col], mode="lines", name=col.replace("_", " ").title(),
            line=dict(width=2.4, color=c),
            fill="tozeroy" if area and len(y_cols) == 1 else None,
            fillcolor=_hex_to_rgba(c, 0.12) if area and len(y_cols) == 1 else None,
        ))
    fig.update_layout(title=title)
    return style_fig(fig, show_legend=len(y_cols) > 1)


def severity_bar(df: pd.DataFrame, x: str, color: str = "severity", title: str = "", orientation="v") -> go.Figure:
    fig = px.histogram(
        df, x=x if orientation == "v" else None, y=x if orientation == "h" else None,
        color=color, barmode="stack",
        color_discrete_map=SEVERITY_COLORS if color == "severity" else STATUS_COLORS,
        orientation=orientation,
    )
    fig.update_layout(title=title, bargap=0.25)
    fig.update_yaxes(title="Alerts" if orientation == "v" else "")
    return style_fig(fig)


def donut(df: pd.DataFrame, names: str, values: str, title: str = "", color_map=None) -> go.Figure:
    fig = px.pie(df, names=names, values=values, hole=0.62, color=names, color_discrete_map=color_map)
    fig.update_traces(textinfo="percent+label", textfont_size=11.5)
    fig.update_layout(title=title)
    return style_fig(fig, height=320)


def horizontal_rank_bar(df: pd.DataFrame, x: str, y: str, title: str = "", color: str = None, color_continuous_scale=None) -> go.Figure:
    fig = px.bar(
        df, x=x, y=y, orientation="h", title=title,
        color=color if color else x,
        color_continuous_scale=color_continuous_scale or ["#BFD3E8", "#3A6EA5", "#0B132B"],
    )
    fig.update_layout(yaxis=dict(categoryorder="total ascending"), coloraxis_showscale=False)
    return style_fig(fig, show_legend=False)


def gauge(value: float, title: str, max_value: float = 100, target: float | None = None,
          good_above: bool = True) -> go.Figure:
    color = "#1B998B" if (value >= (target or 80)) == good_above else "#D7263D"
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=value,
        number={"suffix": "%", "font": {"family": MONO_FAMILY, "size": 30, "color": "#0B132B"}},
        gauge={
            "axis": {"range": [0, max_value], "tickwidth": 1, "tickcolor": "#E4E7EE"},
            "bar": {"color": color, "thickness": 0.28},
            "bgcolor": "white",
            "borderwidth": 0,
            "steps": [
                {"range": [0, max_value * 0.6], "color": "#FBEAEC"},
                {"range": [max_value * 0.6, max_value * 0.85], "color": "#FDF3E0"},
                {"range": [max_value * 0.85, max_value], "color": "#E6F5F2"},
            ],
            "threshold": {"line": {"color": "#0B132B", "width": 2}, "thickness": 0.8, "value": target or 80},
        },
        title={"text": title, "font": {"size": 13, "family": FONT_FAMILY, "color": "#5C6784"}},
    ))
    fig.update_layout(height=230, margin=dict(l=20, r=20, t=40, b=10), paper_bgcolor="rgba(0,0,0,0)",
                       font=dict(family=FONT_FAMILY))
    return fig


def heatmap_calendar(df: pd.DataFrame, date_col: str, value_col: str, title: str = "") -> go.Figure:
    d = df.copy()
    d[date_col] = pd.to_datetime(d[date_col])
    d["week"] = d[date_col].dt.strftime("%Y-W%U")
    d["weekday"] = d[date_col].dt.day_name()
    weekday_order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    pivot = d.pivot_table(index="weekday", columns="week", values=value_col, aggfunc="sum").reindex(weekday_order)
    fig = px.imshow(pivot, color_continuous_scale=["#F7F8FA", "#F2A007", "#D7263D"], aspect="auto", title=title)
    fig.update_layout(coloraxis_showscale=True)
    return style_fig(fig, height=260, show_legend=False)
