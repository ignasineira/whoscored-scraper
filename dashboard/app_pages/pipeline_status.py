from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dashboard_data import load_workflow_snapshot


DB_PATH = PROJECT_ROOT / "data" / "whoscored.sqlite"


snapshot = load_workflow_snapshot(DB_PATH)
summary = snapshot["summary"]

metric_row = st.container(horizontal=True)
with metric_row:
    st.metric("Torneos detectados", f"{summary['tournaments_total']:,}", border=True)
    st.metric("Torneos verificados", f"{summary['verified_tournaments']:,}", border=True)
    st.metric("Partidos catalogados", f"{summary['matches_total']:,}", border=True)
    st.metric("Partidos con calidad OK", f"{summary['validated_matches']:,}", border=True)
    st.metric("Eventos almacenados", f"{summary['events_total']:,}", border=True)
    st.metric("Jugadores identificados", f"{summary['players_total']:,}", border=True)

verified_rate = (
    summary["verified_tournaments"] / summary["tournaments_total"] * 100
    if summary["tournaments_total"]
    else 0.0
)
validated_rate = (
    summary["validated_matches"] / summary["matches_total"] * 100
    if summary["matches_total"]
    else 0.0
)

overview_left, overview_right = st.columns(2)
with overview_left:
    with st.container(border=True):
        st.subheader("Cobertura de torneos")
        st.caption(
            f"{summary['verified_tournaments']} de {summary['tournaments_total']} torneos tienen al menos un partido validado con eventos."
        )
        st.progress(
            min(max(verified_rate / 100, 0.0), 1.0),
            text=f"{verified_rate:.2f}% verificado",
        )
        tournament_status_df = snapshot["tournament_status_df"]
        if not tournament_status_df.empty:
            st.bar_chart(
                tournament_status_df.set_index("scrape_status"),
                horizontal=True,
                stack=False,
            )
            st.dataframe(
                tournament_status_df.rename(
                    columns={"scrape_status": "Estado del torneo", "total": "Total"}
                ),
                hide_index=True,
            )
        else:
            st.caption("Todavía no hay torneos sincronizados.")

with overview_right:
    with st.container(border=True):
        st.subheader("Cobertura de partidos")
        st.caption(
            f"{summary['validated_matches']} de {summary['matches_total']} partidos catalogados pasaron los checks mínimos de calidad."
        )
        st.progress(
            min(max(validated_rate / 100, 0.0), 1.0),
            text=f"{validated_rate:.2f}% validado",
        )
        match_status_df = snapshot["match_status_df"]
        if not match_status_df.empty:
            st.bar_chart(
                match_status_df.set_index("scrape_status"),
                horizontal=True,
                stack=False,
            )
            st.dataframe(
                match_status_df.rename(
                    columns={"scrape_status": "Estado del partido", "total": "Total"}
                ),
                hide_index=True,
            )
        else:
            st.caption("Todavía no hay partidos en el catálogo.")

detail_left, detail_right = st.columns(2)
with detail_left:
    with st.container(border=True):
        st.subheader("Estado de calidad")
        quality_status_df = snapshot["quality_status_df"]
        if not quality_status_df.empty:
            st.bar_chart(
                quality_status_df.set_index("quality_status"),
                horizontal=True,
                stack=False,
            )
            st.dataframe(
                quality_status_df.rename(
                    columns={"quality_status": "Calidad", "total": "Total"}
                ),
                hide_index=True,
            )
        else:
            st.caption("Aún no hay resultados de calidad.")

with detail_right:
    with st.container(border=True):
        st.subheader("Corridas recientes")
        recent_runs_df = snapshot["recent_runs_df"]
        if not recent_runs_df.empty:
            st.dataframe(
                recent_runs_df.rename(
                    columns={
                        "run_type": "Tipo",
                        "status": "Estado",
                        "source_path": "Origen local",
                        "source_url": "URL",
                        "created_at": "Fecha",
                    }
                ),
                hide_index=True,
                column_config={
                    "Fecha": st.column_config.DatetimeColumn("Fecha", format="D MMM YYYY, HH:mm"),
                },
            )
        else:
            st.caption("No hay corridas registradas.")

with st.container(border=True):
    st.subheader("Inventario de partidos")
    st.caption("Vista operativa del catálogo para saber qué ya existe y qué falta completar.")
    match_catalog_df = snapshot["match_catalog_df"]
    if not match_catalog_df.empty:
        st.dataframe(
            match_catalog_df.rename(
                columns={
                    "match_id": "Match ID",
                    "competition_name": "Competición",
                    "home_team_name": "Local",
                    "away_team_name": "Visitante",
                    "kickoff_at": "Kickoff",
                    "score": "Marcador",
                    "scrape_status": "Estado de scraping",
                    "quality_status": "Estado de calidad",
                    "events_count": "Eventos",
                }
            ),
            hide_index=True,
            height=360,
            column_config={
                "Kickoff": st.column_config.DatetimeColumn("Kickoff", format="D MMM YYYY, HH:mm"),
                "Eventos": st.column_config.NumberColumn("Eventos", format="%d"),
            },
        )
    else:
        st.caption("Todavía no hay partidos registrados.")
