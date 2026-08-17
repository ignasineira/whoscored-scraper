from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from src.scraper import WhoScoredScraper


TEAM_STAT_KEYS = [
    ("shotsTotal", "Shots"),
    ("shotsOnTarget", "Shots On Target"),
    ("passesTotal", "Passes"),
    ("passesAccurate", "Accurate Passes"),
    ("tacklesTotal", "Tackles"),
    ("interceptions", "Interceptions"),
    ("clearances", "Clearances"),
    ("dribblesAttempted", "Dribbles"),
    ("dribblesWon", "Dribbles Won"),
    ("aerialsTotal", "Aerials"),
    ("aerialsWon", "Aerials Won"),
    ("foulsCommited", "Fouls"),
    ("cornersTotal", "Corners"),
]


@st.cache_data(ttl=30, show_spinner=False, max_entries=8)
def load_workflow_snapshot(db_path: str | Path) -> dict[str, Any]:
    conn = _connect(db_path)

    tournaments_total = _scalar(conn, "SELECT COUNT(*) FROM tournament_catalog")
    verified_tournaments = _scalar(
        conn,
        "SELECT COUNT(*) FROM tournament_catalog WHERE scrape_status = 'verified_match_events'",
    )
    matches_total = _scalar(conn, "SELECT COUNT(*) FROM match_catalog")
    validated_matches = _scalar(conn, "SELECT COUNT(*) FROM match_catalog WHERE quality_status = 'ok'")
    partial_matches = _scalar(conn, "SELECT COUNT(*) FROM match_catalog WHERE quality_status = 'partial'")
    empty_matches = _scalar(conn, "SELECT COUNT(*) FROM match_catalog WHERE quality_status = 'empty'")
    events_total = _scalar(conn, "SELECT COUNT(*) FROM match_events")
    teams_total = _scalar(conn, "SELECT COUNT(*) FROM teams")
    players_total = _scalar(conn, "SELECT COUNT(*) FROM players")

    tournament_status_df = pd.read_sql_query(
        """
        SELECT scrape_status, COUNT(*) AS total
        FROM tournament_catalog
        GROUP BY scrape_status
        ORDER BY total DESC, scrape_status
        """,
        conn,
    )
    match_status_df = pd.read_sql_query(
        """
        SELECT scrape_status, COUNT(*) AS total
        FROM match_catalog
        GROUP BY scrape_status
        ORDER BY total DESC, scrape_status
        """,
        conn,
    )
    quality_status_df = pd.read_sql_query(
        """
        SELECT quality_status, COUNT(*) AS total
        FROM match_catalog
        GROUP BY quality_status
        ORDER BY total DESC, quality_status
        """,
        conn,
    )
    recent_runs_df = pd.read_sql_query(
        """
        SELECT id, run_type, status, source_path, source_url, created_at
        FROM scrape_runs
        ORDER BY id DESC
        LIMIT 20
        """,
        conn,
    )
    match_catalog_df = pd.read_sql_query(
        """
        SELECT
            match_id,
            competition_name,
            home_team_name,
            away_team_name,
            kickoff_at,
            score,
            scrape_status,
            quality_status,
            events_count
        FROM match_catalog
        ORDER BY kickoff_at DESC, match_id DESC
        """,
        conn,
    )
    recent_runs_df["created_at"] = pd.to_datetime(recent_runs_df["created_at"], errors="coerce")
    match_catalog_df["kickoff_at"] = pd.to_datetime(match_catalog_df["kickoff_at"], errors="coerce")

    conn.close()
    return {
        "summary": {
            "tournaments_total": tournaments_total,
            "verified_tournaments": verified_tournaments,
            "matches_total": matches_total,
            "validated_matches": validated_matches,
            "partial_matches": partial_matches,
            "empty_matches": empty_matches,
            "events_total": events_total,
            "teams_total": teams_total,
            "players_total": players_total,
        },
        "tournament_status_df": tournament_status_df,
        "match_status_df": match_status_df,
        "quality_status_df": quality_status_df,
        "recent_runs_df": recent_runs_df,
        "match_catalog_df": match_catalog_df,
    }


