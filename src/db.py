from __future__ import annotations

import json
import sqlite3
from csv import DictWriter
from pathlib import Path
from typing import Any

PERIOD_CODE_MAP = {
    "PreMatch": "PM",
    "FirstHalf": "1H",
    "SecondHalf": "2H",
    "FirstPeriodOfExtraTime": "E1",
    "SecondPeriodOfExtraTime": "E2",
    "PenaltyShootout": "P",
    "PostGame": "PG",
}

PERIOD_START_SECONDS = {
    "PreMatch": 0,
    "FirstHalf": 0,
    "SecondHalf": 45 * 60,
    "FirstPeriodOfExtraTime": 90 * 60,
    "SecondPeriodOfExtraTime": 105 * 60,
    "PenaltyShootout": 120 * 60,
    "PostGame": 0,
}

EVENT_NAME_TO_ID = {
    "Duel": 1,
    "Foul": 2,
    "Free Kick": 3,
    "Offside": 4,
    "Interruption": 5,
    "Others on the ball": 6,
    "Pass": 8,
    "Save attempt": 9,
    "Shot": 10,
    "Goalkeeper leaving line": 11,
}


class EventStore:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def initialize(self, schema_path: str | Path | None = None) -> None:
        schema_file = Path(schema_path or Path(__file__).resolve().parents[1] / "db" / "schema.sql")
        with self._connect() as conn:
            conn.executescript(schema_file.read_text(encoding="utf-8"))
            conn.commit()

    def insert_league(self, league: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO leagues (id, name, country) VALUES (?, ?, ?)",
                (league.get("id"), league.get("name"), league.get("country")),
            )
            conn.commit()

    def insert_team(self, team: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO teams (id, name, short_name, league_id) VALUES (?, ?, ?, ?)",
                (
                    team.get("id"),
                    team.get("name") or f"Team {team.get('id')}",
                    team.get("short_name"),
                    team.get("league_id"),
                ),
            )
            conn.commit()

    def upsert_team(self, team: dict[str, Any]) -> None:
        team_id = team.get("id")
        if not team_id:
            return

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO teams (id, name, short_name, league_id)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = COALESCE(excluded.name, teams.name),
                    short_name = COALESCE(excluded.short_name, teams.short_name),
                    league_id = COALESCE(excluded.league_id, teams.league_id)
                """,
                (
                    team_id,
                    team.get("name") or f"Team {team_id}",
                    team.get("short_name"),
                    team.get("league_id"),
                ),
            )
            conn.commit()

    def insert_player(self, player: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO players (id, name, team_id, position) VALUES (?, ?, ?, ?)",
                (
                    player.get("id"),
                    player.get("name") or f"Player {player.get('id')}",
                    player.get("team_id"),
                    player.get("position"),
                ),
            )
            conn.commit()

    def upsert_player(self, player: dict[str, Any]) -> None:
        player_id = player.get("id")
        if not player_id:
            return

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO players (id, name, team_id, position)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = COALESCE(excluded.name, players.name),
                    team_id = COALESCE(excluded.team_id, players.team_id),
                    position = COALESCE(excluded.position, players.position)
                """,
                (
                    player_id,
                    player.get("name") or f"Player {player_id}",
                    player.get("team_id"),
                    player.get("position"),
                ),
            )
            conn.commit()

    def insert_match(self, match: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO matches (id, competition_id, home_team_id, away_team_id, kickoff_at, venue, status, score_home, score_away, url) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    match.get("id"),
                    match.get("competition_id"),
                    match.get("home_team_id"),
                    match.get("away_team_id"),
                    match.get("kickoff_at"),
                    match.get("venue"),
                    match.get("status"),
                    match.get("score_home"),
                    match.get("score_away"),
                    match.get("url"),
                ),
            )
            conn.commit()

    def upsert_match(self, match: dict[str, Any]) -> None:
        match_id = match.get("id")
        if not match_id:
            return

        with self._connect() as conn:
            existing = conn.execute(
                """
                SELECT competition_id, home_team_id, away_team_id, kickoff_at, venue,
                       status, score_home, score_away, url
                FROM matches WHERE id = ?
                """,
                (match_id,),
            ).fetchone()

            merged = {
                "competition_id": match.get("competition_id") if match.get("competition_id") is not None else (existing["competition_id"] if existing else None),
                "home_team_id": match.get("home_team_id") if match.get("home_team_id") is not None else (existing["home_team_id"] if existing else None),
                "away_team_id": match.get("away_team_id") if match.get("away_team_id") is not None else (existing["away_team_id"] if existing else None),
                "kickoff_at": match.get("kickoff_at") if match.get("kickoff_at") is not None else (existing["kickoff_at"] if existing else None),
                "venue": match.get("venue") if match.get("venue") is not None else (existing["venue"] if existing else None),
                "status": match.get("status") if match.get("status") is not None else (existing["status"] if existing else None),
                "score_home": match.get("score_home") if match.get("score_home") is not None else (existing["score_home"] if existing else None),
                "score_away": match.get("score_away") if match.get("score_away") is not None else (existing["score_away"] if existing else None),
                "url": match.get("url") if match.get("url") is not None else (existing["url"] if existing else None),
            }
            conn.execute(
                """
                INSERT INTO matches (id, competition_id, home_team_id, away_team_id, kickoff_at, venue, status, score_home, score_away, url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    competition_id = excluded.competition_id,
                    home_team_id = excluded.home_team_id,
                    away_team_id = excluded.away_team_id,
                    kickoff_at = excluded.kickoff_at,
                    venue = excluded.venue,
                    status = excluded.status,
                    score_home = excluded.score_home,
                    score_away = excluded.score_away,
                    url = excluded.url
                """,
                (
                    match_id,
                    merged["competition_id"],
                    merged["home_team_id"],
                    merged["away_team_id"],
                    merged["kickoff_at"],
                    merged["venue"],
                    merged["status"],
                    merged["score_home"],
                    merged["score_away"],
                    merged["url"],
                ),
            )
            conn.commit()

    def insert_event(self, event: dict[str, Any]) -> None:
        self.ensure_match(event.get("match_id"), url=event.get("match_url"))
        self.ensure_team(event.get("team_id"))
        self.ensure_player(event.get("player_id"))
        self.ensure_player(event.get("related_player_id"))

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO match_events (
                    id, match_id, event_index, minute, second, period, team_id,
                    player_id, related_player_id, action_type, outcome, x, y,
                    end_x, end_y, body_part, possession, possession_team_id,
                    context_json, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.get("id"),
                    event.get("match_id"),
                    event.get("event_index"),
                    event.get("minute"),
                    event.get("second"),
                    event.get("period"),
                    event.get("team_id"),
                    event.get("player_id"),
                    event.get("related_player_id"),
                    event.get("action_type"),
                    event.get("outcome"),
                    event.get("x"),
                    event.get("y"),
                    event.get("end_x"),
                    event.get("end_y"),
                    event.get("body_part"),
                    event.get("possession"),
                    event.get("possession_team_id"),
                    json.dumps(event.get("context", {}), ensure_ascii=False),
                    json.dumps(event.get("raw", {}), ensure_ascii=False),
                ),
            )
            conn.commit()

    def insert_events(self, events: list[dict[str, Any]]) -> None:
        for event in events:
            self.insert_event(event)

    def export_events_csv(self, output_path: str | Path, match_id: str | None = None) -> int:
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        rows = self._load_event_rows(match_id=match_id)

        if not rows:
            return 0

        with output_file.open("w", encoding="utf-8", newline="") as fh:
            writer = DictWriter(fh, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

        return len(rows)

    def export_events_json(
        self,
        output_path: str | Path,
        match_id: str | None = None,
        export_format: str = "normalized",
    ) -> int:
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        rows = self._load_event_rows(match_id=match_id)
        if not rows:
            return 0

        if export_format == "normalized":
            payload = [self._deserialize_event_row(row) for row in rows]
        elif export_format == "wyscout":
            payload = [
                self._to_wyscout_like_event(row)
                for row in rows
                if _is_exportable_wyscout_event(row)
            ]
        else:
            raise ValueError(f"Formato de exportación no soportado: {export_format}")

        output_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return len(payload)

    def _load_event_rows(self, match_id: str | None = None) -> list[dict[str, Any]]:
        query = """
            SELECT
                id, match_id, event_index, minute, second, period, team_id,
                player_id, related_player_id, action_type, outcome, x, y,
                end_x, end_y, body_part, possession, possession_team_id,
                context_json, raw_json
            FROM match_events
        """
        params: tuple[Any, ...] = ()
        if match_id:
            query += " WHERE match_id = ?"
            params = (match_id,)
        query += " ORDER BY match_id, event_index, id"

        with self._connect() as conn:
            return [dict(row) for row in conn.execute(query, params).fetchall()]

    def load_event_rows_for_competition(
        self,
        competition_name: str | None = None,
        competition_like: str | None = None,
    ) -> list[dict[str, Any]]:
        query = """
            SELECT
                me.id, me.match_id, me.event_index, me.minute, me.second, me.period, me.team_id,
                me.player_id, me.related_player_id, me.action_type, me.outcome, me.x, me.y,
                me.end_x, me.end_y, me.body_part, me.possession, me.possession_team_id,
                me.context_json, me.raw_json
            FROM match_events me
            JOIN match_catalog mc ON mc.match_id = me.match_id
        """
        clauses: list[str] = []
        params: list[Any] = []

        if competition_name:
            clauses.append("mc.competition_name = ?")
            params.append(competition_name)
        if competition_like:
            clauses.append("mc.competition_name LIKE ?")
            params.append(competition_like)
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY me.match_id, me.event_index, me.id"

        with self._connect() as conn:
            return [dict(row) for row in conn.execute(query, tuple(params)).fetchall()]

    def _deserialize_event_row(self, row: dict[str, Any]) -> dict[str, Any]:
        parsed = dict(row)
        parsed["context_json"] = _safe_json_loads(parsed.get("context_json"))
        parsed["raw_json"] = _safe_json_loads(parsed.get("raw_json"))
        return parsed

    def _to_wyscout_like_event(self, row: dict[str, Any]) -> dict[str, Any]:
        raw = _safe_json_loads(row.get("raw_json")) or {}
        qualifiers = raw.get("qualifiers") or []
        qualifier_names = {
            qualifier.get("type", {}).get("displayName")
            for qualifier in qualifiers
            if isinstance(qualifier, dict)
        }

        event_name = _map_wyscout_event_name(row.get("action_type"))
        return {
            "eventId": EVENT_NAME_TO_ID.get(event_name),
            "subEventName": _map_wyscout_sub_event_name(
                action_type=row.get("action_type"),
                qualifier_names=qualifier_names,
            ),
            "tags": _build_wyscout_tags(row=row, qualifier_names=qualifier_names),
            "playerId": _to_int_or_none(row.get("player_id")),
            "positions": _build_wyscout_positions(row),
            "matchId": _to_int_or_none(row.get("match_id")),
            "eventName": event_name,
            "teamId": _to_int_or_none(row.get("team_id")),
            "matchPeriod": PERIOD_CODE_MAP.get(row.get("period"), row.get("period")),
            "eventSec": _event_seconds_within_period(row),
            "subEventId": raw.get("type", {}).get("value"),
            "id": _to_int_or_none(raw.get("id") or row.get("id")),
        }

    def upsert_tournament_catalog(self, records: list[dict[str, Any]]) -> int:
        if not records:
            return 0

        with self._connect() as conn:
            for record in records:
                conn.execute(
                    """
                    INSERT INTO tournament_catalog (
                        tournament_id, region_id, slug, display_name, source,
                        scrape_status, verified_match_id, season_id, stage_id,
                        first_seen_at, last_updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
                    ON CONFLICT(tournament_id) DO UPDATE SET
                        region_id = excluded.region_id,
                        slug = excluded.slug,
                        display_name = excluded.display_name,
                        source = excluded.source,
                        scrape_status = excluded.scrape_status,
                        verified_match_id = COALESCE(NULLIF(excluded.verified_match_id, ''), tournament_catalog.verified_match_id),
                        season_id = COALESCE(NULLIF(excluded.season_id, ''), tournament_catalog.season_id),
                        stage_id = COALESCE(NULLIF(excluded.stage_id, ''), tournament_catalog.stage_id),
                        last_updated_at = CURRENT_TIMESTAMP
                    """,
                    (
                        record.get("tournament_id"),
                        record.get("region_id"),
                        record.get("slug"),
                        record.get("display_name"),
                        record.get("source"),
                        record.get("scrape_status") or "discovered_navigation_link",
                        record.get("verified_match_id"),
                        record.get("season_id"),
                        record.get("stage_id"),
                    ),
                )
            conn.commit()
        return len(records)

    def upsert_match_catalog(self, record: dict[str, Any]) -> None:
        if not record.get("match_id"):
            return

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO match_catalog (
                    match_id, tournament_id, season_id, stage_id, match_url,
                    home_team_id, away_team_id, home_team_name, away_team_name,
                    kickoff_at, competition_name, venue_name, score, match_status,
                    discovery_source, scrape_status, quality_status, events_count,
                    html_path, last_scraped_at, last_checked_at, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, ?)
                ON CONFLICT(match_id) DO UPDATE SET
                    tournament_id = excluded.tournament_id,
                    season_id = excluded.season_id,
                    stage_id = excluded.stage_id,
                    match_url = excluded.match_url,
                    home_team_id = excluded.home_team_id,
                    away_team_id = excluded.away_team_id,
                    home_team_name = excluded.home_team_name,
                    away_team_name = excluded.away_team_name,
                    kickoff_at = excluded.kickoff_at,
                    competition_name = excluded.competition_name,
                    venue_name = excluded.venue_name,
                    score = excluded.score,
                    match_status = excluded.match_status,
                    discovery_source = excluded.discovery_source,
                    scrape_status = excluded.scrape_status,
                    quality_status = excluded.quality_status,
                    events_count = excluded.events_count,
                    html_path = excluded.html_path,
                    last_scraped_at = excluded.last_scraped_at,
                    last_checked_at = CURRENT_TIMESTAMP,
                    notes = excluded.notes
                """,
                (
                    record.get("match_id"),
                    record.get("tournament_id"),
                    record.get("season_id"),
                    record.get("stage_id"),
                    record.get("match_url"),
                    record.get("home_team_id"),
                    record.get("away_team_id"),
                    record.get("home_team_name"),
                    record.get("away_team_name"),
                    record.get("kickoff_at"),
                    record.get("competition_name"),
                    record.get("venue_name"),
                    record.get("score"),
                    record.get("match_status"),
                    record.get("discovery_source"),
                    record.get("scrape_status"),
                    record.get("quality_status"),
                    record.get("events_count", 0),
                    record.get("html_path"),
                    record.get("last_scraped_at"),
                    record.get("notes"),
                ),
            )
            conn.commit()

    def replace_quality_checks(self, match_id: str, checks: list[dict[str, Any]]) -> None:
        if not match_id:
            return

        with self._connect() as conn:
            conn.execute("DELETE FROM quality_checks WHERE match_id = ?", (match_id,))
            for check in checks:
                conn.execute(
                    """
                    INSERT INTO quality_checks (match_id, check_name, check_status, details_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        match_id,
                        check.get("check_name"),
                        check.get("check_status"),
                        json.dumps(check.get("details", {}), ensure_ascii=False),
                    ),
                )
            conn.commit()

    def record_scrape_run(
        self,
        run_type: str,
        status: str,
        source_path: str | None = None,
        source_url: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO scrape_runs (run_type, status, source_path, source_url, details_json)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    run_type,
                    status,
                    source_path,
                    source_url,
                    json.dumps(details or {}, ensure_ascii=False),
                ),
            )
            conn.commit()

    def workflow_status(self) -> dict[str, Any]:
        with self._connect() as conn:
            tournaments_total = conn.execute("SELECT COUNT(*) FROM tournament_catalog").fetchone()[0]
            verified_tournaments = conn.execute(
                "SELECT COUNT(*) FROM tournament_catalog WHERE scrape_status = 'verified_match_events'"
            ).fetchone()[0]
            matches_total = conn.execute("SELECT COUNT(*) FROM match_catalog").fetchone()[0]
            matches_validated = conn.execute(
                "SELECT COUNT(*) FROM match_catalog WHERE quality_status = 'ok'"
            ).fetchone()[0]
            matches_partial = conn.execute(
                "SELECT COUNT(*) FROM match_catalog WHERE quality_status = 'partial'"
            ).fetchone()[0]
            matches_empty = conn.execute(
                "SELECT COUNT(*) FROM match_catalog WHERE quality_status = 'empty'"
            ).fetchone()[0]
            events_total = conn.execute("SELECT COUNT(*) FROM match_events").fetchone()[0]
            players_total = conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]
            teams_total = conn.execute("SELECT COUNT(*) FROM teams").fetchone()[0]
            recent_runs = [
                dict(row)
                for row in conn.execute(
                    """
                    SELECT id, run_type, status, source_path, source_url, created_at
                    FROM scrape_runs
                    ORDER BY id DESC
                    LIMIT 10
                    """
                ).fetchall()
            ]
            tournament_status_breakdown = [
                dict(row)
                for row in conn.execute(
                    """
                    SELECT scrape_status, COUNT(*) AS total
                    FROM tournament_catalog
                    GROUP BY scrape_status
                    ORDER BY total DESC, scrape_status
                    """
                ).fetchall()
            ]
            match_status_breakdown = [
                dict(row)
                for row in conn.execute(
                    """
                    SELECT scrape_status, COUNT(*) AS total
                    FROM match_catalog
                    GROUP BY scrape_status
                    ORDER BY total DESC, scrape_status
                    """
                ).fetchall()
            ]
            quality_status_breakdown = [
                dict(row)
                for row in conn.execute(
                    """
                    SELECT quality_status, COUNT(*) AS total
                    FROM match_catalog
                    GROUP BY quality_status
                    ORDER BY total DESC, quality_status
                    """
                ).fetchall()
            ]

        return {
            "tournaments_total": tournaments_total,
            "verified_tournaments": verified_tournaments,
            "matches_total": matches_total,
            "matches_validated": matches_validated,
            "matches_partial": matches_partial,
            "matches_empty": matches_empty,
            "events_total": events_total,
            "players_total": players_total,
            "teams_total": teams_total,
            "tournament_status_breakdown": tournament_status_breakdown,
            "match_status_breakdown": match_status_breakdown,
            "quality_status_breakdown": quality_status_breakdown,
            "recent_runs": recent_runs,
        }

    def ensure_match(self, match_id: str | None, url: str | None = None) -> None:
        if not match_id:
            return
        self.insert_match({"id": match_id, "url": url or ""})

    def ensure_team(self, team_id: str | None) -> None:
        if not team_id:
            return
        self.insert_team({"id": team_id, "name": f"Team {team_id}"})

    def ensure_player(self, player_id: str | None) -> None:
        if not player_id:
            return
        self.insert_player({"id": player_id, "name": f"Player {player_id}"})

    def existing_match_ids(self) -> set[str]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT match_id FROM match_catalog
                UNION
                SELECT match_id FROM match_events
                """
            ).fetchall()
        return {str(row[0]) for row in rows if row[0] is not None}


def _safe_json_loads(value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def _to_int_or_none(value: Any) -> int | None:
    if value in (None, ""):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _to_float_or_none(value: Any) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _round_coord(value: Any) -> int | None:
    number = _to_float_or_none(value)
    if number is None:
        return None
    return int(round(number))


def _build_wyscout_positions(row: dict[str, Any]) -> list[dict[str, int]]:
    x = _round_coord(row.get("x"))
    y = _round_coord(row.get("y"))
    end_x = _round_coord(row.get("end_x"))
    end_y = _round_coord(row.get("end_y"))

    positions: list[dict[str, int]] = []
    if x is not None and y is not None:
        positions.append({"x": x, "y": y})
    if end_x is not None and end_y is not None:
        positions.append({"x": end_x, "y": end_y})
    elif x is not None and y is not None:
        positions.append({"x": x, "y": y})
    return positions


def _event_seconds_within_period(row: dict[str, Any]) -> float:
    minute = _to_float_or_none(row.get("minute")) or 0.0
    second = _to_float_or_none(row.get("second")) or 0.0
    absolute_seconds = minute * 60 + second
    period = row.get("period")
    return round(max(0.0, absolute_seconds - PERIOD_START_SECONDS.get(period, 0)), 3)


def _map_wyscout_event_name(action_type: Any) -> str:
    action = str(action_type or "")
    if action in {"Pass", "OffsidePass", "Clearance"}:
        return "Pass"
    if action in {
        "Aerial",
        "BallRecovery",
        "BlockedPass",
        "Challenge",
        "Dispossessed",
        "Interception",
        "ShieldBallOpp",
        "TakeOn",
        "Tackle",
    }:
        return "Duel"
    if action == "Foul":
        return "Foul"
    if action in {"CornerAwarded", "FreeKickAwarded"}:
        return "Free Kick"
    if action in {"OffsideGiven", "OffsideProvoked"}:
        return "Offside"
    if action == "Save":
        return "Save attempt"
    if action in {"Goal", "MissedShots", "SavedShot", "ShotOnPost", "ChanceMissed"}:
        return "Shot"
    if action in {"KeeperSweeper", "Smother"}:
        return "Goalkeeper leaving line"
    if action in {"Start", "End", "FormationSet", "SubstitutionOn", "SubstitutionOff", "Card"}:
        return "Interruption"
    return "Others on the ball"


def _map_wyscout_sub_event_name(action_type: Any, qualifier_names: set[str | None]) -> str:
    action = str(action_type or "")
    if action == "Pass":
        if "ThrowIn" in qualifier_names:
            return "Throw in"
        if "Cross" in qualifier_names:
            return "Cross"
        if "HeadPass" in qualifier_names:
            return "Head pass"
        if "Longball" in qualifier_names or "Chipped" in qualifier_names:
            return "High pass"
        return "Simple pass"
    if action == "Clearance":
        return "Clearance"
    if action == "Aerial":
        return "Air duel"
    if action in {"TakeOn", "Challenge"}:
        if "Defensive" in qualifier_names:
            return "Ground defending duel"
        return "Ground attacking duel"
    if action == "Tackle":
        return "Ground defending duel"
    if action == "Foul":
        return "Foul"
    if action == "BallTouch":
        return "Touch"
    if action in {"BallRecovery", "Interception", "Dispossessed", "BlockedPass", "ShieldBallOpp"}:
        return "Ground loose ball duel"
    if action == "CornerAwarded":
        return "Corner"
    if action in {"Goal", "MissedShots", "SavedShot", "ShotOnPost", "ChanceMissed"}:
        return "Shot"
    if action == "Save":
        return "Save attempt"
    if action in {"SubstitutionOn", "SubstitutionOff"}:
        return "Substitution"
    if action in {"Start", "End"}:
        return action
    return action or "Unknown"


def _build_wyscout_tags(row: dict[str, Any], qualifier_names: set[str | None]) -> list[dict[str, int]]:
    tags: list[dict[str, int]] = []
    outcome = row.get("outcome")
    if outcome == "Successful":
        tags.append({"id": 1801})
    elif outcome == "Unsuccessful":
        tags.append({"id": 1802})

    if row.get("action_type") == "Goal":
        tags.append({"id": 101})
    if row.get("body_part") == "Head" or "Head" in qualifier_names or "HeadPass" in qualifier_names:
        tags.append({"id": 403})
    if row.get("body_part") == "RightFoot" or "RightFoot" in qualifier_names:
        tags.append({"id": 402})
    if row.get("body_part") == "LeftFoot" or "LeftFoot" in qualifier_names:
        tags.append({"id": 401})
    if "Assist" in qualifier_names or "IntentionalAssist" in qualifier_names:
        tags.append({"id": 301})

    seen: set[int] = set()
    deduped: list[dict[str, int]] = []
    for tag in tags:
        tag_id = tag["id"]
        if tag_id in seen:
            continue
        seen.add(tag_id)
        deduped.append(tag)
    return deduped


def _is_exportable_wyscout_event(row: dict[str, Any]) -> bool:
    action = str(row.get("action_type") or "")
    period = str(row.get("period") or "")
    if period in {"PreMatch", "PostGame"}:
        return False
    if action in {
        "Card",
        "ChanceMissed",
        "Claim",
        "End",
        "Error",
        "FormationChange",
        "FormationSet",
        "KeeperPickup",
        "PenaltyFaced",
        "Punch",
        "Smother",
        "Start",
        "SubstitutionOff",
        "SubstitutionOn",
    }:
        return False
    return True
