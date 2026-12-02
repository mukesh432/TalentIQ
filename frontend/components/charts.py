from typing import Any, Dict, List
import plotly.graph_objects as go
import streamlit as st
from frontend.styles.tokens import get_chart_palette


def _active_theme() -> str:
    return st.session_state.get("ui_theme", "dark")


def _plotly_template() -> str:
    return "plotly_dark" if _active_theme() == "dark" else "plotly_white"


def render_weekly_progress_chart(weekly_data: List[Dict[str, Any]]) -> None:
    if not weekly_data:
        st.info("Complete at least one interview to see your weekly progress trend.")
        return

    pal = get_chart_palette(_active_theme())
    weeks = [d["week_label"] for d in weekly_data]
    scores = [d["average_score"] for d in weekly_data]

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=weeks,
            y=scores,
            mode="lines+markers",
            line=dict(color=pal["primary"], width=3),
            marker=dict(size=8, color=pal["secondary"]),
            fill="tozeroy",
            fillcolor=pal["primary_fill"],
            name="Avg Score",
        )
    )
    fig.update_layout(
        title="Weekly Performance Trend",
        xaxis_title="Week",
        yaxis_title="Average Score (/100)",
        yaxis=dict(range=[0, 100], gridcolor=pal["grid"]),
        xaxis=dict(gridcolor=pal["grid"]),
        font=dict(color=pal["text"]),
        template=_plotly_template(),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=320,
        margin=dict(l=20, r=20, t=45, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_skill_radar_chart(analytics: Dict[str, Any]) -> None:
    pal = get_chart_palette(_active_theme())
    categories = ["Technical", "Communication", "Problem Solving", "HR / Behavioral"]
    values = [
        float(analytics.get("technical_performance", 0)),
        float(analytics.get("communication_performance", 0)),
        float(analytics.get("problem_solving_performance", 0)),
        float(analytics.get("hr_performance", 0)),
    ]
    categories_closed = categories + [categories[0]]
    values_closed = values + [values[0]]

    fig = go.Figure(
        data=[
            go.Scatterpolar(
                r=values_closed,
                theta=categories_closed,
                fill="toself",
                fillcolor=pal["primary_fill"],
                line=dict(color=pal["primary"], width=2.5),
                name="Current Competency",
            )
        ]
    )
    fig.update_layout(
        title="Competency Breakdown",
        polar=dict(
            bgcolor="rgba(0,0,0,0)",
            radialaxis=dict(visible=True, range=[0, 100], gridcolor=pal["grid"]),
            angularaxis=dict(gridcolor=pal["grid"]),
        ),
        font=dict(color=pal["text"]),
        template=_plotly_template(),
        paper_bgcolor="rgba(0,0,0,0)",
        height=320,
        margin=dict(l=30, r=30, t=45, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_comparison_bar_chart(recent_interviews: List[Dict[str, Any]]) -> None:
    if not recent_interviews:
        return

    pal = get_chart_palette(_active_theme())
    labels = [f"{r['job_role'][:14]} ({r['interview_type'][:4]})" for r in reversed(recent_interviews)]
    overall = [r["overall_score"] for r in reversed(recent_interviews)]
    tech = [r["technical_score"] for r in reversed(recent_interviews)]
    comm = [r["communication_score"] for r in reversed(recent_interviews)]

    fig = go.Figure(
        data=[
            go.Bar(name="Overall", x=labels, y=overall, marker_color=pal["primary"]),
            go.Bar(name="Technical", x=labels, y=tech, marker_color=pal["success"]),
            go.Bar(name="Communication", x=labels, y=comm, marker_color=pal["warning"]),
        ]
    )
    fig.update_layout(
        title="Recent Interview Score Comparison",
        barmode="group",
        yaxis=dict(range=[0, 100], title="Score (/100)", gridcolor=pal["grid"]),
        xaxis=dict(gridcolor=pal["grid"]),
        font=dict(color=pal["text"]),
        template=_plotly_template(),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=340,
        margin=dict(l=20, r=20, t=45, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)


def render_hr_vs_technical_chart(analytics: Dict[str, Any]) -> None:
    """Render a themed bar chart comparing HR/Behavioral vs Technical & Core dimensions."""
    pal = get_chart_palette(_active_theme())
    dims = ["Technical Knowledge", "HR / Behavioral", "Communication", "Problem Solving"]
    scores = [
        float(analytics.get("technical_performance", 0)),
        float(analytics.get("hr_performance", 0)),
        float(analytics.get("communication_performance", 0)),
        float(analytics.get("problem_solving_performance", 0)),
    ]
    if all(v == 0 for v in scores):
        st.info("Complete an interview to compare HR vs Technical performance.")
        return

    bar_colors = [pal["primary"], pal["accent"], pal["success"], pal["warning"]]
    fig = go.Figure(
        data=[
            go.Bar(
                x=dims,
                y=scores,
                marker_color=bar_colors,
                text=[f"{s:.1f}" for s in scores],
                textposition="auto",
            )
        ]
    )
    fig.update_layout(
        title="HR vs Technical & Core Competency",
        yaxis=dict(range=[0, 100], title="Score (/100)", gridcolor=pal["grid"]),
        xaxis=dict(gridcolor=pal["grid"]),
        font=dict(color=pal["text"]),
        template=_plotly_template(),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=320,
        margin=dict(l=20, r=20, t=45, b=20),
        showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)