@st.cache_data(ttl=30, show_spinner=False, max_entries=8)
def load_match_options(db_path: str | Path) -> pd.DataFrame:
    conn = _connect(db_path)
    df = pd.read_sql_query(
        """
        SELECT
            match_id,
            competition_name,
            home_team_name,
            away_team_name,
            kickoff_at,
            score
        FROM match_catalog
        ORDER BY kickoff_at DESC, match_id DESC
        """,
        conn,
    )
    df["kickoff_at"] = pd.to_datetime(df["kickoff_at"], errors="coerce")
    conn.close()
    return df


@st.cache_data(ttl=30, show_spinner=False, max_entries=32)
def load_match_dashboard_payload(db_path: str | Path, match_id: str) -> dict[str, Any]:
    conn = _connect(db_path)
    match_row = pd.read_sql_query(
        """
        SELECT *
        FROM match_catalog
        WHERE match_id = ?
        """,
        conn,
        params=(match_id,),
    )
    events_df = pd.read_sql_query(
        """
        SELECT
            e.id,
            e.match_id,
            e.event_index,
            e.minute,
            e.second,
            e.period,
            e.team_id,
            t.name AS team_name,
            e.player_id,
            p.name AS player_name,
            e.related_player_id,
            rp.name AS related_player_name,
            e.action_type,
            e.outcome,
            e.x,
            e.y,
            e.end_x,
            e.end_y
        FROM match_events e
        LEFT JOIN teams t ON t.id = e.team_id
        LEFT JOIN players p ON p.id = e.player_id
        LEFT JOIN players rp ON rp.id = e.related_player_id
        WHERE e.match_id = ?
        ORDER BY e.event_index, e.id
        """,
        conn,
        params=(match_id,),
    )
    quality_checks_df = pd.read_sql_query(
        """
        SELECT check_name, check_status, details_json, checked_at
        FROM quality_checks
        WHERE match_id = ?
        ORDER BY id
        """,
        conn,
        params=(match_id,),
    )
    conn.close()

    if match_row.empty:
        raise ValueError(f"match_id {match_id} no existe en match_catalog")

    match_row["kickoff_at"] = pd.to_datetime(match_row["kickoff_at"], errors="coerce")
    quality_checks_df["checked_at"] = pd.to_datetime(quality_checks_df["checked_at"], errors="coerce")
    match_record = match_row.iloc[0].to_dict()
    quality_checks_df["details_json"] = quality_checks_df["details_json"].map(_safe_json_loads)
    events_df["minute"] = pd.to_numeric(events_df["minute"], errors="coerce")
    events_df["second"] = pd.to_numeric(events_df["second"], errors="coerce")
    events_df["event_index"] = pd.to_numeric(events_df["event_index"], errors="coerce")
    events_df["elapsed_seconds"] = (
        events_df["minute"].fillna(0) * 60 + events_df["second"].fillna(0)
    )
    events_df["clock_label"] = events_df.apply(_format_clock, axis=1)

    match_centre_data = load_match_centre_data(match_record.get("html_path"))
    summary = _build_match_summary(match_record, match_centre_data, events_df)
    incidents_df = _build_incidents_df(match_centre_data)
    lineups = _build_lineups(match_centre_data)
    stats_df = _build_team_stats_df(match_centre_data)
    top_players_df = _build_top_players_df(match_centre_data)
    activity_tables = _build_player_activity_tables(match_centre_data)
    action_breakdown_df = (
        events_df.groupby(["team_name", "action_type"], dropna=False)
        .size()
        .reset_index(name="events")
        .sort_values(["team_name", "events"], ascending=[True, False])
    )

    return {
        "match_record": match_record,
        "summary": summary,
        "events_df": events_df,
        "quality_checks_df": quality_checks_df,
        "incidents_df": incidents_df,
        "stats_df": stats_df,
        "top_players_df": top_players_df,
        "action_breakdown_df": action_breakdown_df,
        "home_lineup_df": lineups["home"],
        "away_lineup_df": lineups["away"],
        "home_activity_df": activity_tables["home"],
        "away_activity_df": activity_tables["away"],
    }


@st.cache_data(ttl=60, show_spinner=False, max_entries=32)
def load_match_centre_data(html_path: str | Path | None) -> dict[str, Any]:
    if not html_path:
        return {}

    html_file = Path(html_path)
    if not html_file.exists():
        return {}

    html = html_file.read_text(encoding="utf-8", errors="ignore")
    return WhoScoredScraper()._extract_embedded_json(html) or {}


