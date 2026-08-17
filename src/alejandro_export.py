from __future__ import annotations

import csv
import json
import sqlite3
from bisect import bisect_left
from collections import defaultdict
from pathlib import Path
from typing import Any

from src.scraper import WhoScoredScraper

PERIOD_START_SECONDS = {
    "1H": 0.0,
    "2H": 45.0 * 60.0,
    "E1": 90.0 * 60.0,
    "E2": 105.0 * 60.0,
    "P": 120.0 * 60.0,
}

PERIOD_TOKEN_MAP = {"1H": 0, "2H": 1, "E1": 2, "E2": 3, "P": 4}

EVENT_ID_MAP = {
    "Duel": 1,
    "Foul": 2,
    "Free Kick": 3,
    "Goalkeeper leaving line": 4,
    "Interruption": 5,
    "Offside": 6,
    "Others on the ball": 7,
    "Pass": 8,
    "Save attempt": 9,
    "Shot": 10,
}

EVENT_TOK_MAP = {
    "Duel": 0,
    "Foul": 1,
    "Free Kick": 2,
    "Goalkeeper leaving line": 3,
    "Interruption": 4,
    "Others on the ball": 5,
    "Pass": 6,
    "Save attempt": 7,
    "Shot": 8,
    "Offside": 9,
}

EVENT_MODEL_TOKEN_MAP = {
    1: 0,
    2: 1,
    3: 2,
    4: 3,
    5: 4,
    6: 9,
    7: 5,
    8: 6,
    9: 7,
    10: 8,
    30: 10,
    31: 11,
    32: 12,
    33: 13,
    34: 14,
    36: 15,
    35: 16,
    40: 17,
    50: 18,
}

RESTART_TOK_MAP = {
    "Corner": 1,
    "Free Kick": 2,
    "Throw in": 3,
    "Goal kick": 4,
    "Penalty": 5,
    "Free kick cross": 6,
    "Free kick shot": 7,
}

SUBEVENT_ID_MAP = {
    ("Duel", "Air duel"): 10,
    ("Duel", "Ground attacking duel"): 11,
    ("Duel", "Ground defending duel"): 12,
    ("Duel", "Ground loose ball duel"): 13,
    ("Foul", "Foul"): 20,
    ("Foul", "Hand foul"): 21,
    ("Foul", "Late card foul"): 22,
    ("Foul", "Out of game foul"): 23,
    ("Foul", "Protest"): 24,
    ("Foul", "Simulation"): 25,
    ("Foul", "Time lost foul"): 26,
    ("Foul", "Violent Foul"): 27,
    ("Free Kick", "Corner"): 30,
    ("Free Kick", "Free Kick"): 31,
    ("Free Kick", "Free kick cross"): 32,
    ("Free Kick", "Free kick shot"): 33,
    ("Free Kick", "Goal kick"): 34,
    ("Free Kick", "Penalty"): 35,
    ("Free Kick", "Throw in"): 36,
    ("Goalkeeper leaving line", "Goalkeeper leaving line"): 40,
    ("Interruption", "Ball out of the field"): 50,
    ("Others on the ball", "Acceleration"): 70,
    ("Others on the ball", "Clearance"): 71,
    ("Others on the ball", "Touch"): 72,
    ("Pass", "Cross"): 80,
    ("Pass", "Hand pass"): 81,
    ("Pass", "Head pass"): 82,
    ("Pass", "High pass"): 83,
    ("Pass", "Launch"): 84,
    ("Pass", "Simple pass"): 85,
    ("Pass", "Smart pass"): 86,
    ("Save attempt", "Reflexes"): 90,
    ("Save attempt", "Save attempt"): 91,
    ("Shot", "Shot"): 100,
}

ROLE_TOKEN_MAP = {
    "GK": 1,
    "D": 2,
    "M": 3,
    "A": 4,
}

ZONE_X_EDGES = [0, 17, 33, 50, 67, 83, 101]
ZONE_Y_EDGES = [0, 25, 50, 75, 101]

