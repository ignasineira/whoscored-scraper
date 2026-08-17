from __future__ import annotations

import html
import sys
from pathlib import Path

import pandas as pd
import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dashboard_charts import build_pass_map, build_pitch_heatmap
from src.dashboard_data import load_match_dashboard_payload, load_match_options


DB_PATH = PROJECT_ROOT / "data" / "whoscored.sqlite"
HOME_COLOR = "#F97316"
AWAY_COLOR = "#38BDF8"

STAT_LABELS = {
    "Shots": "Tiros",
    "Shots On Target": "Tiros a puerta",
    "Passes": "Pases",
    "Accurate Passes": "Pases precisos",
    "Dribbles": "Regates",
    "Tackles": "Entradas",
    "Interceptions": "Intercepciones",
    "Clearances": "Despejes",
    "Aerials": "Duelos aereos",
    "Aerials Won": "Duelos ganados",
    "Fouls": "Faltas",
    "Corners": "Corners",
}


st.markdown(
    """
    <style>
    .mc-wrap {
        border: 1px solid rgba(148, 163, 184, 0.16);
        background:
            radial-gradient(circle at top left, rgba(249, 115, 22, 0.08), transparent 28%),
            radial-gradient(circle at top right, rgba(56, 189, 248, 0.08), transparent 28%),
            linear-gradient(180deg, rgba(18, 18, 18, 0.98), rgba(26, 26, 26, 0.98));
        border-radius: 12px;
        overflow: hidden;
        margin-bottom: 1rem;
        box-shadow: 0 16px 42px rgba(2, 6, 23, 0.28);
    }
    .mc-head {
        display: grid;
        grid-template-columns: 1fr auto 1fr;
        gap: 16px;
        align-items: center;
        padding: 20px 24px 18px 24px;
        border-bottom: 1px solid rgba(148, 163, 184, 0.14);
    }
    .mc-team {
        display: flex;
        flex-direction: column;
        gap: 4px;
    }
    .mc-team.away {
        text-align: right;
    }
    .mc-team-name-home,
    .mc-team-name-away {
        font-size: 2.05rem;
        font-weight: 700;
        line-height: 1;
        letter-spacing: -0.02em;
    }
    .mc-team-name-home {
        color: #fb923c;
    }
    .mc-team-name-away {
        color: #38bdf8;
    }
    .mc-meta {
        color: #cbd5e1;
        font-size: 0.95rem;
    }
    .mc-score {
        text-align: center;
        min-width: 220px;
    }
    .mc-score-main {
        font-size: 2.9rem;
        font-weight: 700;
        color: #f8fafc;
        line-height: 1;
        letter-spacing: -0.04em;
    }
    .mc-score-sub {
        color: #cbd5e1;
        font-size: 0.92rem;
        margin-top: 6px;
    }
    .mc-strip {
        display: flex;
        gap: 10px;
        padding: 14px 24px 20px 24px;
        flex-wrap: wrap;
    }
    .mc-chip {
        padding: 8px 12px;
        border-radius: 999px;
        background: rgba(38, 38, 38, 0.95);
        border: 1px solid rgba(148, 163, 184, 0.16);
        color: #e2e8f0;
        font-size: 0.88rem;
    }
    .mc-panel {
        border: 1px solid rgba(148, 163, 184, 0.16);
        border-radius: 12px;
        background: linear-gradient(180deg, rgba(20, 20, 20, 0.98), rgba(28, 28, 28, 0.98));
        padding: 12px 12px 8px 12px;
        min-height: 580px;
    }
    .mc-panel-head {
        display: flex;
        justify-content: space-between;
        align-items: baseline;
        gap: 8px;
        padding-bottom: 8px;
        border-bottom: 1px solid rgba(148, 163, 184, 0.12);
        margin-bottom: 10px;
    }
    .mc-panel-title {
        color: #f8fafc;
        font-size: 1rem;
        font-weight: 700;
    }
    .mc-panel-total {
        color: #cbd5e1;
        font-size: 0.88rem;
    }
    .mc-list {
        display: flex;
        flex-direction: column;
        gap: 4px;
        margin-top: 10px;
    }
    .mc-row {
        display: grid;
        grid-template-columns: 12px 28px minmax(0, 1fr) auto;
        align-items: center;
        gap: 8px;
        border-radius: 8px;
        padding: 6px 8px;
        background: rgba(255, 255, 255, 0.01);
        border: 1px solid transparent;
    }
    .mc-row.active {
        border-color: rgba(255, 255, 255, 0.16);
        background: rgba(255, 255, 255, 0.05);
    }
    .mc-dot {
        width: 8px;
        height: 8px;
        border-radius: 999px;
        box-shadow: 0 0 0 2px rgba(2, 6, 23, 0.95);
    }
    .mc-shirt {
        color: #e2e8f0;
        font-size: 0.85rem;
        font-weight: 600;
        text-align: center;
    }
    .mc-player-main {
        display: flex;
        flex-direction: column;
        min-width: 0;
    }
    .mc-player-name {
        color: #f8fafc;
        font-size: 0.91rem;
        font-weight: 600;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .mc-player-meta {
        color: #94a3b8;
        font-size: 0.76rem;
    }
    .mc-player-value {
        color: #f8fafc;
        font-size: 0.92rem;
        font-weight: 700;
    }
    .mc-player-mom {
        color: #fde047;
        font-size: 0.74rem;
        margin-left: 4px;
    }
    .mc-empty {
        color: #94a3b8;
        font-size: 0.9rem;
        padding: 12px 4px;
    }
    .mc-stat-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 12px;
        margin-top: 16px;
    }
    .mc-stat-card {
        border: 1px solid rgba(148, 163, 184, 0.16);
        border-radius: 10px;
        background: rgba(38, 38, 38, 0.94);
        padding: 12px;
        min-height: 86px;
    }
    .mc-stat-label {
        color: #cbd5e1;
        font-size: 0.82rem;
        margin-bottom: 10px;
    }
    .mc-stat-values {
        display: flex;
        justify-content: space-between;
        gap: 8px;
        align-items: center;
    }
    .mc-stat-home,
    .mc-stat-away {
        font-size: 1.25rem;
        font-weight: 700;
    }
    .mc-stat-home {
        color: #fb923c;
    }
    .mc-stat-away {
        color: #38bdf8;
    }
    .mc-divider {
        color: #64748b;
        font-size: 1rem;
    }
    @media (max-width: 1100px) {
        .mc-head {
            grid-template-columns: 1fr;
            text-align: center;
        }
        .mc-team.away {
            text-align: center;
        }
        .mc-stat-grid {
            grid-template-columns: repeat(2, minmax(0, 1fr));
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def player_options(df: pd.DataFrame) -> list[str]:
    if df.empty:
        return ["Todos"]
    return ["Todos"] + df["name"].dropna().tolist()


def filter_team_events(
    events_df: pd.DataFrame,
    team_name: str,
    player_name: str,
    action_name: str,
) -> pd.DataFrame:
    filtered = events_df.copy()
    filtered = filtered[filtered["team_name"] == team_name]
    if player_name != "Todos":
        filtered = filtered[filtered["player_name"] == player_name]
    if action_name != "Todas":
        filtered = filtered[filtered["action_type"] == action_name]
    return filtered


def render_player_panel(
    title: str,
    color: str,
    activity_df: pd.DataFrame,
    total_value: float,
    metric_label: str,
    metric_column: str,
    selection_key: str,
) -> str:
    selected_player = st.selectbox(
        title,
        options=player_options(activity_df),
        key=selection_key,
        label_visibility="collapsed",
    )
    rows_html = build_player_rows_html(
        activity_df=activity_df,
        color=color,
        metric_column=metric_column,
        selected_player=selected_player,
    )
    panel_html = (
        '<div class="mc-panel">'
        '<div class="mc-panel-head">'
        f'<div class="mc-panel-title">{html.escape(title)}</div>'
        f'<div class="mc-panel-total">{html.escape(metric_label)}: {int(total_value):,}</div>'
        "</div>"
        f"{rows_html}"
        "</div>"
    )
    st.markdown(panel_html, unsafe_allow_html=True)
    return selected_player


def build_player_rows_html(
    activity_df: pd.DataFrame,
    color: str,
    metric_column: str,
    selected_player: str,
) -> str:
    if activity_df.empty:
        return '<div class="mc-empty">No hay jugadores disponibles.</div>'

    rows: list[str] = ['<div class="mc-list">']
    for _, row in activity_df.head(18).iterrows():
        shirt_no = row.get("shirt_no")
        shirt_label = str(int(shirt_no)) if pd.notna(shirt_no) else "-"
        name = html.escape(str(row.get("name") or "Sin nombre"))
        position = html.escape(str(row.get("position") or ""))
        role = "Titular" if row.get("role") == "XI" else "Suplente"
        value = row.get(metric_column, 0) or 0
        row_class = "mc-row active" if selected_player == row.get("name") else "mc-row"
        mom_tag = '<span class="mc-player-mom">MVP</span>' if row.get("man_of_the_match") else ""
        rows.append(
            f'<div class="{row_class}">'
            f'<div class="mc-dot" style="background:{color};"></div>'
            f'<div class="mc-shirt">{shirt_label}</div>'
            '<div class="mc-player-main">'
            f'<div class="mc-player-name">{name}{mom_tag}</div>'
            f'<div class="mc-player-meta">{position} · {role}</div>'
            "</div>"
            f'<div class="mc-player-value">{int(value):,}</div>'
            "</div>"
        )
    rows.append("</div>")
    return "".join(rows)


def render_stat_tiles(stats_df: pd.DataFrame) -> None:
    stat_names = [
        "Shots",
        "Shots On Target",
        "Passes",
        "Accurate Passes",
        "Dribbles",
        "Tackles",
        "Interceptions",
        "Clearances",
        "Aerials",
        "Aerials Won",
        "Fouls",
        "Corners",
    ]
    stats_lookup = stats_df.set_index("stat").to_dict("index")
    cards: list[str] = ['<div class="mc-stat-grid">']
    for stat_name in stat_names:
        values = stats_lookup.get(stat_name, {"home": 0.0, "away": 0.0})
        label = STAT_LABELS.get(stat_name, stat_name)
        cards.append(
            f"""
            <div class="mc-stat-card">
                <div class="mc-stat-label">{html.escape(label)}</div>
                <div class="mc-stat-values">
                    <span class="mc-stat-home">{int(values["home"]):,}</span>
                    <span class="mc-divider">|</span>
                    <span class="mc-stat-away">{int(values["away"]):,}</span>
                </div>
            </div>
            """
        )
    cards.append("</div>")
    st.markdown("".join(cards), unsafe_allow_html=True)


def format_score(value: object) -> str:
    if value is None:
        return "N/D"
    text = str(value).strip()
    return text or "N/D"


def format_attendance(value: object) -> str:
    if value is None or value == "":
        return "N/D"
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return str(value)


match_options_df = load_match_options(DB_PATH)
if match_options_df.empty:
    st.warning("No hay partidos en `match_catalog` todavia.")
    st.stop()

match_options_df["label"] = (
    match_options_df["home_team_name"]
    + " vs "
    + match_options_df["away_team_name"]
    + " · "
    + match_options_df["competition_name"].fillna("Sin competicion")
)

default_index = 0
if st.session_state.get("selected_match_id") in match_options_df["match_id"].astype(str).tolist():
    default_index = (
        match_options_df.index[
            match_options_df["match_id"].astype(str) == str(st.session_state["selected_match_id"])
        ][0]
    )

selector_col, meta_col = st.columns([1.7, 1], vertical_alignment="bottom")
with selector_col:
    selected_match_id = st.selectbox(
        "Selecciona un partido",
        options=match_options_df["match_id"].astype(str).tolist(),
        index=int(default_index),
        format_func=lambda match_id: match_options_df.loc[
            match_options_df["match_id"].astype(str) == str(match_id), "label"
        ].iloc[0],
    )
with meta_col:
    selected_meta = match_options_df.loc[
        match_options_df["match_id"].astype(str) == str(selected_match_id)
    ].iloc[0]
    st.caption(
        f"{selected_meta['kickoff_at'].strftime('%d %b %Y %H:%M') if pd.notna(selected_meta['kickoff_at']) else 'Sin kickoff'}"
    )

st.session_state["selected_match_id"] = selected_match_id

payload = load_match_dashboard_payload(DB_PATH, selected_match_id)
summary = payload["summary"]
events_df = payload["events_df"]
home_activity_df = payload["home_activity_df"]
away_activity_df = payload["away_activity_df"]
stats_df = payload["stats_df"]

home_team = summary["home_team_name"]
away_team = summary["away_team_name"]
home_total_touches = home_activity_df["touches"].sum() if not home_activity_df.empty else 0
away_total_touches = away_activity_df["touches"].sum() if not away_activity_df.empty else 0

st.markdown(
    f"""
    <div class="mc-wrap">
        <div class="mc-head">
            <div class="mc-team">
                <div class="mc-team-name-home">{html.escape(str(home_team))}</div>
                <div class="mc-meta">{html.escape(str(summary['home_manager'] or 'Sin entrenador'))}</div>
                <div class="mc-meta">{html.escape(str(summary['venue_name'] or 'Sin estadio'))}</div>
            </div>
            <div class="mc-score">
                <div class="mc-score-main">{summary['home_score'] if summary['home_score'] is not None else '?'} : {summary['away_score'] if summary['away_score'] is not None else '?'}</div>
                <div class="mc-score-sub">{html.escape(str(summary['elapsed'] or summary['match_status'] or 'Sin estado'))}</div>
                <div class="mc-score-sub">{html.escape(str(summary['kickoff_label'] or 'Sin kickoff'))}</div>
            </div>
            <div class="mc-team away">
                <div class="mc-team-name-away">{html.escape(str(away_team))}</div>
                <div class="mc-meta">{html.escape(str(summary['away_manager'] or 'Sin entrenador'))}</div>
                <div class="mc-meta">Arbitro: {html.escape(str(summary['referee'] or 'N/D'))}</div>
            </div>
        </div>
        <div class="mc-strip">
            <div class="mc-chip">Competicion: {html.escape(str(summary['competition_name'] or 'N/D'))}</div>
            <div class="mc-chip">HT: {html.escape(format_score(summary['ht_score']))}</div>
            <div class="mc-chip">FT: {html.escape(format_score(summary['ft_score']))}</div>
            <div class="mc-chip">ET: {html.escape(format_score(summary['et_score']))}</div>
            <div class="mc-chip">Asistencia: {format_attendance(summary['attendance'])}</div>
            <div class="mc-chip">Minuto maximo: {html.escape(str(summary['max_minute'] or 'N/D'))}</div>
            <div class="mc-chip">Eventos: {summary['events_count']:,}</div>
            <div class="mc-chip">Calidad: {html.escape(str(payload['match_record']['quality_status']))}</div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

view = st.segmented_control(
    "Vista del partido",
    options=["Centro del partido", "Mapas de actividad", "Pizarra", "Feed de eventos", "Calidad"],
    default="Centro del partido",
)

if view == "Centro del partido":
    top_left, top_right = st.columns(2)
    with top_left:
        with st.container(border=True):
            st.subheader("Incidentes del partido")
            incidents_df = payload["incidents_df"]
            st.dataframe(
                incidents_df.rename(
                    columns={
                        "minute": "Minuto",
                        "team": "Equipo",
                        "event_type": "Incidente",
                        "player": "Jugador",
                        "details": "Detalle",
                    }
                ),
                hide_index=True,
                height=340,
                column_config={"Minuto": st.column_config.NumberColumn("Minuto", format="%d")},
            )
    with top_right:
        with st.container(border=True):
            st.subheader("Resumen comparado")
            compared_df = stats_df.rename(
                columns={"stat": "Metrica", "home": home_team, "away": away_team}
            ).copy()
            compared_df["Metrica"] = compared_df["Metrica"].map(
                lambda value: STAT_LABELS.get(value, value)
            )
            st.dataframe(compared_df, hide_index=True, height=340)

    bottom_left, bottom_right = st.columns(2)
    with bottom_left:
        with st.container(border=True):
            st.subheader("Jugadores destacados")
            st.dataframe(
                payload["top_players_df"]
                .head(14)
                .rename(
                    columns={
                        "team": "Equipo",
                        "name": "Jugador",
                        "position": "Posicion",
                        "rating": "Rating",
                        "shots": "Tiros",
                        "passes": "Pases",
                        "tackles": "Entradas",
                        "dribbles_won": "Regates ganados",
                    }
                ),
                hide_index=True,
                height=360,
            )
    with bottom_right:
        with st.container(border=True):
            st.subheader("Actividad por accion")
            st.dataframe(
                payload["action_breakdown_df"]
                .head(30)
                .rename(
                    columns={
                        "team_name": "Equipo",
                        "action_type": "Accion",
                        "events": "Eventos",
                    }
                ),
                hide_index=True,
                height=360,
            )

elif view == "Mapas de actividad":
    filter_col, spacer_col = st.columns([1.2, 3])
    with filter_col:
        activity_action = st.selectbox(
            "Accion para mapa",
            options=["Todas"] + sorted(events_df["action_type"].dropna().unique().tolist()),
        )
    with spacer_col:
        st.caption("Selecciona un jugador por lado para recalcular el mapa de calor.")

    left_col, center_col, right_col = st.columns([1.05, 2.8, 1.05], vertical_alignment="top")
    with left_col:
        selected_home_player = render_player_panel(
            f"{home_team} · actividad",
            HOME_COLOR,
            home_activity_df,
            home_total_touches,
            "Toques",
            "touches",
            "home_activity_player",
        )
    with right_col:
        selected_away_player = render_player_panel(
            f"{away_team} · actividad",
            AWAY_COLOR,
            away_activity_df,
            away_total_touches,
            "Toques",
            "touches",
            "away_activity_player",
        )
    with center_col:
        with st.container(border=True):
            pitch_left, pitch_right = st.columns(2)
            home_events = filter_team_events(events_df, home_team, selected_home_player, activity_action)
            away_events = filter_team_events(events_df, away_team, selected_away_player, activity_action)
            with pitch_left:
                st.altair_chart(
                    build_pitch_heatmap(
                        home_events,
                        f"{home_team} · {selected_home_player}",
                        width=360,
                        height=270,
                    ),
                    use_container_width=True,
                )
            with pitch_right:
                st.altair_chart(
                    build_pitch_heatmap(
                        away_events,
                        f"{away_team} · {selected_away_player}",
                        width=360,
                        height=270,
                    ),
                    use_container_width=True,
                )

elif view == "Pizarra":
    board_filter_row = st.columns(2)
    with board_filter_row[0]:
        board_home_player = st.selectbox(
            "Jugador local",
            options=player_options(home_activity_df),
            key="board_home_player",
        )
    with board_filter_row[1]:
        board_away_player = st.selectbox(
            "Jugador visitante",
            options=player_options(away_activity_df),
            key="board_away_player",
        )

    home_passes = filter_team_events(events_df, home_team, board_home_player, "Pass")
    away_passes = filter_team_events(events_df, away_team, board_away_player, "Pass")

    board_left, board_center, board_right = st.columns([1.05, 2.8, 1.05], vertical_alignment="top")
    with board_left:
        render_player_panel(
            f"{home_team} · pizarra",
            HOME_COLOR,
            home_activity_df,
            home_activity_df["passes"].sum() if not home_activity_df.empty else 0,
            "Pases",
            "passes",
            "home_board_list",
        )
    with board_right:
        render_player_panel(
            f"{away_team} · pizarra",
            AWAY_COLOR,
            away_activity_df,
            away_activity_df["passes"].sum() if not away_activity_df.empty else 0,
            "Pases",
            "passes",
            "away_board_list",
        )
    with board_center:
        with st.container(border=True):
            map_left, map_right = st.columns(2)
            with map_left:
                st.altair_chart(
                    build_pass_map(
                        home_passes,
                        f"{home_team} · mapa de pases",
                        width=360,
                        height=300,
                    ),
                    use_container_width=True,
                )
            with map_right:
                st.altair_chart(
                    build_pass_map(
                        away_passes,
                        f"{away_team} · mapa de pases",
                        width=360,
                        height=300,
                    ),
                    use_container_width=True,
                )
        render_stat_tiles(stats_df)

elif view == "Feed de eventos":
    filter_row = st.columns(2)
    with filter_row[0]:
        selected_team = st.selectbox(
            "Equipo",
            options=["Todos"] + sorted(events_df["team_name"].dropna().unique().tolist()),
        )
    with filter_row[1]:
        selected_action = st.selectbox(
            "Tipo de accion",
            options=["Todos"] + sorted(events_df["action_type"].dropna().unique().tolist()),
        )

    filtered_df = events_df.copy()
    if selected_team != "Todos":
        filtered_df = filtered_df[filtered_df["team_name"] == selected_team]
    if selected_action != "Todos":
        filtered_df = filtered_df[filtered_df["action_type"] == selected_action]

    with st.container(border=True):
        st.subheader("Feed de eventos")
        st.dataframe(
            filtered_df[
                [
                    "minute",
                    "second",
                    "team_name",
                    "player_name",
                    "related_player_name",
                    "action_type",
                    "outcome",
                    "x",
                    "y",
                    "end_x",
                    "end_y",
                ]
            ].rename(
                columns={
                    "minute": "Minuto",
                    "second": "Segundo",
                    "team_name": "Equipo",
                    "player_name": "Jugador",
                    "related_player_name": "Jugador relacionado",
                    "action_type": "Accion",
                    "outcome": "Resultado",
                    "x": "X",
                    "y": "Y",
                    "end_x": "X final",
                    "end_y": "Y final",
                }
            ),
            hide_index=True,
            height=620,
            column_config={
                "Minuto": st.column_config.NumberColumn("Minuto", format="%d"),
                "Segundo": st.column_config.NumberColumn("Segundo", format="%d"),
                "X": st.column_config.NumberColumn("X", format="%.1f"),
                "Y": st.column_config.NumberColumn("Y", format="%.1f"),
                "X final": st.column_config.NumberColumn("X final", format="%.1f"),
                "Y final": st.column_config.NumberColumn("Y final", format="%.1f"),
            },
        )

else:
    quality_left, quality_right = st.columns(2)
    with quality_left:
        with st.container(border=True):
            st.subheader("Controles de calidad")
            quality_checks_df = payload["quality_checks_df"].copy()
            quality_checks_df["details_json"] = quality_checks_df["details_json"].astype(str)
            st.dataframe(
                quality_checks_df.rename(
                    columns={
                        "check_name": "Check",
                        "check_status": "Estado",
                        "details_json": "Detalle",
                        "checked_at": "Fecha",
                    }
                ),
                hide_index=True,
                height=360,
                column_config={
                    "Fecha": st.column_config.DatetimeColumn("Fecha", format="D MMM YYYY, HH:mm"),
                },
            )
    with quality_right:
        with st.container(border=True):
            st.subheader("Metadatos del partido")
            match_record = payload["match_record"]
            metadata_df = pd.DataFrame(
                [
                    {"Campo": "Match ID", "Valor": match_record.get("match_id")},
                    {"Campo": "Competicion", "Valor": match_record.get("competition_name")},
                    {"Campo": "Estado de scraping", "Valor": match_record.get("scrape_status")},
                    {"Campo": "Estado de calidad", "Valor": match_record.get("quality_status")},
                    {"Campo": "Eventos", "Valor": match_record.get("events_count")},
                    {"Campo": "HTML", "Valor": match_record.get("html_path")},
                    {"Campo": "URL", "Valor": match_record.get("match_url")},
                ]
            )
            st.dataframe(metadata_df, hide_index=True, height=360)