def _build_match_summary(match_record: dict[str, Any], match_centre_data: dict[str, Any], events_df: pd.DataFrame) -> dict[str, Any]:
    home = match_centre_data.get("home", {})
    away = match_centre_data.get("away", {})

    return {
        "match_id": match_record.get("match_id"),
        "competition_name": match_record.get("competition_name"),
        "kickoff_at": match_record.get("kickoff_at"),
        "kickoff_label": _format_kickoff(match_record.get("kickoff_at")),
        "venue_name": match_record.get("venue_name") or match_centre_data.get("venueName"),
        "match_status": match_record.get("match_status"),
        "score": match_record.get("score"),
        "home_team_name": match_record.get("home_team_name"),
        "away_team_name": match_record.get("away_team_name"),
        "home_score": home.get("scores", {}).get("fulltime"),
        "away_score": away.get("scores", {}).get("fulltime"),
        "home_rating": _extract_latest_rating(home.get("stats", {}).get("ratings", {})),
        "away_rating": _extract_latest_rating(away.get("stats", {}).get("ratings", {})),
        "events_count": int(len(events_df)),
        "home_manager": home.get("managerName"),
        "away_manager": away.get("managerName"),
        "attendance": match_centre_data.get("attendance"),
        "referee": _format_referee(match_centre_data.get("referee")),
        "elapsed": match_centre_data.get("elapsed"),
        "max_minute": match_centre_data.get("maxMinute"),
        "ht_score": match_centre_data.get("htScore"),
        "ft_score": match_centre_data.get("ftScore"),
        "et_score": match_centre_data.get("etScore"),
    }


def _build_incidents_df(match_centre_data: dict[str, Any]) -> pd.DataFrame:
    player_names = match_centre_data.get("playerIdNameDictionary", {})
    rows: list[dict[str, Any]] = []
    for side_name in ("home", "away"):
        team = match_centre_data.get(side_name, {})
        team_name = team.get("name")
        for event in team.get("incidentEvents", []):
            event_type = event.get("type", {}).get("displayName")
            minute = event.get("expandedMinute", event.get("minute"))
            player_id = event.get("playerId")
            row = {
                "minute": minute,
                "team": team_name,
                "event_type": event_type,
                "player": event.get("playerName") or event.get("player", {}).get("name") or player_names.get(str(player_id)),
                "player_id": player_id,
                "related_player_id": event.get("relatedPlayerId"),
                "details": _incident_details(event, player_names),
            }
            rows.append(row)

    if not rows:
        return pd.DataFrame(columns=["minute", "team", "event_type", "player", "details"])

    df = pd.DataFrame(rows).sort_values(["minute", "team", "event_type"]).reset_index(drop=True)
    return df


def _build_lineups(match_centre_data: dict[str, Any]) -> dict[str, pd.DataFrame]:
    result: dict[str, pd.DataFrame] = {}
    for side_name in ("home", "away"):
        team = match_centre_data.get(side_name, {})
        players = team.get("players", [])
        rows = []
        for player in players:
            rows.append(
                {
                    "shirt_no": player.get("shirtNo"),
                    "name": player.get("name"),
                    "position": player.get("position"),
                    "role": "XI" if player.get("isFirstEleven") else "Bench",
                    "age": player.get("age"),
                    "rating": _extract_latest_rating(player.get("stats", {}).get("ratings", {})),
                    "man_of_the_match": bool(player.get("isManOfTheMatch")),
                }
            )
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.sort_values(["role", "shirt_no", "name"], ascending=[True, True, True]).reset_index(drop=True)
        result[side_name] = df
    return result


def _build_team_stats_df(match_centre_data: dict[str, Any]) -> pd.DataFrame:
    home = match_centre_data.get("home", {})
    away = match_centre_data.get("away", {})
    home_stats = home.get("stats", {})
    away_stats = away.get("stats", {})

    rows = []
    for key, label in TEAM_STAT_KEYS:
        rows.append(
            {
                "stat": label,
                "home": _sum_stat_map(home_stats.get(key)),
                "away": _sum_stat_map(away_stats.get(key)),
            }
        )

    return pd.DataFrame(rows)