FIELDNAMES = [
    "eventId",
    "subEventName",
    "tags",
    "playerId",
    "positions",
    "matchId",
    "eventName",
    "teamId",
    "matchPeriod",
    "eventSec",
    "subEventId",
    "id",
    "player_role_tok",
    "x0",
    "y0",
    "x1",
    "y1",
    "zone_s",
    "zone_e",
    "t_abs",
    "dt_sec",
    "dt_bin",
    "minute_abs",
    "minute_bin",
    "time_remaining_min",
    "time_remaining_bin",
    "team_ab",
    "homeA_bit",
    "is_home_team",
    "home_teamId",
    "away_teamId",
    "competitionId",
    "seasonId",
    "roundId",
    "gameweek",
    "match_date",
    "match_dateutc",
    "match_label",
    "match_source_file",
    "possession_run_len",
    "possession_run_bin",
    "period_tok",
    "event_model_id",
    "event_tok",
    "team_tok",
    "home_team_tok",
    "away_team_tok",
    "is_success",
    "card_type",
    "shot_type",
    "shot_on_target",
    "goal_given_shot",
    "restart_type_tok",
    "score_a",
    "score_b",
    "score_diff",
    "goal_for_a",
    "goal_for_b",
    "yellow_a",
    "yellow_b",
    "red_a",
    "red_b",
]


def export_alejandro_like_csv(
    db_path: str | Path,
    output_path: str | Path,
    match_id: str | None = None,
    competition_name: str | None = None,
    competition_like: str | None = None,
) -> int:
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with _connect(db_path) as conn:
        matches = _load_match_records(
            conn=conn,
            match_id=match_id,
            competition_name=competition_name,
            competition_like=competition_like,
        )
        if not matches:
            return 0

        team_tok_map = _build_team_token_map(conn)
        gameweek_map = _build_gameweek_map(matches)
        html_cache: dict[str, dict[str, Any]] = {}

        total_rows = 0
        with output_file.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=FIELDNAMES)
            writer.writeheader()

            for match_record in matches:
                event_rows = _load_match_event_rows(conn, match_record["match_id"])
                if not event_rows:
                    continue
                match_centre_data = _load_match_centre_data(match_record.get("html_path"), html_cache)
                player_lookup = _build_player_lookup(match_centre_data, event_rows)
                expected_minutes = _expected_match_minutes(match_centre_data, event_rows)
                for row in _build_export_rows_for_match(
                    event_rows=event_rows,
                    match_record=match_record,
                    match_centre_data=match_centre_data,
                    player_lookup=player_lookup,
                    team_tok_map=team_tok_map,
                    gameweek=gameweek_map.get(match_record["match_id"]),
                    expected_minutes=expected_minutes,
                ):
                    writer.writerow(row)
                    total_rows += 1

    return total_rows


def export_alejandro_like_json(
    db_path: str | Path,
    output_path: str | Path,
    match_id: str,
) -> int:
    output_file = Path(output_path)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with _connect(db_path) as conn:
        matches = _load_match_records(
            conn=conn,
            match_id=match_id,
            competition_name=None,
            competition_like=None,
        )
        if not matches:
            return 0

        match_record = matches[0]
        event_rows = _load_match_event_rows(conn, match_record["match_id"])
        if not event_rows:
            return 0

        match_centre_data = _load_match_centre_data(match_record.get("html_path"), {})
        payload: list[dict[str, Any]] = []
        for row in event_rows:
            raw = _safe_json_loads(row.get("raw_json")) or {}
            qualifiers = raw.get("qualifiers") or []
            qualifier_names = {
                qualifier.get("type", {}).get("displayName")
                for qualifier in qualifiers
                if isinstance(qualifier, dict)
            }
            classification = _classify_event(row=row, raw=raw, qualifier_names=qualifier_names)
            if classification is None:
                continue
            payload.append(
                {
                    "eventId": classification["eventId"],
                    "subEventName": classification["subEventName"],
                    "tags": classification["tags"],
                    "playerId": classification["playerId"],
                    "positions": classification["positions"],
                    "matchId": classification["matchId"],
                    "eventName": classification["eventName"],
                    "teamId": classification["teamId"],
                    "matchPeriod": classification["matchPeriod"],
                    "eventSec": _round_float(classification["eventSec"]),
                    "subEventId": classification["subEventId"],
                    "id": classification["id"],
                }
            )

        output_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return len(payload)


