from __future__ import annotations

import altair as alt
import pandas as pd


PITCH_COLOR = "#166534"
LINE_COLOR = "#F8FAFC"
HEATMAP_SCHEME = "yellowgreenblue"


def build_pitch_heatmap(
    events_df: pd.DataFrame,
    title: str,
    x_col: str = "x",
    y_col: str = "y",
    width: int = 760,
    height: int = 480,
) -> alt.Chart:
    points = events_df[[x_col, y_col]].dropna().copy()
    if points.empty:
        return _empty_pitch_chart(title)

    points["x_bin"] = (points[x_col] // 5) * 5
    points["y_bin"] = (points[y_col] // 5) * 5
    heatmap_df = (
        points.groupby(["x_bin", "y_bin"], as_index=False)
        .size()
        .rename(columns={"size": "events"})
    )
    heatmap_df["x2"] = heatmap_df["x_bin"] + 5
    heatmap_df["y2"] = heatmap_df["y_bin"] + 5

    heatmap = (
        alt.Chart(heatmap_df)
        .mark_rect(opacity=0.82)
        .encode(
            x=alt.X("x_bin:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            x2="x2:Q",
            y=alt.Y("y_bin:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
            y2="y2:Q",
            color=alt.Color(
                "events:Q",
                title="Acciones",
                scale=alt.Scale(scheme=HEATMAP_SCHEME),
            ),
            tooltip=[
                alt.Tooltip("x_bin:Q", title="X"),
                alt.Tooltip("y_bin:Q", title="Y"),
                alt.Tooltip("events:Q", title="Acciones"),
            ],
        )
    )
    return _compose_pitch(heatmap, title, width=width, height=height)


def build_pass_map(
    passes_df: pd.DataFrame,
    title: str,
    width: int = 760,
    height: int = 480,
) -> alt.Chart:
    passes = passes_df[["x", "y", "end_x", "end_y", "player_name", "outcome"]].dropna().copy()
    if passes.empty:
        return _empty_pitch_chart(title)

    lines = (
        alt.Chart(passes)
        .mark_rule(opacity=0.38, strokeWidth=1.6)
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            y=alt.Y("y:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
            x2="end_x:Q",
            y2="end_y:Q",
            color=alt.Color(
                "outcome:N",
                title="Resultado",
                scale=alt.Scale(
                    domain=["Successful", "Unsuccessful"],
                    range=["#93C5FD", "#FCA5A5"],
                ),
            ),
            tooltip=[
                alt.Tooltip("player_name:N", title="Jugador"),
                alt.Tooltip("outcome:N", title="Resultado"),
                alt.Tooltip("x:Q", title="X inicio", format=".1f"),
                alt.Tooltip("y:Q", title="Y inicio", format=".1f"),
                alt.Tooltip("end_x:Q", title="X final", format=".1f"),
                alt.Tooltip("end_y:Q", title="Y final", format=".1f"),
            ],
        )
    )

    starts = (
        alt.Chart(passes)
        .mark_circle(size=26, color="#E2E8F0", opacity=0.65)
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            y=alt.Y("y:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
        )
    )

    return _compose_pitch(lines + starts, title, width=width, height=height)


def _compose_pitch(overlay: alt.Chart, title: str, width: int = 760, height: int = 480) -> alt.Chart:
    pitch = _pitch_background()
    chart = (
        alt.layer(pitch, overlay, _pitch_lines())
        .properties(title=title, width=width, height=height)
        .configure_view(stroke=None)
        .configure_title(
            anchor="start",
            color="#E5E7EB",
            fontSize=18,
            fontWeight=700,
        )
        .configure_legend(
            labelColor="#E5E7EB",
            titleColor="#E5E7EB",
        )
    )
    return chart


def _empty_pitch_chart(title: str) -> alt.Chart:
    message_df = pd.DataFrame([{"x": 50, "y": 50, "label": "No hay coordenadas disponibles"}])
    message = (
        alt.Chart(message_df)
        .mark_text(color="#E5E7EB", fontSize=18, fontWeight=600)
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            y=alt.Y("y:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
            text="label:N",
        )
    )
    return _compose_pitch(message, title)


def _pitch_background() -> alt.Chart:
    field_df = pd.DataFrame([{"x": 0, "x2": 100, "y": 0, "y2": 100}])
    return (
        alt.Chart(field_df)
        .mark_rect(color=PITCH_COLOR)
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            x2="x2:Q",
            y=alt.Y("y:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
            y2="y2:Q",
        )
    )


def _pitch_lines() -> alt.LayerChart:
    rects = pd.DataFrame(
        [
            {"x": 0, "x2": 100, "y": 0, "y2": 100},
            {"x": 0, "x2": 16.5, "y": 21.1, "y2": 78.9},
            {"x": 83.5, "x2": 100, "y": 21.1, "y2": 78.9},
            {"x": 0, "x2": 5.5, "y": 36.8, "y2": 63.2},
            {"x": 94.5, "x2": 100, "y": 36.8, "y2": 63.2},
        ]
    )
    rect_layer = (
        alt.Chart(rects)
        .mark_rect(fillOpacity=0, stroke=LINE_COLOR, strokeWidth=2)
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            x2="x2:Q",
            y=alt.Y("y:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
            y2="y2:Q",
        )
    )

    midline_df = pd.DataFrame([{"x": 50}])
    midline = (
        alt.Chart(midline_df)
        .mark_rule(color=LINE_COLOR, strokeWidth=2)
        .encode(x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None))
    )

    center_df = pd.DataFrame([{"x": 50, "y": 50, "size": 6200}])
    center_circle = (
        alt.Chart(center_df)
        .mark_circle(
            filled=False,
            stroke=LINE_COLOR,
            strokeWidth=2,
        )
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            y=alt.Y("y:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
            size=alt.Size("size:Q", legend=None),
        )
    )

    spots_df = pd.DataFrame(
        [
            {"x": 11, "y": 50, "size": 90},
            {"x": 50, "y": 50, "size": 90},
            {"x": 89, "y": 50, "size": 90},
        ]
    )
    spots = (
        alt.Chart(spots_df)
        .mark_circle(color=LINE_COLOR)
        .encode(
            x=alt.X("x:Q", scale=alt.Scale(domain=[0, 100]), axis=None),
            y=alt.Y("y:Q", scale=alt.Scale(domain=[100, 0]), axis=None),
            size=alt.Size("size:Q", legend=None),
        )
    )

    return rect_layer + midline + center_circle + spots