def _build_top_players_df(match_centre_data: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for side_name in ("home", "away"):
        team = match_centre_data.get(side_name, {})
        team_name = team.get("name")
        for player in team.get("players", []):
            rows.append(
                {
                    "team": team_name,
                    "name": player.get("name"),
                    "position": player.get("position"),
                    "rating": _extract_latest_rating(player.get("stats", {}).get("ratings", {})),
                    "shots": _sum_stat_map(player.get("stats", {}).get("shotsTotal")),
                    "passes": _sum_stat_map(player.get("stats", {}).get("passesTotal")),
                    "tackles": _sum_stat_map(player.get("stats", {}).get("tacklesTotal")),
                    "dribbles_won": _sum_stat_map(player.get("stats", {}).get("dribblesWon")),
                }
            )
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["rating", "shots", "passes"], ascending=[False, False, False]).reset_index(drop=True)


def _build_player_activity_tables(match_centre_data: dict[str, Any]) -> dict[str, pd.DataFrame]:
    result: dict[str, pd.DataFrame] = {}
    for side_name in ("home", "away"):
        team = match_centre_data.get(side_name, {})
        rows = []
        for player in team.get("players", []):
            stats = player.get("stats", {})
            rows.append(
                {
                    "player_id": str(player.get("playerId")) if player.get("playerId") is not None else None,
                    "shirt_no": player.get("shirtNo"),
                    "name": player.get("name"),
                    "position": player.get("position"),
                    "role": "XI" if player.get("isFirstEleven") else "Bench",
                    "man_of_the_match": bool(player.get("isManOfTheMatch")),
                    "touches": _sum_stat_map(stats.get("touches")),
                    "passes": _sum_stat_map(stats.get("passesTotal")),
                    "shots": _sum_stat_map(stats.get("shotsTotal")),
                    "dribbles": _sum_stat_map(stats.get("dribblesAttempted")),
                    "tackles": _sum_stat_map(stats.get("tacklesTotal")),
                    "interceptions": _sum_stat_map(stats.get("interceptions")),
                    "clearances": _sum_stat_map(stats.get("clearances")),
                    "fouls": _sum_stat_map(stats.get("foulsCommited")),
                    "rating": _extract_latest_rating(stats.get("ratings", {})),
                }
            )
        df = pd.DataFrame(rows)
        if not df.empty:
            df = df.sort_values(
                ["role", "touches", "shirt_no", "name"],
                ascending=[True, False, True, True],
            ).reset_index(drop=True)
        result[side_name] = df
    return result


def _format_referee(referee: Any) -> str | None:
    if not isinstance(referee, dict):
        return None
    return referee.get("name") or " ".join(
        part for part in [referee.get("firstName"), referee.get("lastName")] if part
    ) or None


def _incident_details(event: dict[str, Any], player_names: dict[str, Any]) -> str:
    details: list[str] = []
    card_type = event.get("cardType", {}).get("displayName")
    if card_type:
        details.append(card_type)
    if event.get("isGoal"):
        details.append("Goal")
    if event.get("type", {}).get("displayName") == "SubstitutionOn" and event.get("relatedPlayerId"):
        related_name = player_names.get(str(event.get("relatedPlayerId")), str(event.get("relatedPlayerId")))
        details.append(f"por {related_name}")
    return " | ".join(details)


def _extract_latest_rating(ratings: dict[str, Any] | None) -> float | None:
    if not isinstance(ratings, dict) or not ratings:
        return None
    items = sorted(((int(k), v) for k, v in ratings.items()), key=lambda item: item[0])
    value = items[-1][1]
    return float(value) if value is not None else None


def _sum_stat_map(value: Any) -> float:
    if not isinstance(value, dict):
        return 0.0
    total = 0.0
    for item in value.values():
        if isinstance(item, (int, float)):
            total += float(item)
    return total


def _safe_json_loads(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def _scalar(conn: sqlite3.Connection, query: str) -> int:
    return int(conn.execute(query).fetchone()[0])


def _connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(Path(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _format_kickoff(value: Any) -> str | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    timestamp = pd.to_datetime(value, errors="coerce")
    if pd.isna(timestamp):
        return str(value)
    return timestamp.strftime("%Y-%m-%d %H:%M")


def _format_clock(row: pd.Series) -> str:
    minute = row.get("minute")
    second = row.get("second")
    if pd.isna(minute) or pd.isna(second):
        return ""
    return f"{int(minute):02d}:{int(second):02d}"
