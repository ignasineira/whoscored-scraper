from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.dashboard_data import load_match_options, load_workflow_snapshot


DB_PATH = PROJECT_ROOT / "data" / "whoscored.sqlite"


st.set_page_config(
    page_title="WhoScored control room",
    page_icon=":material/sports_soccer:",
    layout="wide",
)

snapshot = load_workflow_snapshot(DB_PATH)
summary = snapshot["summary"]
match_options_df = load_match_options(DB_PATH)

if "selected_match_id" not in st.session_state:
    st.session_state.selected_match_id = (
        str(match_options_df.iloc[0]["match_id"]) if not match_options_df.empty else None
    )

with st.sidebar:
    st.caption("WhoScored event pipeline")
    st.badge("Local app", icon=":material/desktop_windows:", color="blue")
    st.badge("Snapshot: 2026-07-23", icon=":material/schedule:", color="gray")
    st.space("small")
    st.metric("Torneos detectados", f"{summary['tournaments_total']:,}", border=True)
    st.metric("Torneos verificados", f"{summary['verified_tournaments']:,}", border=True)
    st.metric("Partidos catalogados", f"{summary['matches_total']:,}", border=True)
    st.metric("Eventos totales", f"{summary['events_total']:,}", border=True)
    st.space("small")
    st.caption("Base activa")
    st.code(str(DB_PATH.relative_to(PROJECT_ROOT)), language="text")

pages = [
    st.Page(
        "app_pages/pipeline_status.py",
        title="Estado del pipeline",
        icon=":material/query_stats:",
        default=True,
    ),
    st.Page(
        "app_pages/match_center.py",
        title="Centro del partido",
        icon=":material/stadium:",
    ),
]

current_page = st.navigation(pages, position="top")

if current_page.title == "Estado del pipeline":
    st.title(current_page.title)
    st.caption(
        "Consola local para seguir el avance del scraping, validar calidad y revisar partidos ya guardados."
    )
current_page.run()