def _connect(db_path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(Path(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def _load_match_records(
    conn: sqlite3.Connection,
    match_id: str | None,
    competition_name: str | None,
    competition_like: str | None,
) -> list[dict[str, Any]]:
    query = """
        SELECT
            match_id, tournament_id, season_id, stage_id, home_team_id, away_team_id,
            home_team_name, away_team_name, kickoff_at, competition_name, html_path
        FROM match_catalog
    """
    clauses: list[str] = []
    params: list[Any] = []
    if match_id:
        clauses.append("match_id = ?")
        params.append(match_id)
    if competition_name:
        clauses.append("competition_name = ?")
        params.append(competition_name)
    if competition_like:
        clauses.append("competition_name LIKE ?")
        params.append(competition_like)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY kickoff_at, match_id"
    return [dict(row) for row in conn.execute(query, tuple(params)).fetchall()]


def _build_team_token_map(conn: sqlite3.Connection) -> dict[str, int]:
    team_ids = sorted(
        {
            str(row[0])
            for row in conn.execute(
                """
                SELECT id FROM teams
                UNION
                SELECT home_team_id FROM match_catalog
                UNION
                SELECT away_team_id FROM match_catalog
                """
            ).fetchall()
            if row[0] not in (None, "")
        }
    )
    return {team_id: 100 + (index * 20) for index, team_id in enumerate(team_ids)}


def _build_gameweek_map(matches: list[dict[str, Any]]) -> dict[str, int]:
    grouped: dict[tuple[str | None, str | None], list[dict[str, Any]]] = defaultdict(list)
    for match in matches:
        grouped[(match.get("competition_name"), match.get("season_id"))].append(match)

    result: dict[str, int] = {}
    for group_matches in grouped.values():
        for index, match in enumerate(group_matches, start=1):
            result[match["match_id"]] = index
    return result


def _load_match_event_rows(conn: sqlite3.Connection, match_id: str) -> list[dict[str, Any]]:
    query = """
        SELECT
            me.id,
            me.match_id,
            me.event_index,
            me.minute,
            me.second,
            me.period,
            me.team_id,
            me.player_id,
            me.related_player_id,
            me.action_type,
            me.outcome,
            me.x,
            me.y,
            me.end_x,
            me.end_y,
            me.body_part,
            me.possession,
            me.possession_team_id,
            me.context_json,
            me.raw_json,
            p.position AS player_position,
            p.name AS player_name
        FROM match_events me
        LEFT JOIN players p ON p.id = me.player_id
        WHERE me.match_id = ?
        ORDER BY me.minute, me.second, me.id
    """
    rows = [dict(row) for row in conn.execute(query, (match_id,)).fetchall()]
    rows.sort(key=_event_sort_key)
    return rows


def _load_match_centre_data(
    html_path: str | None,
    html_cache: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    if not html_path:
        return {}
    if html_path in html_cache:
        return html_cache[html_path]

    html_file = Path(html_path)
    if not html_file.exists():
        html_cache[html_path] = {}
        return {}

    html = html_file.read_text(encoding="utf-8", errors="ignore")
    match_centre_data = WhoScoredScraper()._extract_embedded_json(html) or {}
    html_cache[html_path] = match_centre_data
    return match_centre_data


def _build_player_lookup(
    match_centre_data: dict[str, Any],
    event_rows: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    lookup: dict[str, dict[str, Any]] = {}
    for side_name in ("home", "away"):
        team = match_centre_data.get(side_name, {})
        for player in team.get("players", []) or []:
            player_id = _string_or_none(player.get("playerId"))
            if not player_id:
                continue
            lookup[player_id] = {
                "position": player.get("position"),
                "name": player.get("name"),
                "is_first_eleven": bool(player.get("isFirstEleven")),
            }

    for row in event_rows:
        player_id = _string_or_none(row.get("player_id"))
        if not player_id or player_id in lookup:
            continue
        lookup[player_id] = {
            "position": row.get("player_position"),
            "name": row.get("player_name"),
            "is_first_eleven": None,
        }
    return lookup


def _expected_match_minutes(match_centre_data: dict[str, Any], event_rows: list[dict[str, Any]]) -> float:
    max_minute = _to_float(match_centre_data.get("maxMinute"))
    if max_minute is None:
        row_minutes = [_to_float(row.get("minute")) or 0.0 for row in event_rows]
        max_minute = max(row_minutes, default=90.0)
    if max_minute > 120:
        return 130.0
    if max_minute > 105:
        return 120.0
    return 90.0


def _build_export_rows_for_match(
    event_rows: list[dict[str, Any]],
    match_record: dict[str, Any],
    match_centre_data: dict[str, Any],
    player_lookup: dict[str, dict[str, Any]],
    team_tok_map: dict[str, int],
    gameweek: int | None,
    expected_minutes: float,
) -> list[dict[str, Any]]:
    scoreboard = {"home": 0, "away": 0, "yellow_home": 0, "yellow_away": 0, "red_home": 0, "red_away": 0}
    possession_lengths = _compute_possession_lengths(event_rows)
    export_rows: list[dict[str, Any]] = []
    previous_t_abs = 0.0

    for row in event_rows:
        raw = _safe_json_loads(row.get("raw_json")) or {}
        qualifiers = raw.get("qualifiers") or []
        qualifier_names = {
            qualifier.get("type", {}).get("displayName")
            for qualifier in qualifiers
            if isinstance(qualifier, dict)
        }

        side = _event_side(row, match_record)
        _update_cards(scoreboard, raw=raw, side=side)

        classification = _classify_event(row=row, raw=raw, qualifier_names=qualifier_names)
        if classification is None:
            _apply_goal_if_needed(scoreboard, row=row, classification=None, side=side)
            continue

        event_sec = _event_seconds_within_period(row)
        period_code = classification["matchPeriod"]
        t_abs = PERIOD_START_SECONDS.get(period_code, 0.0) + event_sec
        dt_sec = t_abs if not export_rows else max(0.0, t_abs - previous_t_abs)
        previous_t_abs = t_abs
        minute_abs = t_abs / 60.0
        time_remaining_min = max(0.0, expected_minutes - minute_abs)
        minute_bin = _fractional_bin(minute_abs, expected_minutes)
        time_remaining_bin = _fractional_bin(time_remaining_min, expected_minutes)

        positions = classification["positions"]
        x0, y0 = _extract_position(positions, 0)
        x1, y1 = _extract_position(positions, 1)
        zone_s = _zone_for_point(x0, y0)
        zone_e = _zone_for_point(x1, y1)

        player_id = _string_or_none(classification["playerId"])
        player_info = player_lookup.get(player_id or "", {})
        player_role_tok = _player_role_token(player_info.get("position"))

        team_id = _string_or_none(classification["teamId"])
        home_team_id = _string_or_none(match_record.get("home_team_id"))
        away_team_id = _string_or_none(match_record.get("away_team_id"))
        is_home_team = int(team_id == home_team_id) if team_id and home_team_id else 0
        team_ab = 0 if is_home_team else 1

        goal_for_a = 0
        goal_for_b = 0
        if _is_goal_event(row, classification):
            if side == "home":
                goal_for_a = 1
            elif side == "away":
                goal_for_b = 1

        row_payload = {
            "eventId": classification["eventId"],
            "subEventName": classification["subEventName"],
            "tags": json.dumps(classification["tags"], ensure_ascii=False),
            "playerId": classification["playerId"],
            "positions": json.dumps(positions, ensure_ascii=False),
            "matchId": classification["matchId"],
            "eventName": classification["eventName"],
            "teamId": classification["teamId"],
            "matchPeriod": period_code,
            "eventSec": _round_float(event_sec),
            "subEventId": classification["subEventId"],
            "id": classification["id"],
            "player_role_tok": player_role_tok,
            "x0": x0,
            "y0": y0,
            "x1": x1,
            "y1": y1,
            "zone_s": zone_s,
            "zone_e": zone_e,
            "t_abs": _round_float(t_abs),
            "dt_sec": _round_float(dt_sec),
            "dt_bin": _duration_bin(dt_sec),
            "minute_abs": _round_float(minute_abs),
            "minute_bin": minute_bin,
            "time_remaining_min": _round_float(time_remaining_min),
            "time_remaining_bin": time_remaining_bin,
            "team_ab": team_ab,
            "homeA_bit": 1,
            "is_home_team": is_home_team,
            "home_teamId": _int_or_none(home_team_id),
            "away_teamId": _int_or_none(away_team_id),
            "competitionId": _int_or_none(match_record.get("tournament_id")),
            "seasonId": _int_or_none(match_record.get("season_id")),
            "roundId": _int_or_none(match_record.get("stage_id")),
            "gameweek": gameweek,
            "match_date": _date_part(match_record.get("kickoff_at")),
            "match_dateutc": match_record.get("kickoff_at"),
            "match_label": _match_label(match_record),
            "match_source_file": Path(match_record.get("html_path") or "").name or None,
            "possession_run_len": possession_lengths.get(_event_identity(row), 1),
            "possession_run_bin": _possession_bin(possession_lengths.get(_event_identity(row), 1)),
            "period_tok": PERIOD_TOKEN_MAP.get(period_code, -1),
            "event_model_id": _event_model_id(classification),
            "event_tok": _event_token(classification),
            "team_tok": team_tok_map.get(team_id or "", -1),
            "home_team_tok": team_tok_map.get(home_team_id or "", -1),
            "away_team_tok": team_tok_map.get(away_team_id or "", -1),
            "is_success": _is_success_token(classification["tags"]),
            "card_type": 0,
            "shot_type": _shot_type_token(row, classification),
            "shot_on_target": _shot_on_target_token(row, classification),
            "goal_given_shot": _goal_given_shot_token(row, classification),
            "restart_type_tok": RESTART_TOK_MAP.get(classification["subEventName"], 0),
            "score_a": scoreboard["home"],
            "score_b": scoreboard["away"],
            "score_diff": scoreboard["home"] - scoreboard["away"] + 10,
            "goal_for_a": goal_for_a,
            "goal_for_b": goal_for_b,
            "yellow_a": scoreboard["yellow_home"],
            "yellow_b": scoreboard["yellow_away"],
            "red_a": scoreboard["red_home"],
            "red_b": scoreboard["red_away"],
        }
        export_rows.append(row_payload)
        _apply_goal_if_needed(scoreboard, row=row, classification=classification, side=side)

    return export_rows


def _compute_possession_lengths(event_rows: list[dict[str, Any]]) -> dict[tuple[str, str], int]:
    runs: dict[tuple[str, str], int] = {}
    current_key: tuple[Any, Any] | None = None
    current_events: list[tuple[str, str]] = []

    for row in event_rows:
        key = (
            row.get("possession") if row.get("possession") not in (None, "") else f"team:{row.get('team_id')}",
            row.get("possession_team_id") or row.get("team_id"),
        )
        identity = _event_identity(row)
        if current_key is None or key == current_key:
            current_key = key
            current_events.append(identity)
            continue

        for event_identity in current_events:
            runs[event_identity] = len(current_events)
        current_key = key
        current_events = [identity]

    for event_identity in current_events:
        runs[event_identity] = len(current_events)
    return runs


def _event_identity(row: dict[str, Any]) -> tuple[str, str]:
    return (str(row.get("match_id")), str(row.get("id")))


def _classify_event(
    row: dict[str, Any],
    raw: dict[str, Any],
    qualifier_names: set[str | None],
) -> dict[str, Any] | None:
    action = str(row.get("action_type") or "")
    period = _period_code(row.get("period"))

    if period in {"PM", "PG"}:
        return None
    if action in {
        "Start",
        "End",
        "FormationSet",
        "FormationChange",
        "SubstitutionOn",
        "SubstitutionOff",
        "Card",
        "Claim",
        "Error",
        "KeeperPickup",
        "PenaltyFaced",
        "Punch",
    }:
        return None

    event_name = "Others on the ball"
    subevent_name = action or "Unknown"

    if action == "OffsideGiven":
        event_name = "Offside"
        subevent_name = ""
    elif action in {"KeeperSweeper", "Smother"}:
        event_name = "Goalkeeper leaving line"
        subevent_name = "Goalkeeper leaving line"
    elif action == "Save":
        event_name = "Save attempt"
        subevent_name = "Reflexes" if "Reflexes" in qualifier_names else "Save attempt"
    elif action in {"Goal", "MissedShots", "SavedShot", "ShotOnPost", "ChanceMissed"}:
        if "Penalty" in qualifier_names:
            event_name = "Free Kick"
            subevent_name = "Penalty"
        elif "DirectFreekick" in qualifier_names or "FreeKick" in qualifier_names:
            event_name = "Free Kick"
            subevent_name = "Free kick shot"
        else:
            event_name = "Shot"
            subevent_name = "Shot"
    elif action == "Foul":
        event_name = "Foul"
        if "Handball" in qualifier_names:
            subevent_name = "Hand foul"
        elif "OutOfGameFoul" in qualifier_names:
            subevent_name = "Out of game foul"
        elif "Protest" in qualifier_names:
            subevent_name = "Protest"
        elif "Simulation" in qualifier_names:
            subevent_name = "Simulation"
        elif "Time wasting" in qualifier_names:
            subevent_name = "Time lost foul"
        elif "ViolentConduct" in qualifier_names:
            subevent_name = "Violent Foul"
        else:
            subevent_name = "Foul"
    elif action in {"CornerAwarded", "FreeKickAwarded"}:
        event_name = "Free Kick"
        subevent_name = "Free Kick"
    elif action == "Pass":
        if "ThrowIn" in qualifier_names:
            event_name = "Free Kick"
            subevent_name = "Throw in"
        elif "CornerTaken" in qualifier_names or "FromCorner" in qualifier_names:
            event_name = "Free Kick"
            subevent_name = "Corner"
        elif "GoalKick" in qualifier_names:
            event_name = "Free Kick"
            subevent_name = "Goal kick"
        elif "Freekick" in qualifier_names and "Cross" in qualifier_names:
            event_name = "Free Kick"
            subevent_name = "Free kick cross"
        elif "Cross" in qualifier_names:
            event_name = "Pass"
            subevent_name = "Cross"
        elif "HeadPass" in qualifier_names:
            event_name = "Pass"
            subevent_name = "Head pass"
        elif "Chipped" in qualifier_names or "Longball" in qualifier_names:
            event_name = "Pass"
            subevent_name = "High pass"
        elif "Throughball" in qualifier_names:
            event_name = "Pass"
            subevent_name = "Smart pass"
        elif row.get("body_part") == "Hands":
            event_name = "Pass"
            subevent_name = "Hand pass"
        else:
            event_name = "Pass"
            subevent_name = "Simple pass"
    elif action == "Clearance":
        event_name = "Others on the ball"
        subevent_name = "Clearance"
    elif action == "BallTouch":
        event_name = "Others on the ball"
        subevent_name = "Touch"
    elif action in {"Aerial", "BallRecovery", "BlockedPass", "Challenge", "Dispossessed", "Interception", "ShieldBallOpp", "TakeOn", "Tackle"}:
        event_name = "Duel"
        if action == "Aerial":
            subevent_name = "Air duel"
        elif action in {"TakeOn", "Challenge"}:
            subevent_name = "Ground defending duel" if "Defensive" in qualifier_names else "Ground attacking duel"
        elif action == "Tackle":
            subevent_name = "Ground defending duel"
        else:
            subevent_name = "Ground loose ball duel"
    elif action in {"OffsidePass", "OffsideProvoked"}:
        event_name = "Offside"
        subevent_name = ""

    event_id = EVENT_ID_MAP.get(event_name)
    subevent_id = SUBEVENT_ID_MAP.get((event_name, subevent_name), "")
    if event_name == "Offside":
        subevent_id = ""

    positions = _build_positions(row=row, event_name=event_name)
    tags = _build_tags(row=row, raw=raw, qualifier_names=qualifier_names, event_name=event_name)

    return {
        "eventId": event_id,
        "subEventName": subevent_name,
        "tags": tags,
        "playerId": _int_or_none(row.get("player_id")),
        "positions": positions,
        "matchId": _int_or_none(row.get("match_id")),
        "eventName": event_name,
        "teamId": _int_or_none(row.get("team_id")),
        "matchPeriod": period,
        "eventSec": _event_seconds_within_period(row),
        "subEventId": subevent_id,
        "id": _int_or_none(raw.get("id") or row.get("id")),
    }


def _build_positions(row: dict[str, Any], event_name: str) -> list[dict[str, int]]:
    x0 = _coord_or_default(row.get("x"), default=0)
    y0 = _coord_or_default(row.get("y"), default=0)

    x1_raw = row.get("end_x")
    y1_raw = row.get("end_y")
    if x1_raw in (None, "") or y1_raw in (None, ""):
        if event_name in {"Shot", "Offside", "Interruption"}:
            x1_raw, y1_raw = 0, 0
        elif event_name == "Goalkeeper leaving line":
            x1_raw, y1_raw = 100, 100
        else:
            x1_raw, y1_raw = x0, y0

    x1 = _coord_or_default(x1_raw, default=x0)
    y1 = _coord_or_default(y1_raw, default=y0)
    return [{"x": x0, "y": y0}, {"x": x1, "y": y1}]


def _build_tags(
    row: dict[str, Any],
    raw: dict[str, Any],
    qualifier_names: set[str | None],
    event_name: str,
) -> list[dict[str, int]]:
    tags: list[int] = []
    outcome = str(row.get("outcome") or "")
    success_tag_id = _success_tag_id(row=row, raw=raw, event_name=event_name)
    if success_tag_id is not None:
        tags.append(success_tag_id)

    action = str(row.get("action_type") or "")
    if action == "Goal":
        tags.append(101)
    if row.get("body_part") == "LeftFoot":
        tags.append(401)
    if row.get("body_part") == "RightFoot":
        tags.append(402)
    if row.get("body_part") == "Head" or "HeadPass" in qualifier_names:
        tags.append(403)
    if action in {"Aerial", "TakeOn", "Challenge", "Tackle"} and outcome == "Successful":
        tags.append(703)
    if action in {"Aerial", "TakeOn", "Challenge", "Tackle"} and outcome == "Unsuccessful":
        tags.append(701)
    if event_name == "Duel" and outcome == "Successful" and action in {"BallRecovery", "Interception", "BlockedPass"}:
        tags.append(702)
    if "Assist" in qualifier_names or "IntentionalAssist" in qualifier_names:
        tags.append(301)
    if action == "Goalkeeper leaving line" or str(raw.get("type", {}).get("displayName")) == "KeeperSweeper":
        tags.append(1901)

    deduped = []
    seen: set[int] = set()
    for tag_id in tags:
        if tag_id in seen:
            continue
        seen.add(tag_id)
        deduped.append({"id": tag_id})
    return deduped


def _event_seconds_within_period(row: dict[str, Any]) -> float:
    minute = _to_float(row.get("minute")) or 0.0
    second = _to_float(row.get("second")) or 0.0
    absolute_seconds = minute * 60.0 + second
    period = str(row.get("period") or "")
    start_seconds = {
        "FirstHalf": 0.0,
        "SecondHalf": 45.0 * 60.0,
        "FirstPeriodOfExtraTime": 90.0 * 60.0,
        "SecondPeriodOfExtraTime": 105.0 * 60.0,
        "PenaltyShootout": 120.0 * 60.0,
    }.get(period, 0.0)
    return round(max(0.0, absolute_seconds - start_seconds), 6)


def _period_code(period: Any) -> str:
    mapping = {
        "FirstHalf": "1H",
        "SecondHalf": "2H",
        "FirstPeriodOfExtraTime": "E1",
        "SecondPeriodOfExtraTime": "E2",
        "PenaltyShootout": "P",
        "PreMatch": "PM",
        "PostGame": "PG",
    }
    return mapping.get(str(period or ""), str(period or ""))


def _event_side(row: dict[str, Any], match_record: dict[str, Any]) -> str | None:
    team_id = _string_or_none(row.get("team_id"))
    if team_id and team_id == _string_or_none(match_record.get("home_team_id")):
        return "home"
    if team_id and team_id == _string_or_none(match_record.get("away_team_id")):
        return "away"
    return None


def _update_cards(scoreboard: dict[str, int], raw: dict[str, Any], side: str | None) -> None:
    if side not in {"home", "away"}:
        return
    if str(raw.get("type", {}).get("displayName")) != "Card":
        return

    card_type = str((raw.get("cardType") or {}).get("displayName") or "")
    suffix = "_home" if side == "home" else "_away"
    if "Yellow" in card_type:
        scoreboard[f"yellow{suffix}"] += 1
    if "Red" in card_type:
        scoreboard[f"red{suffix}"] += 1


def _apply_goal_if_needed(
    scoreboard: dict[str, int],
    row: dict[str, Any],
    classification: dict[str, Any] | None,
    side: str | None,
) -> None:
    if side not in {"home", "away"}:
        return
    if classification is None:
        return
    if _is_goal_event(row, classification):
        scoreboard[side] += 1


def _is_goal_event(row: dict[str, Any], classification: dict[str, Any]) -> bool:
    if str(row.get("action_type") or "") == "Goal":
        return True
    return any(tag.get("id") == 101 for tag in classification.get("tags", []))


def _duration_bin(value: float) -> int:
    if value < 3:
        return 0
    if value < 10:
        return 1
    if value < 20:
        return 2
    if value < 40:
        return 3
    return 4


def _fractional_bin(value: float, total_minutes: float) -> int:
    if total_minutes <= 0:
        return 0
    scaled = int((value / total_minutes) * 20)
    return max(0, min(19, scaled))


def _zone_for_point(x: int | None, y: int | None) -> int | None:
    if x is None or y is None:
        return None
    col = max(0, min(5, bisect_left(ZONE_X_EDGES, x) - 1))
    row = max(0, min(3, bisect_left(ZONE_Y_EDGES, y) - 1))
    return row * 6 + col


def _extract_position(positions: list[dict[str, int]], index: int) -> tuple[int | None, int | None]:
    if index >= len(positions):
        return None, None
    return positions[index].get("x"), positions[index].get("y")


def _player_role_token(position: Any) -> int:
    text = str(position or "").upper()
    if text == "GK":
        return ROLE_TOKEN_MAP["GK"]
    if any(token in text for token in ("FW", "ST", "CF", "SS", "AMR", "AML")):
        return ROLE_TOKEN_MAP["A"]
    if any(token in text for token in ("MC", "DMC", "AMC", "MR", "ML")):
        return ROLE_TOKEN_MAP["M"]
    if any(token in text for token in ("DC", "DR", "DL", "WB", "CB")):
        return ROLE_TOKEN_MAP["D"]
    return 0


def _event_model_id(classification: dict[str, Any]) -> Any:
    if classification["eventName"] == "Free Kick" and classification["subEventId"] not in (None, ""):
        return classification["subEventId"]
    return classification["eventId"]


def _is_success_token(tags: list[dict[str, int]]) -> int:
    tag_ids = {tag.get("id") for tag in tags}
    if 1801 in tag_ids:
        return 1
    if 1802 in tag_ids:
        return 0
    return -1


def _event_token(classification: dict[str, Any]) -> int:
    model_int = _int_or_none(_event_model_id(classification))
    if model_int is not None and model_int in EVENT_MODEL_TOKEN_MAP:
        return EVENT_MODEL_TOKEN_MAP[model_int]
    return EVENT_TOK_MAP.get(classification["eventName"], -1)


def _success_tag_id(row: dict[str, Any], raw: dict[str, Any], event_name: str) -> int | None:
    action = str(row.get("action_type") or "")
    subevent = ""
    outcome = str(row.get("outcome") or "")

    if event_name == "Offside":
        return None
    if event_name == "Goalkeeper leaving line":
        return None
    if event_name == "Interruption":
        return None
    if event_name == "Foul":
        return None
    if event_name == "Others on the ball" and action == "BallTouch":
        return None
    if event_name == "Free Kick" and "GoalKick" in {
        qualifier.get("type", {}).get("displayName")
        for qualifier in (raw.get("qualifiers") or [])
        if isinstance(qualifier, dict)
    }:
        return None
    if event_name == "Shot":
        return 1801 if action == "Goal" else 1802
    if event_name == "Save attempt":
        return 1801 if outcome == "Successful" else 1802
    if outcome == "Successful":
        return 1801
    if outcome == "Unsuccessful":
        return 1802
    return None


def _shot_type_token(row: dict[str, Any], classification: dict[str, Any]) -> int:
    if classification["eventName"] != "Shot":
        return -1
    if str(row.get("body_part") or "") == "Head":
        return 1
    return 0


def _shot_on_target_token(row: dict[str, Any], classification: dict[str, Any]) -> int:
    if classification["eventName"] != "Shot":
        return -1
    if str(row.get("action_type") or "") in {"Goal", "SavedShot", "ShotOnPost"}:
        return 1
    return 0


def _goal_given_shot_token(row: dict[str, Any], classification: dict[str, Any]) -> int:
    if classification["eventName"] != "Shot":
        return -1
    return 1 if str(row.get("action_type") or "") == "Goal" else 0


def _possession_bin(value: int) -> int:
    if value <= 1:
        return 0
    if value <= 3:
        return 1
    if value <= 6:
        return 2
    if value <= 10:
        return 3
    return 4


def _match_label(match_record: dict[str, Any]) -> str:
    return (
        f"{match_record.get('home_team_name') or 'Home'} vs "
        f"{match_record.get('away_team_name') or 'Away'}"
    )


def _date_part(value: Any) -> str | None:
    text = str(value or "")
    if not text:
        return None
    return text.split("T", 1)[0]


def _round_float(value: float) -> float:
    return round(float(value), 6)


def _coord_or_default(value: Any, default: int) -> int:
    number = _to_float(value)
    if number is None:
        return default
    return int(round(number))


def _event_sort_key(row: dict[str, Any]) -> tuple[float, float, float]:
    minute = _to_float(row.get("minute")) or 0.0
    second = _to_float(row.get("second")) or 0.0
    event_id = _to_float(row.get("id")) or 0.0
    return (minute, second, event_id)


def _to_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int_or_none(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _string_or_none(value: Any) -> str | None:
    if value in (None, ""):
        return None
    return str(value)


def _safe_json_loads(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value
