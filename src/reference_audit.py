from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from src.db import EventStore


WYSCOUT_REQUIRED_KEYS = {
    "eventId",
    "subEventName",
    "playerId",
    "positions",
    "matchId",
    "eventName",
    "teamId",
    "matchPeriod",
    "eventSec",
    "id",
}

NORMALIZED_REQUIRED_KEYS = {
    "id",
    "match_id",
    "event_index",
    "minute",
    "second",
    "period",
    "team_id",
    "player_id",
    "action_type",
    "outcome",
    "x",
    "y",
}


def audit_reference_dataset(
    store: EventStore,
    input_path: str | Path,
    output_path: str | Path | None = None,
    competition_name: str | None = None,
    competition_like: str | None = None,
) -> dict[str, Any]:
    reference_events = _load_json_events(input_path)
    reference_format = _detect_format(reference_events)
    reference_summary = _summarize_events(reference_events, reference_format)

    report: dict[str, Any] = {
        "reference_path": str(input_path),
        "reference_format": reference_format,
        "reference_summary": reference_summary,
    }

    if competition_name or competition_like:
        local_rows = store.load_event_rows_for_competition(
            competition_name=competition_name,
            competition_like=competition_like,
        )
        local_events = _to_local_format(store, local_rows, reference_format)
        local_summary = _summarize_events(local_events, reference_format)
        report["local_filter"] = {
            "competition_name": competition_name,
            "competition_like": competition_like,
        }
        report["local_summary"] = local_summary
        report["comparison"] = _compare_summaries(reference_summary, local_summary)

    if output_path:
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)
        output_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    return report


def _load_json_events(input_path: str | Path) -> list[dict[str, Any]]:
    payload = json.loads(Path(input_path).read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise ValueError("El JSON de referencia debe ser una lista de eventos.")
    return [event for event in payload if isinstance(event, dict)]


def _detect_format(events: list[dict[str, Any]]) -> str:
    if not events:
        return "unknown"
    keys = set(events[0].keys())
    if WYSCOUT_REQUIRED_KEYS.issubset(keys):
        return "wyscout"
    if NORMALIZED_REQUIRED_KEYS.issubset(keys):
        return "normalized"
    return "unknown"


def _to_local_format(
    store: EventStore,
    rows: list[dict[str, Any]],
    target_format: str,
) -> list[dict[str, Any]]:
    if target_format == "wyscout":
        return [store._to_wyscout_like_event(row) for row in rows]
    if target_format == "normalized":
        return [store._deserialize_event_row(row) for row in rows]
    return [store._deserialize_event_row(row) for row in rows]


def _summarize_events(events: list[dict[str, Any]], event_format: str) -> dict[str, Any]:
    match_key = "matchId" if event_format == "wyscout" else "match_id"
    period_key = "matchPeriod" if event_format == "wyscout" else "period"
    event_key = "eventName" if event_format == "wyscout" else "action_type"
    subevent_key = "subEventName" if event_format == "wyscout" else "outcome"

    match_ids = [event.get(match_key) for event in events if event.get(match_key) is not None]
    events_per_match = Counter(match_ids)
    periods = Counter(event.get(period_key) for event in events if event.get(period_key) is not None)
    event_types = Counter(event.get(event_key) for event in events if event.get(event_key) is not None)
    subevent_types = Counter(event.get(subevent_key) for event in events if event.get(subevent_key) is not None)

    required_keys = WYSCOUT_REQUIRED_KEYS if event_format == "wyscout" else NORMALIZED_REQUIRED_KEYS
    field_coverage = {
        key: round(
            sum(1 for event in events if event.get(key) not in (None, "", [], {})) / len(events),
            4,
        )
        if events
        else 0.0
        for key in sorted(required_keys)
    }

    return {
        "events_total": len(events),
        "matches_total": len(events_per_match),
        "events_per_match_avg": round(sum(events_per_match.values()) / len(events_per_match), 2) if events_per_match else 0.0,
        "events_per_match_min": min(events_per_match.values()) if events_per_match else 0,
        "events_per_match_max": max(events_per_match.values()) if events_per_match else 0,
        "period_breakdown": dict(periods),
        "top_event_types": [{"name": name, "count": count} for name, count in event_types.most_common(15)],
        "top_sub_event_types": [{"name": name, "count": count} for name, count in subevent_types.most_common(15)],
        "field_coverage": field_coverage,
        "sample_match_ids": sorted({str(match_id) for match_id in match_ids})[:20],
    }


def _compare_summaries(reference: dict[str, Any], local: dict[str, Any]) -> dict[str, Any]:
    comparison = {
        "events_total_delta": local["events_total"] - reference["events_total"],
        "matches_total_delta": local["matches_total"] - reference["matches_total"],
        "events_per_match_avg_delta": round(local["events_per_match_avg"] - reference["events_per_match_avg"], 2),
        "field_coverage_delta": {},
    }
    all_fields = sorted(set(reference["field_coverage"]) | set(local["field_coverage"]))
    for field in all_fields:
        comparison["field_coverage_delta"][field] = round(
            local["field_coverage"].get(field, 0.0) - reference["field_coverage"].get(field, 0.0),
            4,
        )
    return comparison
